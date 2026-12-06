#!/usr/bin/env python3
"""Coordinator-only manual execution records. No network, dispatch or model calls.

All commands that mutate tasks require the SHA-256 revision returned by inspect.
Receipt JSON is untrusted data; review/accept are separate local operations.
"""
import argparse
import copy
import hashlib
import json
import os
import re
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

LIMIT = 2 * 1024 * 1024
PHASES = {'sending':'unknown','prepared':'waiting','sent':'waiting','started':'running',
          'reported_complete':'review','review':'review','accepted':'done',
          'unknown':'unknown','stop_requested':'blocked','blocked':'blocked'}


def now(): return datetime.now(timezone.utc).isoformat()
def digest(raw): return hashlib.sha256(raw).hexdigest()
def canonical(value): return json.dumps(value, sort_keys=True, ensure_ascii=False).encode()
def identity(value):
    if not isinstance(value,str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_-]{0,99}',value):
        raise ValueError('Invalid identity')
    return value


def clean(value):
    """Small exportable text, never a credential or local absolute path."""
    if not isinstance(value,str) or len(value)>12000: raise ValueError('Invalid text')
    if re.search(r'(?i)(?:bearer\s+|sk-[a-z0-9]{12}|(?:api[_-]?key|token|password|secret)\s*[:=]|file://|/Users/|/home/|/etc/|[A-Z]:\\)',value):
        raise ValueError('Private path or credential-like text is not allowed')
    if re.search(r'(?<![A-Za-z0-9:/])/(?:[A-Za-z0-9_.-]+/)+',value) or re.search(r'https?://[^\s]*[?#@]',value):
        raise ValueError('Private paths or secret-bearing links are not exportable')
    return value


def timestamp(value):
    t=datetime.fromisoformat(value.replace('Z','+00:00'))
    if t.tzinfo is None or t>datetime.now(timezone.utc): raise ValueError('Invalid observation time')
    return t


def safe_link(value,provider,kind):
    if value is None: return None
    u=urlsplit(value)
    if u.username or u.password or u.query or u.fragment: raise ValueError('Unsafe link')
    if provider=='codex' and kind=='session' and re.fullmatch(r'codex://threads/[0-9a-f-]{36}',value): return value
    # Only the verified product entry is offered for Grok. Session IDs are locators,
    # not guessed deep links. Additional URL shapes require separate validation.
    if provider=='grok_bot' and kind=='executor' and value=='https://x.ai/bot': return value
    raise ValueError('Unverified product/session link; use an explicit locator')


def confined(root,relative):
    p=Path(relative)
    if p.is_absolute() or '..' in p.parts or not p.parts: raise ValueError('Unsafe artifact path')
    root=Path(root).resolve(); target=root
    for part in p.parts:
        target=target/part
        if target.is_symlink(): raise ValueError('Symlinks are not allowed')
    if not target.resolve().is_relative_to(root): raise ValueError('Artifact outside staging')
    return target


def file_bytes(root,relative):
    p=confined(root,relative)
    if p.suffix.lower() not in {'.txt','.md','.csv','.json','.pdf','.png','.jpg'}: raise ValueError('Unsupported artifact type')
    # Resolve every component relative to an open directory; a swapped symlink
    # must not turn an approved staging path into an arbitrary local file read.
    directory=os.open(Path(root).resolve(),os.O_RDONLY|os.O_DIRECTORY)
    try:
        for part in Path(relative).parts[:-1]:
            child=os.open(part,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW,dir_fd=directory)
            os.close(directory);directory=child
        fd=os.open(Path(relative).name,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK,dir_fd=directory)
    finally:os.close(directory)
    with os.fdopen(fd,'rb') as f:
        import stat
        s=os.fstat(f.fileno())
        if not stat.S_ISREG(s.st_mode) or s.st_size>LIMIT: raise ValueError('Artifact too large or not a regular file')
        raw=f.read(LIMIT+1)
    if len(raw)>LIMIT: raise ValueError('Artifact too large')
    return raw


