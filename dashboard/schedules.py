"""Local opt-in schedule projection. Never write to the native store or Tasks."""
import json
import sqlite3
import threading
import uuid
from contextlib import closing
from datetime import datetime

from task_chats import links


def thread(value):
    try:
        return str(uuid.UUID(str(value)))
    except ValueError:
        return None


def native(path, tasks):
    by_chat = {}
    for task in tasks:
        for link in links(task):
            if (link['provider'], link['host'], link['kind']) == ('codex', 'local', 'chat'):
                by_chat.setdefault(link['id'], []).append(task['id'])
    with closing(sqlite3.connect(path.resolve().as_uri() + '?mode=ro', uri=True, timeout=1)) as db:
        db.row_factory = sqlite3.Row
        db.execute('BEGIN')
        rows = []
        for row in db.execute('SELECT id,name,kind,status,target_thread_id,rrule,next_run_at,last_run_at FROM automations ORDER BY name'):
            item = dict(row)
            target = thread(item.pop('target_thread_id')) if item['kind'] == 'heartbeat' else None
            item.update(chat=target, via=by_chat.get(target, []), runs=[])
            for run in db.execute('SELECT thread_id,status,created_at FROM automation_runs WHERE automation_id=? ORDER BY created_at DESC LIMIT 20', (item['id'],)):
                item['runs'].append(dict(id=thread(run[0]), status=run[1], at=run[2]))
            rows.append(item)
        return rows


class Scheduler:
    def __init__(self, source, database):
        self.source = source
        self.database = database
        self.path = source.parent / '.schedules.sqlite'
        self.lock = threading.Lock()


def chat_index(tasks, rows, database, selected=None):
    """Expose registered Chats and exact references only, never prompt text."""
    index = {}
    def add(cid):
        if cid:
            return index.setdefault(cid,dict(id=cid,name='',tasks=[]))
    for t in tasks:
        for link in links(t):
            if (link['provider'],link['host'],link['kind']) == ('codex','local','chat'):
                entry=add(link['id'])
                entry['tasks'].append(t['id'])
                entry['name']=entry['name'] or link.get('name','')
    for row in rows:
        add(row['chat'])
        for run in row['runs']:
            add(run['id'])
    try:
        path=database.resolve().parent.parent/'state_5.sqlite'
        if database.name=='codex.db' and path.is_file():
            with closing(sqlite3.connect(path.as_uri()+'?mode=ro',uri=True,timeout=1)) as db:
                for cid in set(index) | ({selected} if selected else set()):
                    record=db.execute('SELECT name FROM threads WHERE id=? AND archived=0',(cid,)).fetchone()
                    if record:
                        entry=add(cid)
                        entry['name']=(record[0] or '').strip()[:180] or entry['name']
    except sqlite3.Error:
        pass
    for entry in index.values():
        entry['name']=entry['name'] or 'Chat '+entry['id'][:8]
    return index


def work_plan(service, body, now=None):
    """One local date, separate checklist state and read-only native schedules."""
    now = now or datetime.now().astimezone()
    day = now.date().isoformat()
    tasks = [t for t in json.loads(service.source.read_text())['tasks'] if t.get('accessible', True)]
    try:
        rows, error = native(service.database, tasks), ''
    except sqlite3.Error:
        rows, error = [], 'Codex schedules are unavailable. Refresh the dashboard to retry.'
    items = {}
    for r in rows:
        if r['status'] != 'ACTIVE':
            continue
        times = {r['last_run_at'], r['next_run_at']}
        if r['kind'] == 'cron':
            times.update(x['at'] for x in r['runs'])
        for stamp in sorted(x for x in times if isinstance(x,(int,float))):
            when = datetime.fromtimestamp(stamp/1000).astimezone()
            if when.date() != now.date():
                continue
            key = f"run:{r['id']}:{stamp}"
            run = next((x for x in r['runs'] if x['at']==stamp),None)
            # A run's creation time can differ from the scheduled trigger time.
            if r['kind']=='cron' and not run and stamp==r['last_run_at'] and any(
                    abs(x['at']-stamp)<60000 for x in r['runs'] if x['at']):
                continue
            items[key] = dict(key=key, title=r['name'], at=stamp, source=r['kind'],
                              chat=run['id'] if run else r['chat'], schedule=r['id'])
    with service.lock, closing(sqlite3.connect(service.path)) as db:
        db.execute('CREATE TABLE IF NOT EXISTS checklist(day TEXT, key TEXT, done INTEGER, PRIMARY KEY(day,key))')
        db.execute('BEGIN IMMEDIATE')
        db.execute('CREATE TABLE IF NOT EXISTS schedule_chats(schedule TEXT PRIMARY KEY, chat TEXT)')
        bindings=dict(db.execute('SELECT schedule,chat FROM schedule_chats'))
        op=body.get('op')
        selected=thread(body.get('chat')) if op=='link_chat' else None
        index=chat_index(tasks,rows,service.database,selected)
        if op=='link_chat':
            key=body['schedule']
            row=next((r for r in rows if r['id']==key),None)
            if not row or row['chat']:
                raise ValueError('Cannot replace a native chat binding')
            if body.get('chat')=='':
                db.execute('DELETE FROM schedule_chats WHERE schedule=?',(key,))
                bindings.pop(key,None)
            elif selected and selected in index:
                db.execute('INSERT OR REPLACE INTO schedule_chats VALUES(?,?)',(key,selected))
                bindings[key]=selected
            else:
                raise ValueError('Choose a known chat or enter a valid local chat ID')
            db.commit()
        elif op != 'view':
            if body.get('day') != day:
                raise ValueError('A new day has started. Refresh Schedule.')
            key = body['key']
            if op != 'check' or key not in items or type(body.get('done')) is not bool:
                raise ValueError('Invalid scheduled occurrence')
            db.execute('INSERT OR REPLACE INTO checklist VALUES(?,?,?)',(day,key,body['done']))
            db.execute("DELETE FROM checklist WHERE day < date(?, '-31 days')",(day,))
            db.commit()
        checks = dict(db.execute('SELECT key,done FROM checklist WHERE day=? ORDER BY rowid',(day,)))
    for r in rows:
        manual=None if r['chat'] else bindings.get(r['id'])
        r['manual']=bool(manual)
        if manual and manual not in index:
            index.update(chat_index([],[],service.database,manual))
        r['chat']=r['chat'] or (manual if manual in index else None)
        r['via']=index.get(r['chat'],{}).get('tasks',[])
    current = now.timestamp()*1000

    def order(stamp, name, key):
        if not isinstance(stamp,(int,float)) or stamp <= 0:
            return (2,0,name.casefold(),key)
        if stamp >= current:
            return (0,stamp,name.casefold(),key)
        return (1,-stamp,name.casefold(),key)

    rows.sort(key=lambda r: order(r['next_run_at'] if r['status']=='ACTIVE' else None,
                                  r['name'],r['id']))
    result = sorted(items.values(),key=lambda x:order(x['at'],x['title'],x['key']))
    by_id = {r['id']:r for r in rows}
    for item in result:
        r = by_id[item['schedule']]
        item['chat']=item['chat'] or r['chat']
        item['tasks']=index.get(item['chat'],{}).get('tasks',[])
        item['done'] = bool(checks.get(item['key']))
    return dict(day=day,items=result,rows=rows,error=error,chats=index)
