"""Apply a confirmed selection under the existing task writer and backup lock."""
from copy import deepcopy
from grok_dispatch import records, find
from task_review import accept, basis


def apply_selection(path, body):
    op = body.get('action')
    items = body.get('items')
    if op not in ('remove', 'complete') or not isinstance(items, list) or not items:
        raise ValueError('Select tasks and an action.')
    ids = [item.get('id') if isinstance(item, dict) else None for item in items]
    if not all(isinstance(i, str) and i for i in ids) or len(ids) != len(set(ids)):
        raise ValueError('Invalid or duplicate selection.')
    revision = body.get('revision') if op == 'remove' else None
    if op == 'remove' and not revision:
        raise ValueError('Refresh before removing tasks.')
    result = {'applied': [], 'skipped': {}, 'failed': {}}
    with records(path, revision) as data:
        if op == 'complete':
            # One fresh observation for the entire locked transaction.
            from chat_activity import collect
            collect(path.parent)
        for item in items:
            tid = item['id']
            try:
                task = find(data, tid)
                if op == 'remove':
                    if task.get('execution'):
                        data.setdefault('archived_tasks', []).append(task)
                    data['tasks'].remove(task)
                else:
                    if task.get('acceptance') or task['status'] == 'done':
                        raise ValueError('Already completed')
                    if item.get('basis') != basis(task):
                        raise ValueError('Task changed. Review the latest result.')
                    candidate = deepcopy(task)
                    accept(path.parent, candidate, 'Local dashboard user',
                           'User confirmed that they reviewed this delivery and marked it complete.', 'human', activity_refreshed=True)
                    task.update(candidate)
                result['applied'].append(tid)
            except ValueError as error:
                result['skipped'][tid] = str(error)
            except OSError:
                result['failed'][tid] = 'Could not verify the result. Try again.'
    return result
