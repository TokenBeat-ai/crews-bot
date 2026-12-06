"""Explicit Task–Chat metadata. Never discovers conversations or dispatches work."""
import copy
import re
import uuid
import os
import sqlite3
from pathlib import Path
from execution_records import clean, identity

PROVIDERS={'codex','claude_code','grok_bot'}

def key(link):
    return '|'.join(link[k] for k in ('provider','host','kind','id'))

def validate(value):
    if not isinstance(value,dict): raise ValueError('Chat link must be an object')
    allowed={'provider','host','kind','id','purpose','evidence','context','predecessor','origin','status','reason','outputs','role','usage','name'}
    if set(value)-allowed: raise ValueError('Unsupported Chat metadata')
    v=copy.deepcopy(value)
    if v.get('provider') not in PROVIDERS: raise ValueError('Unsupported Chat provider')
    v['host']=identity(v.get('host','local'))
    if v.get('kind') not in {'chat','bot_locator'}: raise ValueError('Explicit identity type required')
    if v['kind']=='bot_locator' and v['provider']!='grok_bot': raise ValueError('Only Grok supports Bot locators')
    if v['kind']=='chat':
        try:v['id']=str(uuid.UUID(v['id']))
        except (ValueError,KeyError,TypeError,AttributeError):raise ValueError('Verified full conversation ID required')
    else:v['id']=identity(v['id'])
    for name,default in [('purpose','Unspecified'),('evidence',''),('status','unknown'),('reason',''),('context','unknown'),('role','reference')]:v[name]=clean(v.get(name,default))
    if not v['evidence'].strip():raise ValueError('Explicit association evidence required; titles are not identity')
    if v['context'] not in {'fresh','fork','handoff','unknown'}:raise ValueError('Invalid context provenance')
    if v['role'] not in {'reference','execution'}:raise ValueError('Invalid link role')
    for field in ['predecessor','origin','name']:
        if field in v:v[field]=clean(v[field])
    if not isinstance(v.get('outputs',[]),list) or len(v.get('outputs',[]))>30:raise ValueError('Invalid output references')
    for x in v.get('outputs',[]):
        if not isinstance(x,str) or len(x)>500 or x.startswith(('/', 'file:', 'javascript:')) or '..' in x.split('/'):
            raise ValueError('Invalid output reference')
    v['outputs']=list(v.get('outputs',[]))
    u=v.get('usage',{})
    if set(u)-{'authorized','attribution','independent','evidence'}:raise ValueError('Invalid usage evidence')
    if type(u.get('authorized',False)) is not bool or type(u.get('independent',False)) is not bool:raise ValueError('Invalid usage flags')
    if u.get('attribution','unknown') not in {'exclusive','shared','unknown'}:raise ValueError('Invalid attribution')
    if u.get('independent') or u.get('attribution')=='exclusive':
        if not clean(u.get('evidence','')).strip():raise ValueError('Usage ownership and overlap evidence required')
    return v

def links(task):
    """Verified stored IDs only; read-only projection is idempotent."""
    found={}
    for raw in task.get('chat_links',[]):
        v=validate(raw);found[key(v)]=v
    def add(provider,cid,purpose,role='reference',kind='chat',**extra):
        if not cid:return
        try:v=validate(dict(provider=provider,host='local',kind=kind,id=cid,purpose=purpose,evidence='Existing explicit Task binding',role=role,**extra))
        except ValueError:return
        k=key(v)
        if k not in found:found[k]=v
        elif extra:
            for field in ('status','outputs'):
                if field in extra:found[k][field]=copy.deepcopy(extra[field])
    provider=task.get('execution_provider',task.get('host'))
    if provider=='codex':
        for field in ['thread_id','thread_a_id','thread_b_id','a_thread_id','b_thread_id','planning_thread_id']:
            add('codex',task.get(field),{'thread_id':'Execution','planning_thread_id':'Planning'}.get(field,'Related conversation'),'execution' if field=='thread_id' else 'reference')
    for a in task.get('execution',{}).get('attempts',[]):
        p=a.get('provider');c=a.get('claude',{});sid=c.get('session_id') or a.get('remote_session',{}).get('id')
        extras=dict(status=a.get('phase','unknown'),outputs=[m['path'] for m in a.get('artifacts',[])])
        if p in {'codex','claude_code'}:add(p,sid,'Execution '+a['id'],'execution',**extras)
        elif p=='grok_bot':add(p,a.get('direct',{}).get('bot') or a.get('bot_id'),'Bot main conversation','execution','bot_locator',**extras)
    return list(found.values())

