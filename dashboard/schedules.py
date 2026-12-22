"""Local opt-in schedule projection. Never write to the native store or Tasks."""
import json
import logging
import shutil
import sqlite3
import subprocess
import sys
import threading
import uuid
from contextlib import closing
from datetime import datetime, timedelta, time, timezone
from zoneinfo import ZoneInfo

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


def occurrence(day, cfg):
    # UTC round-trip rolls a nonexistent wall time forward across the DST gap.
    wall = datetime.combine(day, time.fromisoformat(cfg['time']), ZoneInfo(cfg['zone']))
    return datetime.fromtimestamp(wall.timestamp(), wall.tzinfo)


def upcoming(now, cfg, used):
    for offset in range(8):
        day = now.date() + timedelta(days=offset)
        when = occurrence(day, cfg)
        if day.weekday() in cfg['days'] and when.timestamp() > now.timestamp() and str(day) not in used:
            return when.isoformat()


def reason(t, now):
    if t.get('user_priority') is True:
        return 0, 'Marked as a priority'
    try:
        due = datetime.fromisoformat(t['due_at'].replace('Z', '+00:00'))
        due = due.replace(tzinfo=due.tzinfo or now.tzinfo).astimezone(now.tzinfo)
        if due <= now + timedelta(days=1):
            return 1, 'Due ' + due.strftime('%b %d, %H:%M')
    except (KeyError, ValueError, AttributeError):
        pass
    if isinstance(t.get('blocks_count'), int) and t['blocks_count'] > 0:
        return 2, f"Blocking {t['blocks_count']} task(s)"
    if t['status'] == 'review':
        return 3, 'Waiting for your review'
    return 4, 'Selected by you'


def recommend(tasks, cfg, now):
    pool = {t['id']: t for t in tasks if t['status'] not in ('done', 'cancelled', 'unknown')
            and t.get('accessible', True) and (not cfg['scope'] or t['id'] in cfg['scope'])}
    ranked = sorted(pool, key=lambda k: (reason(pool[k], now)[0], str(pool[k].get('due_at') or '')))
    picks = [k for k in ranked if reason(pool[k], now)[0] < 4 and pool[k].get('next','').strip()][:3]
    return pool, picks


