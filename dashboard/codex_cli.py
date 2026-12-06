#!/usr/bin/env python3
"""Managed Codex CLI tasks. Observation reads saved events only; never resumes."""
import argparse
import copy
import json
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys
import uuid
from execution_records import active, canonical, clean, confined, digest, identity, import_receipt, now, project, register, verify_files, manifest_version, LIMIT
from grok_dispatch import records, find
from grok_cli import publish

VERSION='codex-cli 0.171.0-alpha.13.2'

def rollout_stamp(sid):
    """Read only the exact native session index, never search other chats."""
    home=Path(os.environ.get('CODEX_HOME',str(Path.home()/'.codex')))
    dbpath=home/'state_5.sqlite'
    if not dbpath.exists():raise ValueError('native_session_index_unavailable')
    db=sqlite3.connect(dbpath.as_uri()+'?mode=ro',uri=True)
    try:row=db.execute('select rollout_path from threads where id=?',(str(uuid.UUID(sid)),)).fetchone()
    finally:db.close()
    if not row:raise ValueError('native_session_missing')
    p=Path(row[0]); resolved=p.resolve()
    if p.is_symlink() or not any(resolved.is_relative_to(home/x) for x in ('sessions','archived_sessions')):raise ValueError('native_session_path_unavailable')
    if p.stat().st_size>16*1024*1024:raise ValueError('native_session_too_large')
    raw=p.read_bytes()
    if len(raw)>16*1024*1024:raise ValueError('native_session_too_large')
    lines=[json.loads(x) for x in raw.splitlines() if x.strip()]
    meta=next((x['payload'] for x in lines if x.get('type')=='session_meta'),{})
    if meta.get('id')!=sid:raise ValueError('native_identity_mismatch')
    return digest(raw)

class Native:
    def __init__(self,executable=None):
        bundled=Path('/Applications/ChatGPT.app/Contents/Resources/codex-cli/bin/codex')
        self.executable=str(Path(executable or (str(bundled) if bundled.exists() else shutil.which('codex') or 'missing')).resolve())
    def version(self,cwd):
        result=subprocess.run([self.executable,'--version'],cwd=cwd,capture_output=True,text=True,timeout=10)
        if result.returncode or result.stdout.strip() not in {VERSION, 'codex-cli 0.174.0'}:raise ValueError('unsupported_codex_cli_version')
        return result.stdout.strip()
    def launch(self,b,prompt):
        # A detached helper owns the process and writes its exit receipt even if HTTP restarts.
        subprocess.Popen([sys.executable,str(Path(__file__).resolve()),'_run',b['request']],
                         stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,
                         start_new_session=True,close_fds=True)
    def stamp(self,sid):return rollout_stamp(sid)

def run_reserved(path):
    request=Path(path); b=json.loads(request.read_text()); directory=request.parent
    # O_EXCL prevents even a repeated helper invocation from dispatching twice.
    fd=os.open(directory/'invoked',os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600);os.close(fd)
    try:
        route=b.get('subscription_route')
        env=None; overrides=[]
        if route:
            from workspace_runtime import inspect, same_identity, flags, environment
            same_identity(route,inspect(b['executable'],b['cwd']))
            overrides=flags(route);env=environment()
        args=[b['executable'],*overrides,'-a','never','exec','--sandbox','read-only','--json','--skip-git-repo-check']
        if b.get('predecessor'):args+=['resume',b['predecessor']]
        args+=['-']
        with (directory/'events.jsonl').open('xb') as out,(directory/'stderr.log').open('xb') as err:
            process=subprocess.Popen(args,cwd=b['cwd'],stdin=subprocess.PIPE,stdout=out,stderr=err,env=env)
            process.communicate(b['prompt'].encode())
            code=process.returncode
    except Exception:
        code=-1
        # Fixed error only: native responses can contain private configuration.
        with (directory/'events.jsonl').open('ab') as out:
            out.write(b'{"type":"error","message":"Runtime preflight or execution failed; no automatic retry"}\n')
    tmp=directory/'exit.tmp';tmp.write_text(json.dumps({'exit_code':code,'at':now()}));os.replace(tmp,directory/'exit.json')

from coordinator_entry import guarded