def active(task): return task['execution']['attempts'][-1]
def project(task):
    business={k:copy.deepcopy(task[k]) for k in ('status','has_started','next','evidence','verified_at') if k in task}
    a=active(task);task['status']=PHASES[a['phase']]
    task['has_started']=a['phase'] not in {'prepared','sent','sending'}
    task['execution_provider']=a['provider'];task['attempt_id']=a['id'];task['agent_id']=a['agent_id']
    task['session_id']=a['remote_session']['id']
    task['next']={'sending':'Submission is unresolved. Do not resend; reconcile the saved dispatch.', 'prepared':'Send the handoff manually, then record sent.',
      'sent':'Bring back an observed update from the executor.',
      'started':'Bring back progress or delivered files.',
      'reported_complete':'Review the received files and delivery.',
      'review':'Review the current artifact version, then accept locally.',
      'accepted':'Delivery accepted for the recorded artifact version.',
      'unknown':'Reconcile manually. Do not resend an uncertain dispatch.',
      'blocked':'Resolve the recorded decision with the coordinator.',
      'stop_requested':'Check in the executor app; remote stop is unconfirmed.'}[a['phase']]
    task['evidence']='Manual record; '+a['phase']+'; '+(a.get('observation') or {}).get('source','local preparation')
    if a.get('transport'):
        task['evidence']='Routine Webhook; '+a['transport']['outcome']+'; HTTP '+str(a['transport'].get('http_status') or 'unknown')
        if a['phase']=='sent':task['next']='Submitted to Grok Bot. Await execution evidence and output; not yet accepted.'
    if a.get('direct'):
        task['evidence']='Direct Grok Bot; '+a['phase']
        if a['phase'] in {'sending','unknown'}:task['next']='Refresh to reconcile the existing message. Do not resend.'
        elif a['phase'] in {'sent','started'}:task['next']='Progress and results update automatically while the local service runs.'
    if a.get('claude'):
        c=a['claude'];state=c.get('state','unresolved')
        task['evidence']='Native Claude Code; '+state+'; last observed '+c.get('observed_at','not yet observed')
        if c.get('error'): task['next']=c['error']
        elif a['phase'] in {'sending','unknown'}: task['next']='Reconcile the saved Claude dispatch. Do not resend.'
        elif a['phase']=='started': task['next']='Progress and results update automatically while the local service runs.'
        elif a['phase']=='blocked': task['next']=('Waiting for your permission in the Claude Terminal. Review and approve or deny there; do not resend.' if c.get('waiting_reason')=='permission' else 'Native session '+state+'. Open the recorded session to resolve permissions or inspect failure.')
        elif a['phase'] in {'reported_complete','review'}: task['next']='Review the saved Claude result and accept this artifact version.'
        if c.get('terminal')=='foreground_failed_use_dock':
            task['next']+=' Terminal was requested but could not be brought forward. Select Terminal in the Dock.'
        if c.get('terminal') in {'open_failed_use_attach_command','unsupported_use_attach_command'}:
            task['next']+=' Terminal could not be opened. Use Copy terminal command in task details.'
    if a.get('codex'):
        task['evidence']='Native Codex CLI; '+a['phase']+'; last observed '+a['codex'].get('observed_at','not yet observed')
        if a['codex'].get('error'):task['next']=a['codex']['error']
        elif a['phase']=='blocked':task['next']='Execution stopped or needs attention. Open the recorded Codex session; reconcile before continuing.'
        elif a['phase'] in {'sent','started'}:task['next']='Progress and results update automatically while the local service runs.'
    task['verified_at']=a.get('accepted_at','')
    task['execution_notice']=task['next']
    task.update(business)
    if a['phase'] in {'blocked','unknown','stop_requested'} or a.get('claude',{}).get('error') or a.get('claude',{}).get('terminal') in {'open_failed_use_attach_command','unsupported_use_attach_command'}:
        task['next']=task['execution_notice']


def manifest_version(a): return digest(canonical(a['artifacts']))

def verify_files(root,a):
    if not a['artifacts']: raise ValueError('No artifacts to review')
    for m in a['artifacts']:
        raw=file_bytes(root,m['path'])
        if len(raw)!=m['size'] or digest(raw)!=m['sha256']: raise ValueError('Artifact changed or unreadable; import a new version')


