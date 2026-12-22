"""Interactive Codex attempts over the existing execution/artifact registry."""
import copy
import json
import os
from pathlib import Path
import subprocess
import sys
import threading
from execution_records import active, canonical, clean, confined, digest, identity, import_receipt, manifest_version, now, project, register, verify_files, file_bytes, LIMIT
from grok_dispatch import find, records
from grok_cli import publish
from interactive_state import initial, load, resumable, public, transaction, event


def mock_route():
    return dict(executable=sys.executable,version='local-protocol-mock-v1',account='fictional-local-account',account_label='Local mock — no account',plan='none',model='local-mock',provider='Local mock',billing='No model calls or charges',inference_verified=False,disabled_mcp=[],mode='mock',transport='app-server')

def verify_route(route,cwd):
    if route.get('mode')=='mock':
        if route!=mock_route():raise ValueError('Invalid local mock route')
    else:
        from workspace_runtime import inspect, same_identity
        same_identity(route,inspect(route['executable'],cwd))

def execute(workspace,spec,revision):
    w=Path(workspace).resolve();tid,aid,did=(identity(spec[k]) for k in ('task_id','attempt_id','dispatch_id'))
    fingerprint=digest(canonical(spec));raw=(w/'tasks.json').read_bytes();data=json.loads(raw)
    for t in data['tasks']+data.get('archived_tasks',[]):
        for a in t.get('execution',{}).get('attempts',[]):
            if a['dispatch_id']==did:
                if a.get('codex',{}).get('request_hash')!=fingerprint:raise ValueError('Changed duplicate dispatch')
                return {'result':'already_reserved_no_resend','task_id':tid}
    route=spec['subscription_route'];cwd=Path(spec['cwd']).resolve(strict=True)
    if cwd==w or cwd.is_relative_to(w) or w.is_relative_to(cwd):raise ValueError('Dedicated execution directory required')
    verify_route(route,str(cwd))
    from workflow_scope import verify as verify_scope, prompt as scope_prompt
    scope=copy.deepcopy(spec.get('file_scope',{'workflow':None,'context':[],'output_files':[]}));verify_scope(scope)
    output_baseline={name:digest(file_bytes(cwd,name)) if (cwd/name).exists() else None for name in scope['output_files']}
    directory=confined(w,'.codex-runs/'+did);predecessor=None
    with records(w/'tasks.json',revision) as data:
        prior=next((t for t in data['tasks'] if t['id']==tid),None)
        if prior:
            old=active(prior);b=old.get('codex',{})
            if b.get('transport')!='app-server' or b.get('subscription_route')!=route or b['cwd']!=str(cwd):raise ValueError('Session identity or scope changed')
            cancelled=resumable(old)
            if old['phase'] not in {'reported_complete','review','accepted'} and not cancelled:raise ValueError('Native turn is not settled')
            if not cancelled:verify_files(w,old)
            if spec.get('basis_artifact_version')!=manifest_version(old):raise ValueError('Stale artifact basis')
            if b.get('file_scope',{'workflow':None,'context':[],'output_files':[]})!=scope:raise ValueError('File scope changed')
            if old['handoff']['authorization']!=spec['authorization']:raise ValueError('Authorization changed')
            prior_live=load(confined(w,b['live']).parent)
            if prior_live['status'] not in {'completed','cancelled'} or prior_live.get('stamp')!=b.get('rollout_stamp'):raise ValueError('Native settlement changed')
            predecessor=old['remote_session']['id']
            if not predecessor:raise ValueError('Missing native session')
            if route.get('mode')!='mock':
                from codex_cli import rollout_stamp
                if rollout_stamp(predecessor)!=b['rollout_stamp']:raise ValueError('Native session changed outside this workspace')
        for t in data['tasks']+data.get('archived_tasks',[]):
            if t['id']!=tid and any(a.get('codex',{}).get('cwd')==str(cwd) for a in t.get('execution',{}).get('attempts',[])):raise ValueError('Directory belongs to another task')
        p=dict(task_id=tid,attempt_id=aid,dispatch_id=did,provider='codex',agent_id='codex-cli',display_name='Local mock' if route.get('mode')=='mock' else 'Codex',
            **{k:clean(spec[k]) for k in ('title','goal','authorization','acceptance')},input_version=aid,output_instructions='Return the complete result and declared files: '+json.dumps(scope['output_files']),method='Follow the authorized workflow: '+str((scope['workflow'] or {}).get('id','none')),acknowledge_prior_may_continue=bool(prior),checkpoint='Explicit continuation of settled native turn',external_actions='Only exact interactive approvals')
        register(data,p)
        from task_review import start_work
        start_work(find(data,tid),spec['goal'],actor='User via Codex conversation')
        a=active(find(data,tid));a['phase']='sending'
        directory.mkdir(parents=True,mode=0o700)
        a['codex']=dict(transport='app-server',cwd=str(cwd),executable=route['executable'],version=route['version'],subscription_route=route,entry_hash=spec.get('entry_hash'),request_hash=fingerprint,
            file_scope=scope,output_baseline=output_baseline,request=str(directory/'request.json'),live='.codex-runs/'+did+'/live.json',predecessor=predecessor)
        b=copy.deepcopy(a['codex']);initial(directory,tid,aid,route.get('mode')=='mock')
        with transaction(directory) as live:
            live['messages'].append(dict(id='user',role='user',text=spec['goal'],complete=True));event(live,'user_message')
        b['prompt']=spec['goal']+'\nAuthorization: '+spec['authorization']+'\nAcceptance: '+spec['acceptance']+'\n'+scope_prompt(scope)+spec.get('skill_text','')
        with (directory/'request.json').open('x') as f:os.chmod(f.name,0o600);json.dump(b,f);f.flush();os.fsync(f.fileno())
        project(find(data,tid))
    publish(w)
    helper=subprocess.Popen([sys.executable,str(Path(__file__).resolve()),'_run',str(directory/'request.json')],stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,start_new_session=True,close_fds=True)
    threading.Thread(target=helper.wait,daemon=True).start()
    return {'result':'reserved','task_id':tid,'started_confirmed':False,'interactive':True}