@guarded()
def execute(workspace,spec,revision,native=None):
    if spec.get('subscription_route',{}).get('transport')=='app-server':
        from interactive_codex import execute as interactive_execute
        return interactive_execute(workspace,spec,revision)
    w=Path(workspace).resolve();native=native or Native(spec.get('executable'))
    tid,aid,did=(identity(spec[k]) for k in ('task_id','attempt_id','dispatch_id'))
    data=json.loads((w/'tasks.json').read_text());fingerprint=digest(canonical(spec))
    for t in data['tasks']+data.get('archived_tasks',[]):
        for a in t.get('execution',{}).get('attempts',[]):
            if a['dispatch_id']==did:
                if a.get('codex',{}).get('request_hash')!=fingerprint:raise ValueError('changed_duplicate')
                return {'result':'already_reserved_no_resend'}
    cwd=Path(spec['cwd']).resolve(strict=True)
    if cwd==w or cwd.is_relative_to(w) or w.is_relative_to(cwd):raise ValueError('dedicated_execution_directory_required')
    version=native.version(str(cwd))
    route=spec.get('subscription_route')
    if route:
        from workspace_runtime import inspect, same_identity
        same_identity(route,inspect(native.executable,str(cwd)))
    with records(w/'tasks.json',revision) as data:
        prior=next((t for t in data['tasks'] if t['id']==tid),None); predecessor=None
        if prior:
            old=active(prior);b=old.get('codex',{})
            if b.get('subscription_route')!=route:raise ValueError('subscription_identity_changed')
            if not b or old['phase'] not in {'accepted','reported_complete','review'}:raise ValueError('native_target_unresolved')
            verify_files(w,old)
            if spec.get('basis_artifact_version')!=manifest_version(old):raise ValueError('stale_artifact_basis')
            if old['handoff']['authorization']!=spec['authorization'] or b['cwd']!=str(cwd):raise ValueError('scope_changed')
            predecessor=old['remote_session']['id']
            if not predecessor or not b.get('rollout_stamp') or native.stamp(predecessor)!=b['rollout_stamp']:raise ValueError('native_session_changed_reconcile_before_reply')
        for t in data['tasks']+data.get('archived_tasks',[]):
            if t['id']!=tid and any(a.get('codex',{}).get('cwd')==str(cwd) for a in t.get('execution',{}).get('attempts',[])):raise ValueError('directory_owned_by_another_task')
        p=dict(task_id=tid,attempt_id=aid,dispatch_id=did,provider='codex',agent_id='codex-cli',display_name='Codex',
            **{k:clean(spec[k]) for k in ('title','goal','authorization','acceptance')},input_version=aid,
            output_instructions='Return the complete text result',method='Follow the authorized scope',
            acknowledge_prior_may_continue=bool(prior),checkpoint='Explicit version revision; prior review preserved',external_actions='No new authorization')
        register(data,p);a=active(find(data,tid));a['phase']='sending'
        rel=f'.codex-runs/{did}'; directory=confined(w,rel);directory.mkdir(parents=True,mode=0o700)
        a['codex']={'cwd':str(cwd),'executable':native.executable,'version':version,'events':rel+'/events.jsonl',
            'exit':rel+'/exit.json','request':str(directory/'request.json'),'request_hash':fingerprint,'predecessor':predecessor}
        if route:a['codex'].update(subscription_route=route,entry_hash=spec.get('entry_hash'))
        binding=copy.deepcopy(a['codex']); project(find(data,tid))
        from task_review import start_work
        start_work(find(data,tid),'Authorized Codex dispatch',actor='Codex adapter')
        request=dict(binding,prompt=spec['goal']+'\nAuthorization: '+spec['authorization']+'\nAcceptance: '+spec['acceptance'])
        fd=os.open(directory/'request.json',os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600)
        with os.fdopen(fd,'w') as f:json.dump(request,f);f.flush();os.fsync(f.fileno())
    publish(w)
    # Failure after reservation is unknown; there is deliberately no retry.
    native.launch(binding,request['prompt'])
    return {'result':'reserved','task_id':tid,'started_confirmed':False}

