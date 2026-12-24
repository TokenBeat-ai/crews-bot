"""Version-bound human/coordinator review. No inference in observation or HTTP actions."""
import copy
import json
import base64
from pathlib import Path
from execution_records import active, canonical, digest, now, file_bytes, verify_files, manifest_version, confined, LIMIT, project, identity
from grok_dispatch import records, find


def delivery(t):
    if t.get('review_delivery'):return t['review_delivery']
    if t.get('execution'):
        a=active(t)
        return {'attempt':a['id'],'artifacts':a['artifacts'],'phase':a['phase']}
    return t.get('review_delivery',{'attempt':'unregistered','artifacts':[],'phase':'missing'})


def version(t):
    d=delivery(t)
    value={'attempt':d['attempt'],'artifacts':d['artifacts']}
    if 'submission_revision' in d:value['submission_revision']=d['submission_revision']
    return digest(canonical(value))


def criteria(t):
    return t.get('review_policy',{}).get('criteria') or (active(t)['handoff']['acceptance'] if t.get('execution') else '')


def basis(t):
    return digest(canonical({'version':version(t),'policy':t.get('review_policy',{}),'criteria':criteria(t),
        'task_revision':t.get('task_revision',0),'status':t['status'],
        'execution_phase':delivery(t)['phase'],
        'decision':active(t).get('decision') if t.get('execution') else None,
        'requests':t.get('review_requests',[]),'approval':t.get('acceptance')}))


def ready(w,t):
    from chat_activity import running_links,load
    if running_links(t,w):raise ValueError('A linked Chat is Running. Wait for it to stop before accepting this delivery.')
    d=delivery(t)
    from task_resumption import state
    if state(t,load(w)) not in {'review','done'}:raise ValueError('Wait for linked Chats to become Idle before review')
    if d['phase'] not in {'reported_complete','review','accepted'}:raise ValueError('Current delivery is not ready for review')
    verify_files(w,d)
    if t.get('execution') and d['attempt']==active(t)['id']:
        a=active(t)
        if a.get('decision') and not a['decision'].get('resolved'):raise ValueError('Resolve the pending native decision first')

    return d


def human_ready(w,t):
    from chat_activity import running_links,load
    from task_resumption import state
    if running_links(t,w):raise ValueError('A linked Chat is Running. Wait for it to stop before marking complete.')
    if state(t,load(w)) not in {'review','done'}:raise ValueError('The Task must be In Review before marking complete.')


def save_artifact(w,tid,attempt,name,payload):
    identity(tid);identity(attempt)
    if Path(name).name!=name or Path(name).suffix.lower() not in {'.txt','.md','.csv','.json','.pdf','.png','.jpg'}:raise ValueError('Unsupported artifact name/type')
    if not payload.strip() or len(payload)>LIMIT:raise ValueError('Empty or oversized artifact')
    rel=f'inbox/{tid}/{attempt}/{digest(payload)[:16]}-{name}'
    p=confined(w,rel);p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(payload)
    return {'name':name,'path':rel,'sha256':digest(payload),'size':len(payload),'version':attempt}


def accept(w,t,reviewer,note,kind,review_request=None,*,activity_refreshed=False):
    from chat_activity import running_links
    if running_links(t,w,refresh=not activity_refreshed):raise ValueError('A linked Chat is Running. Acceptance is temporarily unavailable.')
    if kind=='human':human_ready(w,t)
    else:ready(w,t)
    if not note.strip() or not reviewer.strip():raise ValueError('Reviewer and acceptance evidence are required')
    receipt={'version':version(t),'criteria_version':digest((review_request.get('criteria',criteria(t)) if review_request else criteria(t)).encode()),'base_criteria_version':digest(criteria(t).encode()),'review_request_id':review_request.get('id') if review_request else None,'reviewer':reviewer,'note':note,'kind':kind,'at':now()}
    from chat_activity import load
    if kind=='human':receipt.update(scope='task_confirmation',task_revision=t.get('task_revision',0))
    receipt['activity_baseline']={k:v.get('turn_id') for k,v in load(w).items() if v.get('turn_id')}
    t.setdefault('acceptance_history',[]).append(receipt);t['acceptance']=receipt
    if t.get('execution') and delivery(t)['attempt']==active(t)['id'] and delivery(t)['artifacts']==active(t)['artifacts']:
        a=active(t);a['review']={**receipt,'version':manifest_version(a)};a['phase']='accepted';a['accepted_at']=receipt['at'];project(t)
    if t.get('review_delivery'):t['review_delivery']['phase']='accepted'
    t['status']='done';t['verified_at']=receipt['at']
    task_event(t,'accept',reviewer,note)
    t['next']='Accepted current delivery. '+note;t['evidence']=f'{kind} review by {reviewer}; version {receipt["version"][:12]}'
    return receipt