def collect(workspace,tid):
    w=Path(workspace);data=json.loads((w/'tasks.json').read_text());a=active(find(data,tid));b=a['codex'];s=load(confined(w,b['live']).parent)
    if s['task_id']!=tid or s['attempt_id']!=a['id']:raise ValueError('Transport identity mismatch')
    view=public(s);status=view['status']
    with records(w/'tasks.json') as data:
        t=find(data,tid);current=active(t)
        if current['dispatch_id']!=a['dispatch_id']:return {'result':'superseded'}
        if current['phase'] in {'reported_complete','review','accepted'}:return {'result':'observed','phase':current['phase']}
        if s['thread_id']:
            for other in data['tasks']:
                if other['id']!=tid and any(x['remote_session']['id']==s['thread_id'] for x in other.get('execution',{}).get('attempts',[])):raise ValueError('Native session belongs to another task')
            current['remote_session']['id']=s['thread_id']
            # Mock IDs never become links into real Desktop chats.
            current['remote_session']['url']=None if s['mock'] else 'codex://threads/'+s['thread_id']
        c=current['codex'];c.update(observed_at=now(),outcome=status,waiting_reason='permission' if status=='approval' else None)
        c['error']=view['detail'] if status in {'unknown','disconnected','failed','cancelled','approval','cancelling'} else None
        current['phase']='unknown' if status in {'unknown','disconnected'} else 'blocked' if status in {'failed','cancelled'} else 'started' if s['turn_id'] else 'sending'
        if status in {'completed','cancelled'} and s.get('stamp'):c['rollout_stamp']=s['stamp']
        if status=='completed':
            answers=[m['text'] for m in s['messages'] if m['role']=='assistant' and m.get('complete') and m['text'].strip()]
            if not answers or len(answers[-1].encode())>LIMIT:current['phase']='blocked';c['error']='Completed turn has no valid text result'
            else:
                try:
                    from workflow_scope import verify as verify_scope
                    scope=b.get('file_scope',{'context':[],'output_files':[]});verify_scope(scope)
                    payloads={'result.txt':answers[-1].encode()}
                    for name in scope['output_files']:
                        payload=file_bytes(b['cwd'],name)
                        if not payload:raise ValueError('Empty declared output: '+name)
                        if digest(payload)==b.get('output_baseline',{}).get(name):raise ValueError('Declared output was not updated: '+name)
                        payloads[name]=payload
                    manifests=[]
                    for name,payload in payloads.items():
                        dest=confined(w,f'inbox/{tid}/{a["id"]}/{name}');dest.parent.mkdir(parents=True,exist_ok=True);dest.write_bytes(payload)
                        manifests.append(dict(name=name,sha256=digest(payload),size=len(payload),version=a['id']))
                    receipt=dict(task_id=tid,attempt_id=a['id'],dispatch_id=a['dispatch_id'],provider='codex',agent_id=a['agent_id'],event_id='codex-'+a['dispatch_id'],phase='reported_complete',source='executor_report',observed_at=now(),artifacts=manifests)
                    if import_receipt(data,t,receipt,w)['result']!='recorded':raise ValueError('Result verification failed')
                except (OSError,ValueError) as error:
                    current['phase']='blocked';c['error']='File delivery not verified: '+str(error)
        current['observation']={'source':'executor_report','observed_at':now()};project(t)
    return {'result':'observed','phase':current['phase']}

if __name__=='__main__':
    if len(sys.argv)!=3 or sys.argv[1]!='_run':raise SystemExit('Private runner only')
    request=Path(sys.argv[2]);fd=os.open(request.parent/'invoked',os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600);os.close(fd)
    from app_server_session import Session
    Session(json.loads(request.read_text()),request.parent).run()