def current_target(task):
    attempts=task.get('execution',{}).get('attempts',[])
    if attempts:
        a=attempts[-1];p=a.get('provider');sid=a.get('claude',{}).get('session_id') or a.get('remote_session',{}).get('id')
        if p=='grok_bot':sid=a.get('direct',{}).get('bot') or a.get('bot_id')
        if sid:return '|'.join([p,'local','bot_locator' if p=='grok_bot' else 'chat',sid])
    if task.get('execution_provider',task.get('host'))=='codex' and task.get('thread_id'):return 'codex|local|chat|'+task['thread_id']
    return None

def conversation_names(ls, home=None):
    result={}
    try:
        home=Path(home or os.environ.get('CODEX_HOME',str(Path.home()/'.codex'))).resolve()
        db=sqlite3.connect((home/'state_5.sqlite').as_uri()+'?mode=ro',uri=True)
        try:
            columns={r[1] for r in db.execute('pragma table_info(threads)')}
            if 'title' not in columns:return result
            field='name, title' if 'name' in columns else 'title, title'
            for link in ls:
                if link['provider']!='codex' or link['host']!='local' or link['kind']!='chat':continue
                row=db.execute('select '+field+' from threads where id=?',(link['id'],)).fetchone()
                if row:
                    value=next((x.strip() for x in row if isinstance(x,str) and x.strip()),None)
                    if value:result[key(link)]=value[:500]
        finally:db.close()
    except (OSError,sqlite3.Error):pass
    return result

def view(task, activities=None):
    ls=links(task);primary=task.get('primary_chat',current_target(task));names=conversation_names(ls)
    return {'links':[dict(v,key=key(v),primary=key(v)==primary,display_name=names.get(key(v)) or v.get('name') or 'Name unavailable',name_source='native' if key(v) in names else 'registered' if v.get('name') else 'unavailable',activity=(activities or {}).get(key(v),{}).get('activity','unknown'),activity_observation=(activities or {}).get(key(v),{})) for v in ls],
            'confirmed_count':sum(v['kind']=='chat' for v in ls),
            'unresolved_count':sum(v['kind']!='chat' for v in ls),'primary':primary}

def change(data,p):
    task=next(t for t in data['tasks'] if t['id']==p['target_task'])
    before=copy.deepcopy(task)
    ls=links(task);op=p['operation']
    if op=='link':
        v=validate(p['link']);k=key(v)
        old=next((x for x in ls if key(x)==k),None)
        if old:v=validate(dict(old,**p['link']))
        if v['provider']=='claude_code' and v['role']=='execution':
            for other in data['tasks']+data.get('archived_tasks',[]):
                if other['id']!=task['id'] and any(key(x)==k and x['role']=='execution' for x in links(other)):
                    raise ValueError('Managed Claude conversation belongs to another Task')
        by={key(x):x for x in ls};by[k]=v;ls=list(by.values())
    elif op=='primary':
        k=p['key'];v=next((x for x in ls if key(x)==k),None)
        if not v:raise ValueError('Primary must be an explicitly linked conversation')
        task['primary_chat']=k
    elif op!='migrate':raise ValueError('Unsupported relationship operation')
    task['chat_links']=ls
    if current_target(task):task.setdefault('primary_chat',current_target(task))
    if task!=before:task['relationship_revision']=task.get('relationship_revision',0)+1
    return {'result':'relationships saved; no dispatch or acceptance','task_id':task['id']}

def codex_ids(task, authorized=False):
    # Explicit local Codex associations only; existing allowlist still authorizes reads.
    return {x['id'] for x in links(task) if x['provider']=='codex' and x['host']=='local' and x['kind']=='chat' and (not authorized or x.get('usage',{}).get('authorized') is True or x['id']==task.get('thread_id'))}
