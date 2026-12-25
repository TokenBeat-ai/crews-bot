"""Apply a confirmed selection under the existing task writer and backup lock."""
from copy import deepcopy
from execution_records import canonical, digest
from grok_dispatch import records, find
from task_review import accept, basis


def removal_revision(task):
    # Hash the stored record, never the decorated display copy.
    return digest(canonical(task))


def apply_selection(path, body):
    op = body.get('action')
    items = body.get('items')
    if op not in ('remove', 'complete') or not isinstance(items, list) or not items:
        raise ValueError('Select tasks and an action.')
    ids = [item.get('id') if isinstance(item, dict) else None for item in items]
    if not all(isinstance(i, str) and i for i in ids) or len(ids) != len(set(ids)):
        raise ValueError('Invalid or duplicate selection.')
    revision = body.get('revision') if op == 'remove' else None
    scoped = op == 'remove' and any('remove_revision' in item for item in items)
    if scoped:
        if not all(isinstance(i.get('remove_revision'), str) and i['remove_revision'] for i in items):
            raise ValueError('Incomplete selection. Refresh and select again.')
        revision = None
    elif op == 'remove' and not revision:
        raise ValueError('Refresh before removing tasks.')
    result = {'applied': [], 'skipped': {}, 'failed': {}}
    with records(path, revision) as data:
        if scoped:
            # Validate the complete selection under lock before archiving any item.
            for item in items:
                task = find(data, item['id'])
                if removal_revision(task) != item['remove_revision']:
                    raise ValueError('Selected task changed: ' + item['id'])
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