def collect(workspace,tid,native=None):
    w=Path(workspace); a=active(find(json.loads((w/'tasks.json').read_text()),tid));b=a['codex']
    if b.get('transport')=='app-server':
        from interactive_codex import collect as interactive_collect
        return interactive_collect(workspace,tid)
    native=native or Native(b['executable'])
    try:
        path=confined(w,b['events'])
        if path.exists() and path.stat().st_size>8*1024*1024:raise ValueError('event_log_too_large')
        raw=path.read_bytes() if path.exists() else b''
        if len(raw)>8*1024*1024:raise ValueError('event_log_too_large')
        # An incomplete trailing line belongs to the still-writing executor.
        events=[json.loads(line) for line in raw.split(b'\n')[:-1] if line.strip()]
        sessions={e.get('thread_id') for e in events if e.get('type')=='thread.started'}
        if len(sessions)!=1:raise ValueError('native_session_not_observed')
        sid=str(uuid.UUID(sessions.pop()))
        if b.get('predecessor') and b['predecessor']!=sid:raise ValueError('unexpected_session_replacement')
        if a['remote_session']['id'] not in (None,sid):raise ValueError('session_changed')
        completed=any(e.get('type')=='turn.completed' for e in events)
        failed=any(e.get('type') in {'turn.failed','error'} for e in events)
        answers=[e['item']['text'] for e in events if e.get('type')=='item.completed' and e.get('item',{}).get('type')=='agent_message' and e['item'].get('text')]
        executing=any(e.get('type') in {'turn.started','item.started','item.completed'} for e in events)
        exitpath=confined(w,b['exit']);exited=exitpath.exists()
        phase='blocked' if failed else 'started' if executing else 'sent'
        stamp=None
        if completed and exited and json.loads(exitpath.read_text())['exit_code']==0 and answers:
            stamp=native.stamp(sid);phase='reported_complete'
        elif exited:phase='blocked'
        with records(w/'tasks.json') as data:
            task=find(data,tid);current=active(task)
            if current['dispatch_id']!=a['dispatch_id']:return {'result':'superseded'}
            if any(t['id']!=tid and any(x['remote_session']['id']==sid for x in t.get('execution',{}).get('attempts',[])) for t in data['tasks']):raise ValueError('session_owned_by_another_task')
            current['remote_session']['id']=sid;current['remote_session']['url']='codex://threads/'+sid
            current['locator']='Managed Codex CLI session '+sid
            current['codex']['observed_at']=now();current['codex'].pop('error',None)
            if current['phase'] not in {'reported_complete','review','accepted'}:
                if phase=='reported_complete':
                    payload=answers[-1].encode()
                    if not payload.strip() or len(payload)>LIMIT:raise ValueError('invalid_result')
                    dest=confined(w,f'inbox/{tid}/{a["id"]}/result.txt');dest.parent.mkdir(parents=True,exist_ok=True);dest.write_bytes(payload)
                    receipt=dict(task_id=tid,attempt_id=a['id'],dispatch_id=a['dispatch_id'],provider='codex',agent_id=a['agent_id'],event_id='codex-'+a['dispatch_id'],phase=phase,source='executor_report',observed_at=now(),artifacts=[dict(name='result.txt',sha256=digest(payload),size=len(payload),version=a['id'])])
                    if import_receipt(data,task,receipt,w)['result']!='recorded':raise ValueError('result_verification_failed')
                    current['codex']['rollout_stamp']=stamp
                else:current['phase']=phase
            current['observation']={'source':'executor_report','observed_at':now()};project(task)
        return {'result':'observed','phase':phase}
    except (OSError,ValueError,KeyError,TypeError,sqlite3.Error):
        with records(w/'tasks.json') as data:
            task=find(data,tid);current=active(task)
            if current['dispatch_id']!=a['dispatch_id']:return {'result':'superseded'}
            current['codex']['error']='Native evidence unavailable. Reconcile this session; do not resend.'
            if current['phase'] not in {'reported_complete','review','accepted'}:current['phase']='unknown'
            project(task)
        return {'result':'unavailable_no_resend'}

if __name__=='__main__':
    if len(sys.argv)==3 and sys.argv[1]=='_run':run_reserved(sys.argv[2])
    else:
        parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('command',choices=['run','result']);parser.add_argument('--workspace',type=Path,required=True);parser.add_argument('--request',type=Path);parser.add_argument('--task');parser.add_argument('--revision');args=parser.parse_args()
        print(json.dumps(execute(args.workspace,json.loads(args.request.read_text()),args.revision) if args.command=='run' else collect(args.workspace,args.task)))
