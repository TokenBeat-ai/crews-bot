"""Explicit, allowlisted Codex cumulative snapshots. No history or collection on render."""
from contextlib import closing
import argparse
import fcntl
import hashlib
import json
import os
import re
import sqlite3
import stat
import tempfile
from datetime import datetime, timezone
from pathlib import Path

FIELDS = ('input_tokens','cached_input_tokens','output_tokens','reasoning_output_tokens','total_tokens')
VERSIONS = {'0.167.0-alpha.3.2','0.169.0-alpha.11.1','0.171.0-alpha.13.2'}
PROFILE = 'codex-jsonl-total-v1'
MAX_CHATS = 4096
MAX_SNAPSHOT_BYTES = 8 * 1024 * 1024
MAX_BYTES = 512 * 1024 * 1024
MAX_LINE_BYTES = 32 * 1024 * 1024

def supported_version(version):
    # Compatibility is checked against the actual token event schema below.
    return isinstance(version,str) and re.fullmatch(r'0\.\d+\.\d+(?:-[A-Za-z0-9.]+)?',version) is not None
UUID = re.compile(r'^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$')
ERRORS = {'unsupported','malformed','identity','path_denied','permission','missing_source','too_large','source_changed','missing_usage','busy','invalid_snapshot','publication_failed','older_source'}
WARNINGS = {'task_scope_unknown','overlap_unknown','incomplete_tail','missing_components','discontinuity','cache_write_uninterpreted'}
class UsageError(Exception): pass
def now(): return datetime.now(timezone.utc).isoformat()
def stamp(v):
    if not isinstance(v,str): raise UsageError('malformed')
    try:
        d=datetime.fromisoformat(v.replace('Z','+00:00'))
        if d.tzinfo is None: raise ValueError()
        return d
    except ValueError: raise UsageError('malformed') from None

# Reused verbatim from CB-TM-001 lab.normalize; only the field constant is local.
def normalize(u):
    if u is None:return {'status':'missing','total':None,'uncached':None}
    for k,v in u.items():
        if k not in FIELDS or (v is not None and (type(v) is not int or v<0)):
            return {'status':'unsupported','total':None,'uncached':None}
    i,c,o,t,r=(u.get(k) for k in ('input_tokens','cached_input_tokens','output_tokens','total_tokens','reasoning_output_tokens'))
    if (i is not None and c is not None and c>i) or (r is not None and o is not None and r>o) or (i is not None and o is not None and t is not None and i+o!=t):
        return {'status':'invalid','total':None,'uncached':None}
    return {'status':'complete' if all(x is not None for x in (i,c,o,t)) else 'partial','total':t,'uncached':None if i is None or c is None else i-c}

def confined(path, root):
    path, root = Path(path).absolute(), Path(root).absolute()
    if '..' in path.parts or not path.is_relative_to(root): raise UsageError('path_denied')
    for p in [path,*path.parents]:
        if p.is_symlink(): raise UsageError('path_denied')
    if not path.resolve().is_relative_to(root.resolve()): raise UsageError('path_denied')
    return path