def register(data,p):
    tid=identity(p['task_id']); aid=identity(p['attempt_id']); dispatch=identity(p['dispatch_id'])
    provider=p['provider']
    if provider not in {'grok_bot','codex','claude_code'}: raise ValueError('Unsupported provider')
    task=next((t for t in data['tasks'] if t['id']==tid),None)
    if task and 'execution' not in task: raise ValueError('Existing legacy task: use a new explicit task identity')
    for t in data['tasks']+data.get('archived_tasks',[]):
        for old in t.get('execution',{}).get('attempts',[]):
            if old['dispatch_id']==dispatch or (t['id']==tid and old['id']==aid): raise ValueError('Duplicate dispatch/attempt; inspect existing record')
    session=p.get('session_id');session=identity(session) if session else None
    if session:
        for t in data['tasks']:
            if 'execution' in t:
                old=active(t)
                if old['provider']==provider and old['remote_session']['id']==session and old['phase']!='accepted':
                    raise ValueError('Session already has an unresolved dispatch')
    fields={k:clean(p[k]) for k in ('goal','input_version','acceptance','authorization','output_instructions','method')}
    if any(not v.strip() for v in fields.values()): raise ValueError('Handoff fields are required')
    prior=None
    if task:
        prior=active(task)
        if not p.get('acknowledge_prior_may_continue'): raise ValueError('Reassignment must acknowledge old remote work may continue')
        checkpoint=clean(p['checkpoint']);external_actions=clean(p['external_actions'])
    else:
        checkpoint=external_actions='None recorded'
        task=dict(id=tid,title=clean(p['title']),work_type=clean(p.get('work_type','Other work')),status='waiting',next='',verified_at='',evidence='',execution={'coordinator':'codex','attempts':[],'receipts':[],'quarantine':[]})
        data['tasks'].append(task)
    a=dict(id=aid,dispatch_id=dispatch,provider=provider,agent_id=identity(p['agent_id']),
        display_name=clean(p['display_name']),bot_id=identity(p['bot_id']) if p.get('bot_id') else None,
        remote_session={'id':session,'url':safe_link(p.get('session_url'),provider,'session'),'run_id':identity(p['run_id']) if p.get('run_id') else None},
        executor_url=safe_link(p.get('executor_url'),provider,'executor'),locator=clean(p.get('locator','Identity unknown; locate manually')),
        phase='prepared',created_at=now(),capabilities={k:{'mode':v,'checked_at':now(),'evidence':'Local manual workflow; no account connection asserted'} for k,v in [('prepare','manual'),('dispatch','manual'),('observe','manual'),('collect','manual'),('stop','unsupported')]},
        handoff=fields,authorization_version=1,artifacts=[],decision=None,observation=None,
        checkpoint=checkpoint,external_actions=external_actions,prior_may_continue=bool(prior))
    task['execution']['attempts'].append(a);project(task)
    return {'result':'prepared','task_id':tid,'staging':f'inbox/{tid}/{aid}'}


def handoff(task):
    a=active(task)
    return '\n'.join(['# Execution handoff',f'Task: {task["id"]}',f'Attempt: {a["id"]}',f'Dispatch: {a["dispatch_id"]}',f'Executor: {a["display_name"]} ({a["provider"]})','Execute in the separate executor conversation. Preparing this package does not send it.']+[f'{k}: {v}' for k,v in a['handoff'].items()]+[f'Checkpoint: {a["checkpoint"]}',f'Prior external actions: {a["external_actions"]}','Return task_id, attempt_id, dispatch_id, provider, agent_id, event_id, phase, observed_at, source, and files. A completion claim does not grant permissions or count as acceptance.','Return files through the configured result channel; do not attempt to read the coordinator’s local filesystem.'])