def queue(t,requested_by,instructions='',complete_on_pass=False):
    base=criteria(t).strip();instructions=instructions.strip()
    effective=base+('\n\nAdditional review instructions:\n' if base and instructions else '')+instructions
    if not effective:raise ValueError('Enter what the Agent should check, or use saved criteria')
    cv=digest(effective.encode());v=version(t)
    previous=next((r for r in t.get('review_requests',[]) if r['version']==v and r['criteria_version']==cv),None)
    if previous:return previous
    if any(r['status'] in {'queued','reserved','running'} for r in t.get('review_requests',[])):
        raise ValueError('An Agent review is already in progress. Wait for its result before requesting another.')
    r={'id':'review-'+digest(canonical([t['id'],v,cv]))[:24],'version':v,'criteria_version':cv,
       'base_criteria_version':digest(criteria(t).encode()),'criteria':effective,'instructions':instructions,
       'human_required':t.get('review_policy',{}).get('human_required',not complete_on_pass),
       'status':'queued','requested_by':requested_by,'at':now()}
    t.setdefault('review_requests',[]).append(r);return r


def task_event(t,action,actor,note):
    if not isinstance(actor,str) or not actor.strip() or len(actor)>200:raise ValueError('Valid actor required')
    t['task_revision']=t.get('task_revision',0)+1
    t.setdefault('task_events',[]).append({'action':action,'actor':actor,'note':note,'at':now(),'revision':t['task_revision']})


def start_work(t,note,actor='Responsible Agent'):
    if not isinstance(note,str) or not note.strip():raise ValueError('Work scope or reason is required')
    if t.get('review_delivery'):t.setdefault('delivery_history',[]).append(copy.deepcopy(t.pop('review_delivery')))
    t.pop('acceptance',None);t['verified_at']='';t['status']='running';t['has_started']=True
    t['next']=note;t['evidence']='Explicit start: '+note;task_event(t,'start',actor,note)
    # A resumed task must not reuse a prior reviewer reservation, even for identical bytes.
    for request in t.get('review_requests',[]):
        if request['status'] in {'queued','reserved','running'}:request.update(status='stale',note='Task work resumed; submit and review the new delivery.')


def submit_delivery(w,t,d,note,actor):
    """Validate a complete manifest before the single locked Task update."""
    if t['status']=='done':raise ValueError('Start revision work before submitting another delivery')
    if not isinstance(note,str) or not note.strip():raise ValueError('Whole-task delivery summary is required')
    verify_files(w,d)
    current=t.get('review_delivery',{})
    from task_resumption import renewed
    from chat_activity import load
    if t['status']=='review' and current.get('artifacts')==d['artifacts'] and current.get('summary')==note and not renewed(t,load(w)):
        return
    if current:t.setdefault('delivery_history',[]).append(copy.deepcopy(current))
    from chat_activity import collect
    observations=collect(w)
    d=copy.deepcopy(d)
    d['activity_baseline']={k:v.get('turn_id') for k,v in observations.items() if v.get('turn_id')}
    d.update(phase='review',source='explicit task submission',summary=note,at=now(),submission_revision=t.get('task_revision',0)+1)
    t['review_delivery']=d;t['status']='review';t.pop('acceptance',None);t['verified_at']=''
    t['next']='Delivery submitted. Awaiting your review. '+note
    t['has_started']=True;t['evidence']='Explicit whole-task submission: '+note
    task_event(t,'submit',actor,note)