def capture(path, root, chat, version):
    if not supported_version(version): raise UsageError('unsupported')
    path=confined(path,root)
    fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW)
    with os.fdopen(fd,'rb') as f:
        before=os.fstat(f.fileno())
        if not stat.S_ISREG(before.st_mode): raise UsageError('path_denied')
        if before.st_size>MAX_BYTES: raise UsageError('too_large')
        meta=False; latest=None; warnings=['task_scope_unknown','overlap_unknown']; offset=0
        active_model=None; models=set(); model_complete=True; cumulative_continuous=True
        while True:
            line=f.readline(MAX_LINE_BYTES+1)
            if len(line)>MAX_LINE_BYTES:raise UsageError('too_large')
            if not line:break
            offset+=len(line)
            if offset>MAX_BYTES:raise UsageError('too_large')
            if not line.endswith(b'\n'):
                warnings.append('incomplete_tail');break
            try: x=json.loads(line)
            except (ValueError,UnicodeError):raise UsageError('malformed') from None
            if not isinstance(x,dict):raise UsageError('malformed')
            p=x.get('payload',{})
            if x.get('type')=='turn_context':
                value=p.get('model') if isinstance(p,dict) else None
                active_model=value if isinstance(value,str) and re.fullmatch(r'[a-z0-9][a-z0-9._-]{0,99}',value) else None
            if x.get('type')=='session_meta':
                if meta or not isinstance(p,dict) or p.get('id')!=chat or p.get('cli_version')!=version:raise UsageError('identity')
                meta=True
            if x.get('type')!='event_msg' or not isinstance(p,dict) or p.get('type')!='token_count':continue
            info=p.get('info')
            if info is None:continue
            if not isinstance(info,dict) or not set(info)<= {'total_token_usage','last_token_usage','model_context_window','last_usage_includes_reasoning'}:raise UsageError('unsupported')
            u=info.get('total_token_usage')
            if u is None:continue
            if not isinstance(u,dict) or not set(u)<=set(FIELDS)|{'cache_write_input_tokens'}:raise UsageError('unsupported')
            numeric={k:u.get(k) for k in FIELDS}
            if normalize(numeric)['status'] in {'invalid','unsupported'}:raise UsageError('malformed')
            if any(v is not None and v>9007199254740991 for v in numeric.values()):raise UsageError('unsupported')
            stamp(x.get('timestamp'))
            if latest and stamp(x['timestamp'])<stamp(latest['source_at']):raise UsageError('source_changed')
            if active_model:models.add(active_model)
            else:model_complete=False
            if len(models)>32:raise UsageError('unsupported')
            if latest and any(numeric[k] is not None and latest['usage'][k] is not None and numeric[k]<latest['usage'][k] for k in FIELDS):
                model_complete=False; cumulative_continuous=False
            latest={'usage':numeric,'source_at':x['timestamp'],'models':sorted(models),'model_complete':model_complete}
            if u.get('cache_write_input_tokens') is not None:warnings.append('cache_write_uninterpreted')
        after=os.fstat(f.fileno())
        if (before.st_ino,before.st_size,before.st_mtime_ns)!=(after.st_ino,after.st_size,after.st_mtime_ns):raise UsageError('source_changed')
    if not meta:raise UsageError('identity')
    if latest is None:raise UsageError('missing_usage')
    if normalize(latest['usage'])['status']=='partial':warnings.append('missing_components')
    # Estimate the current verified cumulative vector, not a historical interval.
    # A prior source-change warning does not invalidate this freshly checked basis.
    if cumulative_continuous and model_complete and normalize(latest['usage'])['status']=='complete':
        latest['cost_basis']='current_cumulative'
    latest.update(profile=PROFILE,version=version,source_id=hashlib.sha256(f'{path}:{before.st_dev}:{before.st_ino}'.encode()).hexdigest(),captured_at=now(),warnings=sorted(set(warnings)))
    return latest

