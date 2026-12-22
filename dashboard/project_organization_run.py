"""Automatic organization proposals through the existing Codex task adapter.

Only transport orchestration lives here. Task identity, native execution, delivery,
permissions and acceptance remain owned by the existing registry and adapter.
"""
import json
from pathlib import Path
import threading
import time
import uuid

import project_materials as pm
import project_organization as org
from execution_records import canonical, digest, file_bytes, active

LOCK = threading.RLock()


def start(workspace, body, background=True):
    if body.get('confirmed') is not True: raise ValueError('Confirm the folder scope by choosing Organize for me')
    rid = str(uuid.UUID(body['request_id']))
    request = {k:body.get(k) for k in ('path','recursive','workflow_id','read_text')}
    stamp = digest(canonical(request))
    with LOCK:
        with pm.records(workspace) as data:
            existing = next((t for t in data['tickets'].values() if t.get('automatic',{}).get('request_id') == rid), None)
            if existing:
                if existing['automatic']['request_hash'] != stamp: raise ValueError('This request changed; start a new request')
                return public(existing)
            if any(t.get('automatic',{}).get('state') in {'preparing','dispatching','running','unknown'} and t['root']==str(Path(body['path']).expanduser().resolve()) for t in data['tickets'].values()):
                raise ValueError('A plan for this folder is still running or needs checking. Wait for its result; it will not be sent twice.')
        project=pm.select(workspace,{'path':body['path'],'recursive':body.get('recursive',True),'confirmed':True})
        names=[r['relative_path'] for r in project['files'] if r.get('organizable')]
        if project.get('truncated'):raise ValueError('Folder has more than 500 entries. Choose a smaller folder.')
        if not names:raise ValueError('No files available to organize in this folder.')
        from workflow_scope import catalog
        workflows=catalog(workspace)
        method=body.get('workflow_id') or next((w['id'] for w in workflows if w['id']=='WF-PROJECT-FILES-001'),None)
        if not method:raise ValueError('The file organization workflow is not configured in this test workspace.')
        context=[];size=0
        if body.get('read_text',True):
            for row in project['files']:
                if row.get('selectable') and row['relative_path'] in names and len(context)<8 and size+row.get('size',0)<=90000:
                    context.append(row['relative_path']);size+=row.get('size',0)
        ticket=org.prepare(workspace,{'project_id':project['id'],'materials':names,'context_materials':context,'workflow_id':method})['ticket']
        with pm.records(workspace) as data:
            t=data['tickets'][ticket['id']]
            # Native model returns text only; host registers its verified JSON as a delivery.
            t['file_scope']['output_files']=[]
            t['automatic']={'request_id':rid,'request_hash':stamp,'started_at':time.time(),'state':'preparing','task_id':'files-'+rid,'context_count':len(context),'message':'Preparing an organization plan…'}
            result=public(t)
        if background:threading.Thread(target=dispatch,args=(workspace,ticket['id']),daemon=True).start()
        else:dispatch(workspace,ticket['id'])
        return result


def public(ticket):
    auto=ticket['automatic']
    return {'ticket_id':ticket['id'],'project_id':ticket['project_id'],**{k:auto.get(k) for k in ('state','message','preview_id','task_id','context_count')}}


def update(workspace,ticket_id,**fields):
    with pm.records(workspace) as data:data['tickets'][ticket_id]['automatic'].update(fields)


def dispatch(workspace,ticket_id):
    dispatched=False
    try:
        from workspace_entry import runtime
        import codex_cli
        with pm.records(workspace) as data:ticket=json.loads(json.dumps(data['tickets'][ticket_id]))
        route=runtime(workspace)
        # No custom/API fallback, no mock route in this product endpoint.
        if route.get('billing')!='ChatGPT subscription' or route.get('mode')=='mock':raise ValueError('Verified local Codex subscription is unavailable')
        pm.verify_ticket(ticket)
        task_id=ticket['automatic']['task_id'];did='organization-'+ticket_id
        w=Path(workspace).resolve();cwd=w.parent/'workspace-tasks'/task_id;cwd.mkdir(parents=True,exist_ok=True,mode=0o700)
        goal=('Create an organization proposal for the supplied project inventory using the selected workflow. '
              'This execution uses a read-only text delivery: do not run commands, edit files, create chats, register tasks, move files, or request write permission. '
              'The host already handles registration and will save your JSON as the Task delivery. '
              'Use the workflow classification rules but replace its save/deliver step with returning ONLY a JSON object in your final answer, no Markdown fences. '
              'Include each inventory source once. Preserve file names unless a collision requires a clearly explained rename. '
              'Do not claim unprovided binary contents were read. Return '+json.dumps({'ticket_id':ticket_id,'kind':'file-organization','operations':[{'source':'exact selected relative path','destination':'relative folder/file','reason':'short reason'}]})+'.')
        spec={'task_id':task_id,'attempt_id':did,'dispatch_id':did,'title':'Organize files · '+ticket['project_name'],
              'goal':goal,'acceptance':'A valid per-file organization JSON proposal; no project files changed; awaits user confirmation.',
              'authorization':'User requested organization proposal for the selected local folder. Read supplied context only, return JSON text. No tools, writes, external actions or API billing. File moves require separate confirmation in Project Files.',
              'cwd':str(cwd),'executable':route['executable'],'subscription_route':route,'file_scope':ticket['file_scope']}
        update(workspace,ticket_id,state='dispatching',message='Starting your organization workflow…')
        dispatched=True
        receipt=codex_cli.execute(w,spec,digest((w/'tasks.json').read_bytes()))
        pm.link(w,ticket_id,task_id,digest((w/'tasks.json').read_bytes()))
        update(workspace,ticket_id,state='running',message='Your workflow is preparing the plan. No files have moved.',receipt=receipt)
    except Exception as error:
        update(workspace,ticket_id,state='unknown' if dispatched else 'failed',message='Could not complete the plan: '+str(error)+'. No automatic resend.')


