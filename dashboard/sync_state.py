"""Private durable reply/observation state. No provider or model calls."""
import copy
import fcntl
import json
import os
from pathlib import Path
import tempfile
from contextlib import contextmanager
from execution_records import active, canonical, digest, identity, now, manifest_version
from grok_dispatch import find
from interactive_state import resumable

@contextmanager
def state(workspace):
    from coordinator_entry import writer
    with writer(workspace):
        with _state(workspace) as data:
            yield data

@contextmanager
def _state(workspace):
    w=Path(workspace); path=w/'.dashboard-sync.json'
    with (w/'.dashboard-sync.lock').open('a') as lock:
        os.chmod(lock.name,0o600); fcntl.flock(lock,fcntl.LOCK_EX)
        data=json.loads(path.read_text()) if path.exists() else {'replies':[], 'observations':{}}
        yield data
        with tempfile.NamedTemporaryFile(mode='w',dir=w,delete=False) as f:
            json.dump(data,f,ensure_ascii=False); f.flush(); os.fsync(f.fileno()); temp=f.name
        os.chmod(temp,0o600); os.replace(temp,path)
        directory=os.open(w,os.O_RDONLY|os.O_DIRECTORY)
        try:os.fsync(directory)
        finally:os.close(directory)

def target(a):
    if a.get('claude'):return 'claude_code:'+str(a['claude'].get('session_id') or a['dispatch_id'])
    if a.get('direct'):return 'grok_bot:'+a['direct']['bot']
    if a.get('codex'):return 'codex:'+str(a['remote_session']['id'] or a['dispatch_id'])
    return None

def basis(a):
    return digest(canonical({'attempt':a['id'],'dispatch':a['dispatch_id'],'target':target(a),
        'authorization':a['handoff']['authorization'],'authorization_version':a['authorization_version'],
        'artifacts':manifest_version(a),'decision':a.get('decision')}))

def submit(workspace,body):
    from workspace_snapshot import require_local
    require_local(workspace,body.get('task_id'))
    if set(body)!={'task_id','reply_id','basis_revision','text'}:raise ValueError('Unsupported reply fields')
    tid=identity(body['task_id']); rid=identity(body['reply_id'])
    text=body['text']
    if not isinstance(text,str) or not text.strip() or len(text)>6000:raise ValueError('Reply must contain 1–6000 characters')
    from execution_records import clean
    clean(text)
    fingerprint=digest(canonical(body))
    with state(workspace) as s:
        old=next((r for r in s['replies'] if r['reply_id']==rid),None)
        if old:
            if old['fingerprint']!=fingerprint:raise ValueError('Changed duplicate reply')
            return public_reply(old)
        if any(r['task_id']==tid and r['status'] in {'dispatching','unknown'} for r in s['replies']):
            raise ValueError('An earlier reply has unresolved delivery. Reconcile it before submitting another.')
        task=find(json.loads((Path(workspace)/'tasks.json').read_bytes()),tid)
        a=active(task)
        if not target(a):raise ValueError('This task has no supported native binding')
        if body['basis_revision']!=basis(a):raise ValueError('Task/result changed. Review the latest version before sending.')
        if a.get('decision') and not a['decision'].get('resolved'):raise ValueError('Resolve this decision through the recorded native/coordinator surface')
        if a.get('claude',{}).get('waiting_reason') or a['phase'] in {'unknown','sending','blocked','stop_requested','prepared'} and not resumable(a):
            raise ValueError('Resolve the current execution before sending a reply')
        if len([r for r in s['replies'] if r['status'] in {'queued','dispatching'}])>=100:raise ValueError('Reply queue is full')
        record=dict(body,fingerprint=fingerprint,target=target(a),provider=a['provider'],
                    attempt_id=a['id'],dispatch_id='reply-'+rid,status='queued',created_at=now(),detail='Saved locally; not yet sent')
        s['replies'].append(record)
        return public_reply(record)

def public_reply(r):
    return {k:r[k] for k in ('reply_id','status','created_at','detail','text') if k in r}

def decorate(tasks,workspace):
    path=Path(workspace)/'.dashboard-sync.json'
    saved=json.loads(path.read_text()) if path.exists() else {'replies':[], 'observations':{}}
    raw=json.loads((Path(workspace)/'tasks.json').read_text())
    originals={t['id']:t for t in raw['tasks']}
    for t in tasks:
        original=originals.get(t['id'],{})
        if not original.get('execution'):continue
        a=active(original); key=target(a)
        o=saved['observations'].get(t['id'],{})
        if o.get('error'):
            t['next']=o['error']+' Last recorded phase: '+a['phase']
        t['reply_view']={'supported':bool(key),'basis_revision':basis(a),'target':key,
            'replies':[public_reply(r) for r in saved['replies'] if r['task_id']==t['id']][-10:],
            'observation':saved['observations'].get(t['id'],{}),
            'unavailable_reason':('Resolve the current execution or permission request in the native session before replying.' if a['phase'] in {'unknown','sending','blocked','stop_requested','prepared'} and not resumable(a) or a.get('decision') and not a['decision'].get('resolved') else None)}
