"""Durable per-attempt transport journal. Task identity stays in tasks.json."""
from contextlib import contextmanager
import copy
import fcntl
import json
import os
from pathlib import Path
import tempfile
import time
from execution_records import active, canonical, confined, digest, identity
from grok_dispatch import find, records

TERMINAL={'completed','cancelled','failed','unknown'}

def write(path,value):
    with tempfile.NamedTemporaryFile(mode='w',dir=path.parent,delete=False) as f:
        json.dump(value,f,ensure_ascii=False);f.flush();os.fsync(f.fileno());name=f.name
    os.chmod(name,0o600);os.replace(name,path)

def initial(directory,task_id,attempt_id,mock):
    value=dict(task_id=task_id,attempt_id=attempt_id,mock=mock,status='starting',thread_id=None,turn_id=None,
               seq=0,events=[],messages=[],approvals={},controls=[],heartbeat=time.time(),detail='Starting local runtime')
    write(Path(directory)/'live.json',value)

@contextmanager
def transaction(directory):
    directory=Path(directory)
    with (directory/'live.lock').open('a') as lock:
        os.chmod(lock.name,0o600);fcntl.flock(lock,fcntl.LOCK_EX)
        data=json.loads((directory/'live.json').read_text())
        yield data
        write(directory/'live.json',data)

def event(s,kind,**payload):
    s['seq']+=1;s['heartbeat']=time.time()
    s['events'].append(dict(seq=s['seq'],type=kind,**payload))
    s['events']=s['events'][-4096:]

def locate(workspace,task_id,attempt_id=None):
    w=Path(workspace);t=find(json.loads((w/'tasks.json').read_text()),identity(task_id));a=active(t)
    if attempt_id and a['id']!=attempt_id:raise ValueError('Attempt changed; inspect the latest task')
    b=a.get('codex',{})
    if b.get('transport')!='app-server':raise ValueError('This session does not support interactive controls')
    return t,a,confined(w,b['live']).parent

def load(directory):
    path=Path(directory)/'live.json'
    if path.stat().st_size>8*1024*1024:raise ValueError('Interactive journal exceeds supported size')
    return json.loads(path.read_text())

def public(s):
    result={k:copy.deepcopy(s[k]) for k in ('task_id','attempt_id','mock','status','thread_id','turn_id','seq','messages','detail')}
    result['approvals']=[{k:copy.deepcopy(v[k]) for k in ('id','kind','preview','can_accept','state')} for v in s['approvals'].values() if v['state'] in {'pending','sending'}]
    if s['status'] not in TERMINAL and time.time()-s['heartbeat']>15:
        result.update(status='disconnected',detail='Runtime heartbeat missing. Cancellation is not confirmed; do not start a replacement task.')
    return result

def list_sessions(workspace):
    from sync_state import basis
    data=json.loads((Path(workspace)/'tasks.json').read_text());result=[]
    for t in reversed(data['tasks']):
        if not t.get('execution'):continue
        a=active(t);b=a.get('codex',{})
        if b.get('transport')!='app-server':continue
        try:
            s=public(load(confined(workspace,b['live']).parent))
            s['history']=[]
            for prior in t['execution']['attempts'][-6:-1]:
                if prior.get('codex',{}).get('transport')!='app-server':continue
                old=load(confined(workspace,prior['codex']['live']).parent)
                s['history'].extend(dict(m,key=prior['id']+':'+m['id']) for m in old['messages'])
            s.update(title=t['title'],basis_revision=basis(a),can_reply=a['phase'] in {'reported_complete','review','accepted'} or resumable(a),phase=a['phase'])
            result.append(s)
        except (OSError,ValueError):continue
        if len(result)>=50:break
    return {'sessions':result}

def resumable(a):
    return a.get('codex',{}).get('transport')=='app-server' and a.get('codex',{}).get('outcome')=='cancelled' and bool(a['codex'].get('rollout_stamp'))

def control(workspace,body):
    if set(body)-{'task_id','attempt_id','turn_id','control_id','action','approval_id'}:raise ValueError('Unsupported control fields')
    cid=identity(body['control_id']);action=body['action']
    if action not in {'cancel','accept','decline'}:raise ValueError('Unsupported control action')
    fingerprint=digest(canonical(body))
    with records(Path(workspace)/'tasks.json') as data:
        a=active(find(data,identity(body['task_id'])))
        if a['id']!=body['attempt_id'] or a.get('codex',{}).get('transport')!='app-server':raise ValueError('Stale attempt')
        directory=confined(workspace,a['codex']['live']).parent
        with transaction(directory) as s:
            previous=next((x for x in s['controls'] if x['id']==cid),None)
            if previous:
                if previous['fingerprint']!=fingerprint:raise ValueError('Changed duplicate control')
                return {'status':previous['status'],'control_id':cid}
            if body['turn_id']!=s['turn_id'] or s['status'] in TERMINAL:raise ValueError('Stale or settled turn')
            if time.time()-s['heartbeat']>15:raise ValueError('Runtime disconnected; control delivery unavailable')
            if action=='cancel':
                if s['status']=='cancelling' or any(x['action']=='cancel' and x['status'] in {'queued','sending'} for x in s['controls']):raise ValueError('Cancellation already requested')
                if not s['turn_id']:raise ValueError('Wait for the native turn identity')
            else:
                approval=s['approvals'].get(body.get('approval_id'))
                if not approval or approval['state']!='pending':raise ValueError('Approval is no longer pending')
                if action=='accept' and not approval['can_accept']:raise ValueError('Approval cannot be safely granted by this client')
                if any(x.get('approval_id')==approval['id'] and x['status'] in {'queued','sending'} for x in s['controls']):raise ValueError('Approval already answered')
            if len(s['controls'])>=200:raise ValueError('Control limit reached')
            s['controls'].append(dict(id=cid,fingerprint=fingerprint,action=action,approval_id=body.get('approval_id'),status='queued',turn_id=s['turn_id']))
            event(s,'control_queued',control_id=cid,action=action)
    return {'status':'queued','control_id':cid}