def action(w,body):
    w=Path(w)
    with records(w/'tasks.json') as data:
        t=find(data,body['task_id'])
        if body.get('basis')!=basis(t):raise ValueError('Task, delivery or review changed. Review the latest version first.')
        op=body['action'];note=body.get('note','')
        if not isinstance(note,str) or len(note)>6000:raise ValueError('Invalid note')
        if op=='start':start_work(t,note,actor=body.get('actor','Responsible Agent'))
        elif op=='submit':
            if not note.strip():raise ValueError('Explain why the whole Task is ready for review')
            if t['status']=='done':raise ValueError('Start revision work before submitting another delivery')
            if t.get('execution'):
                a=active(t)
                if a['phase'] not in {'reported_complete','review','accepted'}:raise ValueError('Collect the native result first, or register an explicit whole-task delivery')
                d={'attempt':a['id'],'artifacts':copy.deepcopy(a['artifacts']),'phase':'review'}
            else:d=copy.deepcopy(t.get('collected_delivery') or t.get('review_delivery'))
            if not d:raise ValueError('Collect or register a delivery first')
            submit_delivery(w,t,d,note,body.get('actor','Responsible Agent'))
        elif op=='policy':
            mode=body.get('mode')
            if mode not in {'human','coordinator'}:raise ValueError('Unsupported review mode')
            if not note.strip():raise ValueError('Completion criteria are required')
            t['review_policy']={'mode':mode,'criteria':note,'human_required':bool(body.get('human_required',True)),'authorized_at':now()}
            # Changing criteria invalidates a previous acceptance, never approves a new scope.
            if t.get('acceptance') and t['acceptance'].get('base_criteria_version',t['acceptance']['criteria_version'])!=digest(note.encode()):
                t.pop('acceptance',None)
                if t.get('execution') and delivery(t)['attempt']==active(t)['id']:
                    a=active(t);a['phase']='review';a.pop('accepted_at',None);a.pop('review',None);project(t);t['status']='review';t['verified_at']=''
                    if t.get('review_delivery'):t['review_delivery']['phase']='review'
                elif delivery(t)['artifacts']:t['review_delivery']['phase']='review';t['status']='review';t['verified_at']=''
        elif op=='register':
            if 'files' in body:
                files=body['files']
                if not isinstance(files,list) or not 1<=len(files)<=20:raise ValueError('Supply 1–20 delivery files')
                if any(not isinstance(f,dict) or set(f)!={'name','content_base64'} for f in files):raise ValueError('Invalid delivery file')
                if len({f['name'] for f in files})!=len(files):raise ValueError('Delivery file names must be unique')
            else:files=[{'name':body.get('name','result.txt'),'content_base64':body.get('content_base64',base64.b64encode(note.encode()).decode())}]
            decoded=[(f['name'],base64.b64decode(f['content_base64'],validate=True)) for f in files]
            attempt='manual-'+digest(canonical([(n,digest(v)) for n,v in decoded]))[:20]
            manifests=[save_artifact(w,t['id'],attempt,n,v) for n,v in decoded]
            submit_delivery(w,t,{'attempt':attempt,'artifacts':manifests},note or 'Registered whole-task delivery',body.get('actor','Responsible Agent'))
        elif op=='accept':accept(w,t,'Local dashboard user',note.strip() or 'User confirmed that they reviewed this delivery and marked it complete.','human')
        elif op=='request_review':
            ready(w,t)
            if t.get('acceptance'):raise ValueError('This version is already completed')
            queue(t,'Local dashboard user',instructions=note,complete_on_pass=True)
        elif op=='changes':
            ready(w,t)
            if not note.strip():raise ValueError('Describe the required changes')
            t['next']='Changes requested; not dispatched. '+note;t['status']='review';t['verified_at']='';t.pop('acceptance',None)
            if t.get('execution') and delivery(t)['attempt']==active(t)['id']:
                a=active(t);a['phase']='review';a.pop('accepted_at',None);a.pop('review',None)
            else:t['review_delivery']['phase']='review'
            t.setdefault('change_requests',[]).append({'version':version(t),'note':note,'at':now()})
        else:raise ValueError('Unsupported review action')
        return {'ok':True,'action':op}


def decorate(tasks,w):
    raw={t['id']:t for t in json.loads((Path(w)/'tasks.json').read_text())['tasks']}
    for t in tasks:
        original=raw.get(t['id'],t);d=delivery(original)
        error=None
        try:ready(w,original)
        except (ValueError,OSError) as e:error=str(e)
        manual_error=None
        try:human_ready(w,original)
        except (ValueError,OSError) as e:manual_error=str(e)
        t['review_view']={'human_ready':manual_error is None,'human_reason':manual_error,'basis':basis(original),'version':version(original),'ready':error is None,'reason':error,
            'criteria':criteria(original),'policy':original.get('review_policy',{}),'acceptance':original.get('acceptance'),
            'requests':original.get('review_requests',[])[-5:],'artifacts':d['artifacts'],
            'history':original.get('delivery_history',[])[-10:],'desktop':original.get('desktop_observation'),
            'submitted':bool(original.get('review_delivery')),'can_register':True}
        # Chat diagnostics are displayed independently of the Task's next step.
        if error and original['status']=='done' and original.get('acceptance') and original['acceptance'].get('scope')!='task_confirmation':
            t['status']='review';t['next']='Accepted delivery changed or became unavailable. '+error


if __name__=='__main__':
    import argparse,sys
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--workspace',type=Path,required=True);parser.add_argument('command',choices=['inspect','action']);args=parser.parse_args()
    if args.command=='inspect':
        tasks=json.loads((args.workspace/'tasks.json').read_text())['tasks']
        print(json.dumps([{'task_id':t['id'],'basis':basis(t),'version':version(t),'criteria':criteria(t),'policy':t.get('review_policy',{})} for t in tasks],ensure_ascii=False))
    else:print(json.dumps(action(args.workspace,json.load(sys.stdin)),ensure_ascii=False))
