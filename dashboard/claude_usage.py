"""Explicitly bound transcript usage only; provider-reported values, never a bill."""
import json
import os
import re
import tempfile
import uuid
from datetime import datetime, timezone
from pathlib import Path

KEYS = ('input_tokens', 'cache_read_input_tokens', 'cache_creation_input_tokens', 'output_tokens')

def parse(raw, sid):
    messages = {}
    for line in raw.splitlines():
        event = json.loads(line)
        if event.get('sessionId') != sid or event.get('type') != 'assistant':
            continue
        m = event.get('message', {})
        if not m.get('usage'): continue
        mid, model, u = m.get('id'), m.get('model'), m['usage']
        if not isinstance(mid, str) or not mid or not isinstance(model, str) or not re.fullmatch(r'[A-Za-z0-9_.:/-]{1,120}', model):
            raise ValueError('missing_message_identity')
        values = tuple(u.get(k) for k in KEYS)
        if any(type(v) is not int or not 0 <= v <= 2**53-1 for v in values):
            raise ValueError('missing_or_invalid_usage')
        previous = messages.get(mid)
        # Streaming blocks can repeat a message; retain monotonic final counters.
        if previous and (previous[0] != model or any(v < old for v, old in zip(values, previous[1]))):
            raise ValueError('conflicting_message_usage')
        messages[mid] = (model, values)
    return messages

def snapshot(messages):
    sums = [sum(v[1][i] for v in messages.values()) for i in range(4)]
    uncached, cached, created, output = sums
    total = sum(sums)
    if total > 2**53-1: raise ValueError('usage_too_large')
    return dict(provider='claude_code', captured_at=datetime.now(timezone.utc).isoformat(),
        models=sorted({v[0] for v in messages.values()}), model_complete=True,
        message_count=len(messages), warnings=[], cost_usd=None,
        scope='Registered main-session transcript; provider-reported, not account billing. Subagent usage may be absent.',
        usage=dict(input_tokens=uncached+cached+created,cached_input_tokens=cached,
                   cache_creation_input_tokens=created,output_tokens=output,total_tokens=total))

def refresh(workspace, tid, config_root=None):
    w = Path(workspace)
    root = Path(config_root or os.environ.get('CLAUDE_CONFIG_DIR', str(Path.home()/'.claude')))
    data = json.loads((w/'tasks.json').read_bytes())
    task = next(t for t in data['tasks']+data.get('archived_tasks', []) if t['id']==tid)
    messages = {}; sessions = set(); chat_entries={}
    try:
        for a in task.get('execution', {}).get('attempts', []):
            b = a.get('claude', {})
            if not b.get('session_id'): continue
            sid = str(uuid.UUID(b['session_id']))
            if sid in sessions: continue
            sessions.add(sid)
            path = root/'projects'/re.sub(r'[^a-zA-Z0-9]', '-', b['cwd'])/(sid+'.jsonl')
            if path.is_symlink() or path.stat().st_size > 8*1024*1024: raise ValueError('unsupported_transcript')
            session_messages=parse(path.read_text(), sid)
            if not session_messages:raise ValueError('usage_not_recorded')
            chat_entries[sid]=dict(snapshot=dict(snapshot(session_messages),source_id='claude-session:'+sid),error=None,task_ids=[tid])
            for mid, item in session_messages.items():
                if mid in messages and messages[mid]!=item: raise ValueError('conflicting_copied_usage')
                messages[mid]=item
        if not messages: raise ValueError('usage_not_recorded')
        entry = dict(snapshot=snapshot(messages), error=None)
    except (OSError, ValueError, KeyError, TypeError):
        entry = dict(error='usage_unavailable')
    lock = w/'claude-usage.lock'
    try: fd = os.open(lock, os.O_CREAT|os.O_EXCL|os.O_WRONLY, 0o600)
    except FileExistsError: return
    os.close(fd)
    try:
        saved = load(w)
        if entry.get('error') and tid in saved['tasks']:
            entry['snapshot']=saved['tasks'][tid].get('snapshot')
        saved['tasks'][tid]=entry
        chats=saved.setdefault('chats',{})
        for sid,row in chat_entries.items():
            row['task_ids']=sorted(set(row['task_ids']+chats.get(sid,{}).get('task_ids',[])))
            chats[sid]=row
        if entry.get('error'):
            for sid in sessions:
                if sid in chats and sid not in chat_entries:chats[sid]['error']='usage_unavailable'
        with tempfile.NamedTemporaryFile(mode='w', dir=w, delete=False) as f:
            json.dump(saved, f); f.flush(); os.fsync(f.fileno()); name=f.name
        os.replace(name,w/'claude-usage.json')
    finally: lock.unlink()

def load(workspace):
    p=Path(workspace)/'claude-usage.json'
    try:
        if p.is_symlink() or p.stat().st_size>2*1024*1024: raise ValueError()
        d=json.loads(p.read_text())
        if d.get('schema')!=1 or not isinstance(d.get('tasks'),dict): raise ValueError()
        if not isinstance(d.get('chats',{}),dict):raise ValueError()
        for sid,entry in d.get('chats',{}).items():
            if str(uuid.UUID(sid))!=sid or not isinstance(entry.get('task_ids'),list) or any(not isinstance(t,str) for t in entry['task_ids']):raise ValueError()
        for entry in list(d['tasks'].values())+list(d.get('chats',{}).values()):
            s=entry.get('snapshot')
            if s:
                if s.get('provider')!='claude_code' or any(type(v)!=int or not 0<=v<=2**53-1 for v in s['usage'].values()): raise ValueError()
                if s['usage']['total_tokens']!=s['usage']['input_tokens']+s['usage']['output_tokens']: raise ValueError()
        return d
    except (OSError,ValueError,KeyError,TypeError): return {'schema':1,'tasks':{}}