def validate(data, workspace=None):
    if not isinstance(data,dict) or set(data)!={'schema_version','workspace_id','chats'} or (type(data['schema_version']) is not int or data['schema_version']!=1) or not re.fullmatch('[0-9a-f]{20}',data['workspace_id']) or (workspace and data['workspace_id']!=workspace):raise UsageError('invalid_snapshot')
    if not isinstance(data['chats'],dict) or len(data['chats'])>MAX_CHATS:raise UsageError('invalid_snapshot')
    for cid,row in data['chats'].items():
        if not UUID.fullmatch(cid) or set(row)!={'provider','task_ids','snapshot','last_attempt_at','error'} or row['provider']!='codex':raise UsageError('invalid_snapshot')
        if not isinstance(row['task_ids'],list) or len(set(row['task_ids']))!=len(row['task_ids']) or any(not isinstance(t,str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,100}',t) for t in row['task_ids']):raise UsageError('invalid_snapshot')
        stamp(row['last_attempt_at'])
        if row['error'] is not None and row['error'] not in ERRORS:raise UsageError('invalid_snapshot')
        s=row['snapshot']
        if s is None:continue
        required={'usage','source_at','profile','version','source_id','captured_at','warnings'}
        if not required<=set(s) or not set(s)<=required|{'models','model_complete','cost_basis'} or s['profile']!=PROFILE or not supported_version(s['version']) or not re.fullmatch('[0-9a-f]{64}',s['source_id']):raise UsageError('invalid_snapshot')
        if 'cost_basis' in s and (s['cost_basis']!='current_cumulative' or not s.get('model_complete') or normalize(s['usage'])['status']!='complete'):raise UsageError('invalid_snapshot')
        if 'models' in s or 'model_complete' in s:
            models=s.get('models')
            if not isinstance(models,list) or len(models)>32 or any(not isinstance(m,str) or not re.fullmatch(r'[a-z0-9][a-z0-9._-]{0,99}',m) for m in models) or len(set(models))!=len(models) or type(s.get('model_complete')) is not bool:raise UsageError('invalid_snapshot')
        if set(s['usage'])!=set(FIELDS) or normalize(s['usage'])['status'] in {'invalid','unsupported'}:raise UsageError('invalid_snapshot')
        if any(v is not None and v>9007199254740991 for v in s['usage'].values()):raise UsageError('invalid_snapshot')
        stamp(s['source_at']);stamp(s['captured_at'])
        if not isinstance(s['warnings'],list) or any(w not in WARNINGS for w in s['warnings']):raise UsageError('invalid_snapshot')
    return data

def atomic(path,data):
    validate(data); tmp=None
    try:
        with tempfile.NamedTemporaryFile('w',dir=path.parent,delete=False) as f:
            tmp=Path(f.name);os.chmod(tmp,0o600);json.dump(data,f);f.flush();os.fsync(f.fileno())
        if tmp.stat().st_size > MAX_SNAPSHOT_BYTES: raise UsageError("too_large")
        validate(json.loads(tmp.read_text()));os.replace(tmp,path)
    finally:
        if tmp:tmp.unlink(missing_ok=True)

def workspace_id(root):return hashlib.sha256(str(Path(root).resolve()).encode()).hexdigest()[:20]
def pending_row(root, chats):
    marker=confined(Path(root)/'usage.pending.json',root)
    if not marker.exists():return
    if marker.stat().st_size>16384:raise UsageError('invalid_snapshot')
    pending=json.loads(marker.read_text())
    if set(pending)!={'chat','task_ids','at'} or not UUID.fullmatch(pending['chat']):raise UsageError('invalid_snapshot')
    stamp(pending['at'])
    # A failed new publication must never hide the last valid snapshot.
    if pending['chat'] not in chats and len(chats) >= MAX_CHATS:
        return
    row=chats.setdefault(pending['chat'],{'provider':'codex','task_ids':pending['task_ids'],'snapshot':None,'last_attempt_at':pending['at'],'error':None})
    row.update(error='publication_failed',last_attempt_at=pending['at'])

def load_saved(root):
    path=Path(root)/'usage.snapshot.json'
    if not path.exists() and not (Path(root)/'usage.pending.json').exists():return {'state':'empty','chats':{}}
    try:
        confined(path,root)
        if path.exists() and path.stat().st_size>MAX_SNAPSHOT_BYTES:raise UsageError('invalid_snapshot')
        d=json.loads(path.read_text()) if path.exists() else {'schema_version':1,'workspace_id':workspace_id(root),'chats':{}}
        pending_row(root,d['chats']);validate(d,workspace_id(root))
        return {'state':'saved','chats':d['chats']}
    except (OSError,ValueError,TypeError,KeyError,UsageError):return {'state':'invalid','chats':{}}

def refresh(root,allowlist,chat,tasks_path=None):
    root=Path(root).resolve(); path=confined(root/'usage.snapshot.json',root)
    config=json.loads(Path(allowlist).read_text())
    dynamic=config.get('selection')=='dashboard_tasks'
    selected=config.get('chats',{}).get(chat)
    if not UUID.fullmatch(chat) or (not dynamic and not selected) or config.get('workspace_id')!=workspace_id(root):raise UsageError('identity')
    tasks=json.loads(confined(Path(tasks_path) if tasks_path else root/'tasks.json',root).read_text())['tasks']
    from task_chats import codex_ids
    links=sorted({t['id'] for t in tasks if chat in codex_ids(t)})
    if not links or (not dynamic and links!=sorted(selected['task_ids'])):raise UsageError('identity')
    lock=confined(root/'usage.snapshot.lock',root)
    with os.fdopen(os.open(lock,os.O_CREAT|os.O_RDWR|os.O_NOFOLLOW,0o600),'w') as f:
        try:fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:raise UsageError('busy') from None
        if path.exists() and path.stat().st_size > MAX_SNAPSHOT_BYTES: raise UsageError('too_large')
        old=validate(json.loads(path.read_text()),workspace_id(root)) if path.exists() else {'schema_version':1,'workspace_id':workspace_id(root),'chats':{}}
        pending_row(root,old['chats']);validate(old,workspace_id(root))
        if chat not in old['chats'] and len(old['chats']) >= MAX_CHATS:
            raise UsageError('too_large')
        previous=old['chats'].get(chat,{}).get('snapshot'); snap=previous; error=None;attempt=now()
        marker=confined(root/'usage.pending.json',root)
        with os.fdopen(os.open(marker,os.O_CREAT|os.O_TRUNC|os.O_WRONLY|os.O_NOFOLLOW,0o600),'w') as pending:
            json.dump({'chat':chat,'task_ids':links,'at':attempt},pending);pending.flush();os.fsync(pending.fileno())
        try:
            dbpath=confined(config['database'],config['source_root'])
            with closing(sqlite3.connect(dbpath.as_uri()+'?mode=ro',uri=True)) as db:
                row=db.execute('select rollout_path,cli_version from threads where id=?',(chat,)).fetchone()
            if not row:raise UsageError('missing_source')
            if dynamic:
                # Current task records are the selection; source paths still stay in log roots.
                roots=config.get('rollout_roots',[])
                if not roots or not any(Path(row[0]).absolute().is_relative_to(Path(r).absolute()) for r in roots):raise UsageError('path_denied')
            elif row[0]!=selected.get('source_path'):raise UsageError('path_denied')
            if Path(row[0]).suffix!='.jsonl':raise UsageError('path_denied')
            candidate=capture(row[0],config['source_root'],chat,row[1])
            if previous:
                if stamp(candidate['source_at'])<stamp(previous['source_at']) and candidate['source_id']==previous['source_id']:raise UsageError('older_source')
                decreased=any(candidate['usage'][k] is not None and previous['usage'][k] is not None and candidate['usage'][k]<previous['usage'][k] for k in FIELDS)
                if decreased or candidate['source_id']!=previous['source_id'] or 'discontinuity' in previous['warnings']:candidate['warnings']=sorted(set(candidate['warnings']+['discontinuity']))
            snap=candidate
        except UsageError as exc:error=str(exc) if str(exc) in ERRORS else 'unsupported'
        except PermissionError:error='permission'
        except FileNotFoundError:error='missing_source'
        except (OSError,sqlite3.Error):error='missing_source'
        old['chats'][chat]={'provider':'codex','task_ids':links,'snapshot':snap,'last_attempt_at':attempt,'error':error}
        try:atomic(path,old)
        except OSError:
            # One bounded retry to mark retained data stale after a failed publish.
            old['chats'][chat].update(snapshot=previous,error='publication_failed')
            try:atomic(path,old)
            except OSError:pass
            raise UsageError('publication_failed') from None
        marker.unlink(missing_ok=True)
        return old['chats'][chat]

def refresh_selected(root, allowlist, tasks_path=None):
    """Explicit server action for configured task-linked sources; never all host sessions."""
    summary={'enabled':True,'updated':0,'failed':0}
    try:
        config_path=Path(allowlist)
        if config_path.stat().st_size>1024*1024:raise UsageError('too_large')
        config=json.loads(config_path.read_text())
        if config.get('workspace_id')!=workspace_id(root):raise UsageError('identity')
        records=json.loads(Path(tasks_path or Path(root)/'tasks.json').read_text())['tasks']
        from task_chats import codex_ids
        linked=set().union(*(codex_ids(t) for t in records))
        if config.get('selection')=='dashboard_tasks':
            selected={cid:{} for cid in sorted(linked)}
        else:
            selected=config.get('chats')
        if not isinstance(selected,dict) or len(selected)>MAX_CHATS or any(not UUID.fullmatch(cid) for cid in selected):raise UsageError('identity')
    except (OSError,ValueError,KeyError,TypeError,AttributeError,UsageError):
        summary['failed']=1
        return summary
    for chat in selected:
        if chat not in linked:continue
        try:
            result=refresh(root,allowlist,chat,tasks_path=tasks_path)
            summary['failed' if result['error'] else 'updated']+=1
        except (OSError,ValueError,KeyError,TypeError,AttributeError,UsageError):
            # Never expose exception text, private paths or source content to HTTP.
            summary['failed']+=1
    return summary

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--workspace',required=True);p.add_argument('--allowlist',required=True);p.add_argument('--chat',required=True);a=p.parse_args()
    try:
        result=refresh(a.workspace,a.allowlist,a.chat);print(json.dumps({'chat':a.chat,'status':result['error'] or 'saved'}));raise SystemExit(1 if result['error'] else 0)
    except (UsageError,OSError,ValueError,KeyError,TypeError) as e:
        print(json.dumps({'status':str(e) if isinstance(e,UsageError) and str(e) in ERRORS else 'invalid_snapshot'}));raise SystemExit(1)