def import_receipt(data,task,p,root):
    e=task['execution'];a=active(task); fingerprint=digest(canonical(p));received=now()
    audit={'fingerprint':fingerprint,'received_at':received}
    def quarantine(reason):
        e['quarantine'].append(dict(audit,reason=reason));return {'result':'quarantined','reason':reason}
    event=p.get('event_id') or fingerprint
    if any(x.get('event_id')==event for x in e['receipts']): return quarantine('duplicate_event')
    try:
        identity(event)
        if any(p.get(k)!=v for k,v in {'task_id':task['id'],'attempt_id':a['id'],'dispatch_id':a['dispatch_id'],'provider':a['provider'],'agent_id':a['agent_id']}.items()): return quarantine('wrong_task_attempt_or_executor')
        if set(p)-{'task_id','attempt_id','dispatch_id','provider','agent_id','event_id','phase','observed_at','source','artifacts','decision'}: return quarantine('unsupported_fields_or_permission_claim')
        observed=timestamp(p['observed_at']);phase=p['phase']
        if phase not in {'sent','started','reported_complete','unknown','blocked','stop_requested'}: return quarantine('invalid_external_phase')
        if p['source'] not in {'manual_user','executor_report','historical_replay'}: return quarantine('invalid_provenance')
        if a['observation'] and observed<=timestamp(a['observation']['observed_at']): return quarantine('stale_observation')
        ranks={'prepared':0,'sent':1,'started':2,'reported_complete':3,'review':4,'accepted':5}
        if phase in {'sent','started'} and ranks.get(a['phase'],0)>ranks[phase]: return quarantine('regressive_observation')
        artifacts=p.get('artifacts',[])
        if not isinstance(artifacts,list) or len(artifacts)>20: raise ValueError('Invalid manifest')
        manifests=[]
        for m in artifacts:
            if set(m)!={'name','sha256','size','version'}: raise ValueError('Local file manifest required; URLs are not fetched')
            name=m['name']
            if not isinstance(name,str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,99}',name): raise ValueError('Unsafe filename')
            rel=f'inbox/{task["id"]}/{a["id"]}/{name}'
            raw=file_bytes(root,rel)
            if m['sha256']!=digest(raw) or m['size']!=len(raw): raise ValueError('Artifact hash/size mismatch')
            version=clean(m['version'])
            if not version.strip(): raise ValueError('Artifact version required')
            manifests.append(dict(path=rel,sha256=digest(raw),size=len(raw),version=version,source=p['source'],attempt_id=a['id']))
        decision=p.get('decision')
        if decision:
            if set(decision)!={'id','version','question','recommendation','impact'} or type(decision['version']) is not int or decision['version']<1: raise ValueError('Invalid decision')
            decision={k:identity(v) if k=='id' else v if k=='version' else clean(v) for k,v in decision.items()}
            old=a['decision']
            if old and decision['id']==old['id'] and decision['version']<=old['version']: return quarantine('stale_decision')
        for m in manifests:
            raw=file_bytes(root,m['path'])
            if digest(raw)!=m['sha256']: raise ValueError('Staging changed during import')
            stored=f'artifacts/{task["id"]}/{a["id"]}/{m["sha256"]}{Path(m["path"]).suffix.lower()}'
            dest=confined(root,stored);dest.parent.mkdir(parents=True,exist_ok=True)
            if dest.exists():
                if digest(file_bytes(root,stored))!=m['sha256']: raise ValueError('Stored artifact changed')
            else:
                with dest.open('xb') as f:f.write(raw)
            m['path']=stored
        # Only validated, bounded provenance is stored. Raw remote input never enters HTML.
        e['receipts'].append(dict(audit,event_id=event,attempt_id=a['id'],phase=phase,observed_at=p['observed_at'],source=p['source']))
        if manifests and manifests!=a['artifacts']:
            if task['status'] in {'review','done'} and not task.get('review_delivery') and a['artifacts']:
                task['review_delivery']={'attempt':a['id'],'artifacts':copy.deepcopy(a['artifacts']),'phase':a['phase'],'source':'preserved prior delivery'}
            a.setdefault('artifact_history',[]).append(a['artifacts'])
            a['artifacts']=manifests
            a.pop('review',None);a.pop('accepted_at',None)
        if phase=='reported_complete' or manifests:
            a['phase']='reported_complete'
            a.pop('review',None);a.pop('accepted_at',None)
        else: a['phase']=phase
        a['observation']={'observed_at':p['observed_at'],'received_at':received,'source':p['source']}
        if decision:a['decision']=decision
        project(task)
        return {'result':'recorded','phase':a['phase']}
    except (ValueError,KeyError,TypeError,OSError): return quarantine('invalid_or_unsafe_receipt')


from coordinator_entry import guarded

