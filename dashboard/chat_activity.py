"""Read only registered local Chat identities; activity never changes Task state."""
import json
import os
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path
from execution_records import now
from task_chats import links, key


def desktop_activity(sid, home=None):
    home=Path(home or os.environ.get('CODEX_HOME',str(Path.home()/'.codex'))).resolve()
    sid=str(uuid.UUID(sid))
    db=sqlite3.connect((home/'state_5.sqlite').as_uri()+'?mode=ro',uri=True)
    try:row=db.execute('select rollout_path from threads where id=?',(sid,)).fetchone()
    finally:db.close()
    if not row:raise ValueError('Registered Chat is unavailable')
    path=Path(row[0]);resolved=path.resolve()
    if path.is_symlink() or not any(resolved.is_relative_to(home/x) for x in ('sessions','archived_sessions')):raise ValueError('Invalid registered path')
    # Stream a fixed-size snapshot of the whole log. A long turn may start far
    # before the final 4 MB; retain lifecycle state, never the transcript.
    turn=None;activity='unknown';stamp=None
    with path.open('rb') as f:
        size=os.fstat(f.fileno()).st_size
        first=json.loads(f.readline(65536))
        if first.get('type')!='session_meta' or first.get('payload',{}).get('id')!=sid:raise ValueError('Identity mismatch')
        while f.tell()<size:
            line=f.readline(size-f.tell())
            if not line.endswith(b'\n'):break # writer has not finished this event
            try:event=json.loads(line)
            except ValueError:continue
            p=event.get('payload',{})
            if event.get('type')!='event_msg' or p.get('thread_id',sid)!=sid:continue
            if p.get('type')=='task_started' and p.get('turn_id'):
                turn=p['turn_id'];activity='running';stamp=event.get('timestamp')
            elif turn and p.get('turn_id')==turn and p.get('type') in {'task_complete','turn_aborted'}:
                activity='idle';stamp=event.get('timestamp')
    if activity=='running':
        try:
            age=(datetime.now(timezone.utc)-datetime.fromisoformat(stamp.replace('Z','+00:00'))).total_seconds()
            if age>86400:activity='unknown'
        except (ValueError,TypeError,AttributeError):activity='unknown'
    return {'activity':activity,'turn_id':turn,'event_at':stamp,'source':'Registered Codex Desktop native events','observed_at':now()}


def collect(workspace, home=None):
    w=Path(workspace);data=json.loads((w/'tasks.json').read_text());result={}
    managed={}
    for t in data['tasks']:
        for a in t.get('execution',{}).get('attempts',[]):
            sid=a.get('claude',{}).get('session_id') or a.get('remote_session',{}).get('id')
            if a['provider']=='grok_bot':sid=a.get('direct',{}).get('bot') or a.get('bot_id')
            if sid:
                k='|'.join([a['provider'],'local','bot_locator' if a['provider']=='grok_bot' else 'chat',sid])
                phase=a['phase'];activity='running' if phase=='started' else 'idle' if phase in {'reported_complete','review','accepted'} else 'unknown'
                observation=a.get('observation') or {};stamp=observation.get('observed_at') or a.get('claude',{}).get('observed_at') or a.get('codex',{}).get('observed_at')
                try:
                    if activity=='running' and (datetime.now(timezone.utc)-datetime.fromisoformat(stamp.replace('Z','+00:00'))).total_seconds()>120:activity='unknown'
                except (ValueError,TypeError,AttributeError):
                    if activity!='idle':activity='unknown'
                if k not in managed or (stamp or '')>(managed[k].get('event_at') or ''):
                    managed[k]={'activity':activity,'source':'Registered native adapter observation','observed_at':now(),'event_at':stamp}
    for t in data['tasks']:
        for link in links(t):
            k=key(link)
            if k in result:continue
            if k in managed:result[k]=managed[k];continue
            row={'activity':'unknown','source':'No supported current native observation','observed_at':now()}
            if link['provider']=='codex' and link['host']=='local' and link['kind']=='chat':
                try:row=desktop_activity(link['id'],home)
                except (OSError,ValueError,TypeError,sqlite3.Error):row['source']='Registered native evidence unavailable'
            result[k]=row
    target=w/'.chat-activity.json';temp=target.with_suffix('.tmp');temp.write_text(json.dumps({'observed_at':now(),'chats':result},ensure_ascii=False));os.replace(temp,target)
    return result


def load(workspace):
    try:
        data=json.loads((Path(workspace)/'.chat-activity.json').read_text())
        age=(datetime.now(timezone.utc)-datetime.fromisoformat(data['observed_at'])).total_seconds()
        return data['chats'] if 0<=age<=120 else {}
    except (OSError,ValueError,KeyError,TypeError):return {}


def running_links(task, workspace, refresh=False):
    """One shared Running gate for presentation and acceptance."""
    observations=collect(workspace) if refresh else load(workspace)
    return [link for link in links(task) if observations.get(key(link),{}).get('activity')=='running']