class Scheduler:
    def __init__(self, source, database, port, notify=None):
        self.source = source
        self.database = database
        self.path = source.parent / '.schedules.sqlite'
        self.url = f'http://127.0.0.1:{port}/dashboard.html#schedules'
        self.notify = notify or self.desktop
        self.lock = threading.Lock()
        self.stop = threading.Event()

    def desktop(self):
        tool = shutil.which('terminal-notifier')
        if not tool and sys.platform == 'darwin':
            subprocess.run(['/usr/bin/osascript', '-e',
                            'display notification "Open Schedules to view your daily brief." with title "Crews.Bot"'],
                           timeout=8, check=True)
            return 'macOS alert requested. Open Schedules manually. Check notification permissions if missing.'
        if not tool:
            return 'Desktop alerts unavailable. Open Schedules for your brief.'
        subprocess.run([tool, '-title', 'Crews.Bot', '-message', 'Your daily brief is ready.',
                        '-open', self.url], timeout=8, check=True)
        return 'Notification requested. If blocked, check system permissions.'

    def start(self):
        def loop():
            while not self.stop.is_set():
                try:
                    self.handle({'op': 'tick'})
                except Exception:
                    logging.exception('Schedule check failed')
                self.stop.wait(30)
        threading.Thread(target=loop, daemon=True).start()

    def handle(self, body, instant=None):
        with self.lock, closing(sqlite3.connect(self.path)) as db:
            db.execute('CREATE TABLE IF NOT EXISTS state(id INTEGER PRIMARY KEY, payload TEXT)')
            db.execute('BEGIN IMMEDIATE')
            row = db.execute('SELECT payload FROM state WHERE id=1').fetchone()
            state = json.loads(row[0]) if row else dict(bindings={}, briefs={}, cfg=None)
            op = body.get('op')
            cfg = state['cfg']
            if op == 'tick' and (not cfg or cfg['status'] != 'active'):
                return
            tasks = [t for t in json.loads(self.source.read_text())['tasks'] if t.get('accessible', True)]
            ids = {t['id'] for t in tasks}
            rows, error = [], ''
            if op != 'tick':
                try:
                    rows = native(self.database, tasks)
                except sqlite3.Error:
                    error = 'Codex schedules unavailable. Check the local database and version.'
            instant = instant or datetime.now(timezone.utc)
            if op == 'link':
                key, target = body['schedule'], body['task']
                if not any(r['id'] == key for r in rows) or target and target not in ids:
                    raise ValueError('Schedule or task no longer available')
                state['bindings'][key] = target
            elif op == 'save':
                cfg = {k:body[k] for k in ('time','zone','days','scope','fixed','mode')}
                if not cfg['days'] or not set(cfg['days']) <= set(range(7)) or cfg['mode'] not in ('fixed','suggested'):
                    raise ValueError('Select at least one weekday and a mode')
                if len(cfg['fixed']) > 3 or len(set(cfg['fixed'])) != len(cfg['fixed']) or not set(cfg['scope']+cfg['fixed']) <= ids:
                    raise ValueError('Select up to three distinct, available tasks')
                if cfg['scope'] and not set(cfg['fixed']) <= set(cfg['scope']):
                    raise ValueError('Choose tasks inside the selected scope')
                if cfg['mode']=='fixed' and not cfg['fixed']:
                    raise ValueError('Pick at least one task for your list')
                time.fromisoformat(cfg['time'])
                ZoneInfo(cfg['zone'])
                cfg.update(status='active', since=instant.timestamp())
                state['cfg'] = cfg
            elif op in ('paused','off','active') and cfg:
                cfg.update(status=op, since=instant.timestamp())
            elif op not in ('view','tick','replace','snooze'):
                raise ValueError('Invalid schedule action')
            for r in rows:
                target = state['bindings'].get(r['id'])
                r['direct'] = target if target in ids else None
            response = dict(rows=rows, error=error, cfg=cfg, brief=None, upcoming=None,
                            alerts='Clickable desktop alerts' if shutil.which('terminal-notifier') else
                            'macOS alerts · Open Schedules manually' if sys.platform == 'darwin' else
                            'Desktop notifications unavailable · Check Schedules manually')
            alert = False
            if cfg:
                now = instant.astimezone(ZoneInfo(cfg['zone']))
                today = str(now.date())
                due = occurrence(now.date(), cfg)
                briefs = state['briefs']
                b = briefs.get(today)
                pool, picks = recommend(tasks, cfg, now)
                response.update(pool=list(pool), picks=picks)
                active = cfg['status']=='active'
                if op=='tick' and active and not b and now.weekday() in cfg['days'] and cfg['since'] <= due.timestamp() <= now.timestamp():
                    chosen = cfg['fixed'] if cfg['mode']=='fixed' else picks
                    items = [k for k in chosen if k in pool]
                    b = briefs[today] = dict(day=today, items=items, snoozes={}, late=now.timestamp()-due.timestamp()>90,
                        reasons={k:reason(pool[k],now)[1] if cfg['mode']=='suggested' else 'Selected by you' for k in items},
                        delivery='Saved. Delivery unconfirmed.')
                    b['empty'] = ('No open tasks in scope.' if not pool else
                                  'No selected tasks are available.' if cfg['mode']=='fixed' else
                                  'Not enough evidence. Check deadlines, next steps and blockers.') if not items else ''
                    alert = bool(items)
                    if not alert:
                        b['delivery']='No alert sent.'
                    for key in sorted(briefs)[:-31]:
                        del briefs[key]
                if op in ('replace','snooze'):
                    key=body['task']
                    if not b or key not in pool or key not in b['items']:
                        raise ValueError('Refresh the brief before editing')
                    if op=='replace':
                        new=body['new']
                        if new not in pool or new in b['items']:
                            raise ValueError('Choose another available task')
                        b['items'][b['items'].index(key)]=new
                        b['reasons'][new]='Chosen as a replacement'
                        b['snoozes'].pop(key,None)
                    elif active:
                        b['snoozes'][key]=now.timestamp()+1800
                    else:
                        raise ValueError('Resume the schedule first')
                if b:
                    for key, at in list(b['snoozes'].items()):
                        if not active or key not in pool or at <= now.timestamp():
                            del b['snoozes'][key]
                            alert |= active and key in pool and at <= now.timestamp()
                    visible=[k for k in b['items'] if k in pool]
                    response['brief']=dict(b,items=visible,reasons={k:b['reasons'][k] for k in visible},
                                           steps={k:pool[k].get('next','') for k in visible})
                if active:
                    response['upcoming']=upcoming(now,cfg,briefs)
            def persist():
                db.execute('INSERT OR REPLACE INTO state VALUES(1,?)',(json.dumps(state),))
                db.commit()
            if op!='view' and (not row or row[0]!=json.dumps(state)):
                persist()
            if alert and op=='tick':
                try:
                    b['delivery']=self.notify()
                except (OSError, subprocess.SubprocessError):
                    b['delivery']='Could not request an alert. Check notification permissions.'
                persist()
            return response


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