@guarded(path_is_file=True)
def mutate(path,revision,action,p):
    path=Path(path).resolve();lock=path.with_suffix('.dashboard.lock');acquired=False
    try:
        fd=os.open(lock,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600);os.close(fd);acquired=True
        raw=path.read_bytes()
        if digest(raw)!=revision: raise ValueError('Revision conflict: inspect again')
        data=json.loads(raw)
        if action=='relationships':
            from task_chats import change
            result=change(data,p)
        elif action=='register': result=register(data,p)
        else:
            task=next(t for t in data['tasks'] if t['id']==p['target_task'])
            a=active(task)
            if action=='import': result=import_receipt(data,task,p['receipt'],path.parent)
            elif action in {'review','accept'}:
                verify_files(path.parent,a)
                version=manifest_version(a)
                if p['artifact_version']!=version: raise ValueError('Stale artifact version')
                if a['phase'] not in {'reported_complete','review'}: raise ValueError('Delivery is not ready for review')
                if a.get('decision') and not a['decision'].get('resolved'): raise ValueError('Resolve the pending decision first')
                if action=='accept':
                    if not a.get('review') or a['review']['version']!=version: raise ValueError('Review the current version first')
                    a['phase']='accepted';a['accepted_at']=now()
                else:
                    a['review']={'version':version,'reviewer':clean(p['reviewer']),'note':clean(p['note']),'at':now()};a['phase']='review'
                    if not p['note'].strip() or not p['reviewer'].strip(): raise ValueError('Reviewer and evidence note required')
                project(task)
                task['review_delivery']={'attempt':a['id'],'artifacts':copy.deepcopy(a['artifacts']),'phase':a['phase'],'source':'explicit local review'}
                task['status']='done' if action=='accept' else 'review'
                task['verified_at']=a.get('accepted_at','')
                result={'result':a['phase']}
            elif action=='decide':
                d=a['decision']
                if not d or d['id']!=p['decision_id'] or d['version']!=p['decision_version'] or d.get('resolved'): raise ValueError('Stale decision')
                d['resolved']={'response':clean(p['response']),'at':now()}
                result={'result':'decision recorded; authorization unchanged'}
            else: raise ValueError('Unknown operation')
        data['updated_at']=now()
        new=json.dumps(data,ensure_ascii=False,indent=2).encode()+b'\n'
        if path.read_bytes()!=raw: raise ValueError('Concurrent writer changed tasks')
        with tempfile.NamedTemporaryFile(dir=path.parent,delete=False) as f:
            f.write(new);f.flush();os.fsync(f.fileno());temp=Path(f.name)
        try:
            path.with_suffix('.dashboard-backup.json').write_bytes(raw)
            if path.read_bytes()!=raw: raise ValueError('Concurrent writer changed tasks')
            os.replace(temp,path)
        finally:temp.unlink(missing_ok=True)
        return dict(result,revision=digest(new))
    finally:
        if acquired:lock.unlink(missing_ok=True)


def display(task,root):
    """Safe derived view; never mark changed/unreadable accepted bytes as done."""
    t=copy.deepcopy(task);a=active(t)
    if a['artifacts']:
        try:verify_files(root,a)
        except (ValueError,OSError):
            a['phase']='review';a.pop('accepted_at',None)
            project(t)
            if t['status']=='done':t['status']='review'
            t['next']='Artifact changed or unavailable. Import and review a new version.'
    t['execution_view']={'coordinator':'Codex','executor':a['display_name'],'provider':a['provider'],'phase':a['phase'],
        'transport':a.get('transport'),'result_transport':a.get('result_transport'),'locator':a['locator'],'bot_id':a['bot_id'],'session_id':a['remote_session']['id'],'run_id':a['remote_session']['run_id'],
        'executor_url':a['executor_url'],'session_url':a['remote_session']['url'],'observation':a['observation'],
        'version_number':len(t['execution']['attempts']),
        'artifact_history':[{'attempt_id':x['id'],'version_number':i+1,'artifacts':x['artifacts']} for i,x in enumerate(t['execution']['attempts'][:-1])],
        'artifacts':a['artifacts'],'artifact_version':manifest_version(a),'decision':a['decision'],
        'attempts':[{'id':x['id'],'dispatch_id':x['dispatch_id'],'provider':x['provider'],'phase':x['phase'],'checkpoint':x['checkpoint'],'prior_may_continue':x['prior_may_continue']} for x in t['execution']['attempts']],
        'quarantine_count':len(t['execution']['quarantine']),'handoff':handoff(t)}
    # Raw audit/authorization records stay in the coordinator's local store.
    del t['execution']
    return t


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--tasks',type=Path,required=True)
    parser.add_argument('action',choices=['inspect','handoff','register','import','review','accept','decide','relationships'])
    parser.add_argument('--revision');parser.add_argument('--input',type=Path);parser.add_argument('--task')
    args=parser.parse_args()
    if args.action=='inspect':
        raw=args.tasks.read_bytes();data=json.loads(raw)
        print(json.dumps({'revision':digest(raw),'tasks':[{'id':t['id'],'phase':active(t)['phase'],'artifact_version':manifest_version(active(t))} for t in data['tasks'] if 'execution'in t]},indent=2));return
    if args.action=='handoff':
        print(handoff(next(t for t in json.loads(args.tasks.read_bytes())['tasks'] if t['id']==args.task)));return
    if not args.revision or not args.input:parser.error('--revision and --input are required for writes')
    if args.input.stat().st_size>128000:raise ValueError('Input too large')
    print(json.dumps(mutate(args.tasks,args.revision,args.action,json.loads(args.input.read_text())),indent=2))

if __name__=='__main__':
    try:main()
    except (ValueError,KeyError,TypeError,OSError,StopIteration) as e:
        raise SystemExit('Record operation refused: '+str(e))