def status(workspace, body):
    with LOCK:
        with pm.records(workspace) as data:
            ticket=json.loads(json.dumps(data['tickets'][body['ticket_id']]))
        auto=ticket['automatic'];tid=auto['task_id']
        if auto['state'] in {'ready','failed'}:return public(ticket)
        task=next((t for t in json.loads((Path(workspace)/'tasks.json').read_text())['tasks'] if t['id']==tid),None)
        if task is None:
            if time.time()-auto.get('started_at',time.time())>90:
                update(workspace,ticket['id'],state='unknown',message='The workflow start was interrupted. No files have moved, and it will not be sent again automatically.')
                with pm.records(workspace) as data:return public(data['tickets'][ticket['id']])
            return public(ticket)
        try:
            import codex_cli
            codex_cli.collect(workspace,tid)
            task=next(t for t in json.loads((Path(workspace)/'tasks.json').read_text())['tasks'] if t['id']==tid)
            attempt=active(task)
            if ticket.get('task_id') != tid:
                pm.link(workspace,ticket['id'],tid,digest((Path(workspace)/'tasks.json').read_bytes()))
            phase=attempt['phase'];native=attempt.get('codex',{})
            if phase in {'reported_complete','review','accepted'}:
                # Existing import_receipt stores immutable artifacts under hash filenames.
                # This read-only run declares no output files, so its sole text artifact is the final answer.
                artifacts=attempt['artifacts']
                artifact=artifacts[0] if len(artifacts)==1 and Path(artifacts[0]['path']).suffix=='.txt' else None
                if not artifact:raise ValueError('Workflow returned no verified result')
                raw=file_bytes(workspace,artifact['path'])
                if digest(raw)!=artifact['sha256']:raise ValueError('Workflow result changed')
                text=raw.decode().strip()
                if text.startswith('```json\n') and text.endswith('```'):text=text[8:-3].strip()
                proposal=json.loads(text)
                if proposal.get('ticket_id')!=ticket['id'] or proposal.get('kind')!='file-organization':raise ValueError('Workflow returned an invalid organization result')
                with pm.records(workspace) as data:project=data['projects'][ticket['project_id']]
                org.validate(project,ticket,proposal.get('operations'))
                # Preserve original native result and register the structured delivery through
                # the same existing Task review mechanism, never a shadow result store.
                directory=pm.location(workspace)/('result-'+ticket['id']);directory.mkdir(exist_ok=True,mode=0o700)
                output=directory/'materials-proposal.json';pm.atomic(output,canonical(proposal))
                from deliver_task import deliver
                existing=task.get('review_delivery',{}).get('artifacts',[])
                if not any(a.get('name')=='materials-proposal.json' and a.get('sha256')==digest(canonical(proposal)) for a in existing):
                    deliver(workspace,tid,[output],'Organization proposal produced by the native Codex workflow. Files have not moved; awaiting user review.')
                with pm.records(workspace) as data:
                    draft=next((d for d in data['previews'].values() if d.get('ticket_id')==ticket['id'] and d.get('kind')=='file-organization'),None)
                if draft is None:draft=org.preview(workspace,{'ticket_id':ticket['id'],'task_id':tid})
                update(workspace,ticket['id'],state='ready',preview_id=draft['id'],message='Plan ready. Review the proposed locations, then confirm.')
            elif phase in {'blocked','unknown'} or native.get('outcome')=='approval':
                update(workspace,ticket['id'],state='unknown',message='The workflow needs attention. No files have moved. '+str(native.get('error') or native.get('outcome') or phase))
            else:update(workspace,ticket['id'],state='running',message='Your workflow is preparing the plan. No files have moved.')
        except (OSError,ValueError,KeyError,StopIteration) as error:
            update(workspace,ticket['id'],state='failed',message='Plan could not be verified: '+str(error)+'. No files have moved.')
        with pm.records(workspace) as data:return public(data['tickets'][ticket['id']])
