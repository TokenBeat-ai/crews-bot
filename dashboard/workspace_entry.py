"""Explicit new managed task entry; uses the existing task registry and adapter."""
import json
from pathlib import Path
import uuid
import subprocess
import codex_cli
from execution_records import canonical, clean, digest
from workspace_runtime import inspect

AUTHORIZATION='Return text results. Start in a read-only sandbox. Additional actions require explicit approval of the exact native request. No API billing or automatic approval.'

def runtime(workspace,mock=False):
    if mock:
        from interactive_codex import mock_route
        return mock_route()
    return dict(inspect(cwd=workspace),transport="app-server")

def status(workspace,mock=False):
    try:
        route=runtime(workspace,mock)
        verified=False
        path=Path(workspace)/'tasks.json'
        if path.exists():
            for task in json.loads(path.read_text()).get('tasks',[]):
                for attempt in task.get('execution',{}).get('attempts',[]):
                    native=attempt.get('codex',{})
                    if native.get('subscription_route')==route and native.get('outcome')=='completed' and native.get('rollout_stamp'):verified=True
        return {'ready':True,**{k:v for k,v in route.items() if k not in ('executable','account','disabled_mcp')},'inference_verified':verified,'identity':digest(canonical(route)),'detail':'Local protocol mock: no credentials, network or model calls.' if mock else 'Account and model catalog checked. '+('A completed native turn is recorded in this workspace. ' if verified else 'No completed native turn is recorded in this workspace yet. ')+'Sending uses your subscription allowance.'}
    except (ValueError,OSError,TimeoutError,subprocess.TimeoutExpired) as e:return {'ready':False,'detail':str(e)}

def submit(workspace,body,mock=False):
    if set(body)-{'request_id','title','message','acceptance','identity','confirmed'}:raise ValueError('Unsupported request field')
    if body.get('confirmed') is not True:raise ValueError('Confirm subscription usage and read-only scope')
    request_id=str(uuid.UUID(body['request_id']))
    title=clean(body['title']).strip();message=clean(body['message']).strip();acceptance=clean(body['acceptance']).strip()
    if not title or len(title)>160 or not message or not acceptance:raise ValueError('Title, message and completion criteria are required')
    w=Path(workspace).resolve();tid='local-'+request_id;did=tid+'-1'
    raw=(w/'tasks.json').read_bytes();data=json.loads(raw)
    fingerprint=digest(canonical(body))
    for t in data['tasks']+data.get('archived_tasks',[]):
        if t['id']==tid:
            if t['execution']['attempts'][0]['codex'].get('entry_hash')!=fingerprint:raise ValueError('Changed duplicate submission')
            return {'result':'already_reserved_no_resend','task_id':tid}
    route=runtime(w,mock)
    if body.get('identity')!=digest(canonical(route)):raise ValueError('Runtime changed. Check account again before sending')
    cwd=w.parent/(w.name+'-tasks')/tid;cwd.mkdir(parents=True,exist_ok=True,mode=0o700)
    spec=dict(task_id=tid,attempt_id=did,dispatch_id=did,title=title,goal=message,acceptance=acceptance,authorization=AUTHORIZATION,cwd=str(cwd),executable=route['executable'],subscription_route=route,entry_hash=fingerprint)
    return codex_cli.execute(w,spec,digest(raw))
