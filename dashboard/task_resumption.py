"""One activity-driven Task state rule; delivery registration stays separate."""
from datetime import datetime
from task_chats import links,key

def later(value,reference):
    try:return datetime.fromisoformat(value.replace('Z','+00:00'))>datetime.fromisoformat(reference.replace('Z','+00:00'))
    except (ValueError,TypeError,AttributeError):return False

def state(task,observations):
    rows=[observations.get(key(link),{}) for link in links(task)]
    current=task['status']
    if any(row.get('activity')=='running' for row in rows):return 'running'
    if not rows or any(row.get('activity')!='idle' for row in rows):return current
    if current=='done':
        accepted=task.get('acceptance') or {}
        baseline=accepted.get('activity_baseline',{})
        reference=accepted.get('at') or task.get('verified_at')
        changed=any(row.get('turn_id') and row['turn_id']!=baseline.get(key(link)) and later(row.get('event_at'),reference) for link,row in zip(links(task),rows))
        return 'review' if changed else 'done'
    started=task.get('has_started') or task.get('started_at') or current in {'running','review','blocked'} or task.get('execution',{}).get('attempts') or any(row.get('turn_id') or row.get('event_at') for row in rows)
    return 'review' if started else current

def activity_note(task, observations):
    rows=[observations.get(key(link),{}) for link in links(task)]
    if any(row.get('activity')=='running' for row in rows):return 'A linked Chat is Running.'
    if not rows or any(row.get('activity')!='idle' for row in rows):
        return 'Current Chat activity cannot be confirmed. The saved Task state is retained; inspect unavailable Chat evidence.'
    return 'All linked Chats are Idle. Review the available results.'

def renewed(task,observations):
    # Compatibility for delivery receipts: a live turn pauses readiness only.
    return []

def reconcile(workspace,observations):
    from grok_dispatch import records
    from task_review import task_event
    from workspace_snapshot import imported_ids
    excluded=imported_ids(workspace)
    with records(workspace/'tasks.json') as data:
        for task in data['tasks']:
            if task['id'] in excluded:continue
            target=state(task,observations)
            if target==task['status']:
                if target=='running' or task.get('next','').startswith(('A linked Chat', 'Current Chat activity cannot be confirmed.')):
                    task['next']=activity_note(task,observations)
                continue
            if task['status']=='done':
                task.pop('acceptance',None);task['verified_at']=''
                if task.get('review_delivery'):task['review_delivery']['phase']='review'
            for request in task.get('review_requests',[]):
                if request['status'] in {'queued','reserved','running'}:request.update(status='stale',note='Task activity changed; review the current result.')
            task['status']=target;task['has_started']=True
            task['next']=activity_note(task,observations)
            task_event(task,'activity_running' if target=='running' else 'activity_idle','Native Chat activity',task['next'])
