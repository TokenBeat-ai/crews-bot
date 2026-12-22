"""Read only explicitly registered local Codex Desktop sessions. Never dispatch."""
import copy
import json
import os
import sqlite3
import uuid
from pathlib import Path
from execution_records import digest, canonical, now, LIMIT
from grok_dispatch import records, find
from task_review import save_artifact

MAX_LOG=32*1024*1024

def read_session(sid,home=None):
    from desktop_log import events
    lines=list(events(sid,home,budget=MAX_LOG))
    raw=canonical(lines)
    turn=None;activity='unknown';answer='';ended=None
    for e in lines:
        q=e.get('payload',{})
        if e.get('type')!='event_msg':continue
        if q.get('thread_id',sid)!=sid:continue
        if q.get('type')=='task_started' and q.get('turn_id'):
            turn=q['turn_id'];activity='running';answer='';ended=None
        elif q.get('turn_id')==turn and turn:
            if q.get('type')=='task_complete':activity='idle';answer=q.get('last_agent_message') or '';ended=e.get('timestamp')
            elif q.get('type')=='turn_aborted':activity='stopped';answer=''
    if not turn:raise ValueError('No correlated Desktop turn evidence')
    return {'turn_id':turn,'activity':activity,'answer':answer,'ended_at':ended,'observed_at':now(),'source':'registered Codex Desktop native events','fingerprint':digest(raw)}


def eligible(t):
    return not t.get('execution') and t.get('execution_provider')=='codex' and bool(t.get('thread_id')) and t.get('host_id','local')=='local'


def collect(w,tid,home=None):
    w=Path(w);original=find(json.loads((w/'tasks.json').read_text()),tid)
    if not eligible(original):return {'result':'unsupported'}
    try:
        o=read_session(original['thread_id'],home);answer=o.pop('answer');payload=None;output_path=None
        if o['activity']=='idle' and answer.strip() and original.get('artifact'):
            output_path=Path(original['artifact'])
            if not output_path.is_absolute() or output_path.suffix.lower() not in {'.txt','.md','.csv','.json','.pdf','.png','.jpg'}:raise ValueError('Registered output is unavailable for collection')
            if output_path.is_symlink() or not output_path.is_file() or output_path.stat().st_size>LIMIT:raise ValueError('Registered output is missing or oversized')
            payload=output_path.read_bytes()
            if len(payload)>LIMIT:raise ValueError('Registered output exceeds budget')
            o['source_hash']=digest(payload)
        with records(w/'tasks.json') as data:
            t=find(data,tid)
            if digest(canonical(t))!=digest(canonical(original)) or t.get('execution'):return {'result':'superseded'}
            prev=t.get('desktop_observation',{});same=prev.get('fingerprint')==o['fingerprint'] and prev.get('source_hash')==o.get('source_hash');t['desktop_observation']=o
            if same and not prev.get('error'):return {'result':'unchanged'}
            if o['activity']=='idle' and answer.strip():
                attempt='desktop-'+str(uuid.UUID(o['turn_id']))
                artifacts=[save_artifact(w,tid,attempt,'response.txt',answer.encode())]
                if payload is not None:artifacts.append(save_artifact(w,tid,attempt,output_path.name,payload))
                t['collected_delivery']={'attempt':attempt,'phase':'review','artifacts':artifacts,'source':o['source'],'at':now()}
        return {'result':'observed'}
    except (OSError,ValueError,KeyError,TypeError,sqlite3.Error):
        with records(w/'tasks.json') as data:
            t=find(data,tid)
            if digest(canonical(t))!=digest(canonical(original)):return {'result':'superseded'}
            t.setdefault('desktop_observation',{}).update(activity='unknown',error='Desktop evidence or declared output unavailable. Last business stage retained; inspect the chat or register delivery.',observed_at=now())
        return {'result':'unavailable'}
