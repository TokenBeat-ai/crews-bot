"""Explicit local test protocol peer. No credentials, network, shell or model calls.
Messages containing [approval], [file], [permissions], [slow], [fail] or [no-cancel]
select deterministic scenarios; these markers are never interpreted by the real adapter.
"""
import json
import queue
import sys
import threading
import time
import uuid
inbox=queue.Queue();lock=threading.Lock();thread_id=None;turn=None;approval=None;remaining=[];next_delta=0

def send(value):
    with lock:print(json.dumps(value),flush=True)
def notify(method,params):send({'method':method,'params':params})
def finish(status):
    global turn,approval,remaining
    if not turn:return
    notify('turn/completed',{'threadId':thread_id,'turn':{'id':turn['id'],'status':status,'error':None}})
    turn=None;approval=None;remaining=[]
def reader():
    for line in sys.stdin:
        try:inbox.put(json.loads(line))
        except ValueError:pass
    inbox.put(None)
threading.Thread(target=reader,daemon=True).start()
while True:
    try:r=inbox.get(timeout=.03)
    except queue.Empty:r={}
    if r is None:break
    m=r.get('method');params=r.get('params',{});rid=r.get('id')
    if m=='initialize':send({'id':rid,'result':{'userAgent':'crews-bot-mock'}})
    elif m in {'thread/start','thread/resume'}:
        thread_id=params.get('threadId') or str(uuid.uuid4());send({'id':rid,'result':{'thread':{'id':thread_id},'model':'local-mock','modelProvider':'mock'}})
    elif m=='turn/start':
        prompt=params['input'][0]['text'];turn={'id':str(uuid.uuid4()),'prompt':prompt,'text':''};send({'id':rid,'result':{'turn':{'id':turn['id'],'status':'inProgress','items':[]}}})
        notify('turn/started',{'threadId':thread_id,'turn':{'id':turn['id'],'status':'inProgress'}})
        notify('item/started',{'threadId':thread_id,'turnId':turn['id'],'item':{'id':'answer','type':'agentMessage','text':''}})
        remaining=list('Mock plan: review the request, prepare the text, verify the result. ')
        next_delta=time.monotonic()+.05
        if '[fail]' in prompt:finish('failed');continue
        if any(x in prompt for x in ['[approval]','[file]','[permissions]']):
            # Initial streaming precedes a native-shaped approval request.
            notify('item/agentMessage/delta',{'threadId':thread_id,'turnId':turn['id'],'itemId':'answer','delta':'I need your decision before continuing.\n'})
            turn['text']='I need your decision before continuing.\n'
            kind='fileChange' if '[file]' in prompt else 'permissions' if '[permissions]' in prompt else 'commandExecution'
            approval='mock-request-'+turn['id'];p={'threadId':thread_id,'turnId':turn['id'],'itemId':'tool','reason':'Fictional local approval test; no command is executed','cwd':params.get('cwd','/mock')}
            if kind=='commandExecution':p.update(command='printf mock-approved',availableDecisions=['accept','decline','cancel'])
            if kind=='fileChange':
                notify('item/started',{'threadId':thread_id,'turnId':turn['id'],'item':{'id':'tool','type':'fileChange','changes':[{'path':'fictional.txt','diff':'+ fictional text','kind':{'type':'add'}}]}})
            if kind=='permissions':p.update(permissions={'network':{'enabled':True}},startedAtMs=int(time.time()*1000))
            send({'id':approval,'method':'item/'+kind+'/requestApproval','params':p})
    elif m=='turn/interrupt':
        send({'id':rid,'result':{}})
        if turn and '[no-cancel]' not in turn['prompt']:finish('interrupted')
    elif rid==approval and 'result' in r and turn:
        result=r['result'];accepted=result.get('decision')=='accept' or bool(result.get('permissions'))
        notify('serverRequest/resolved',{'threadId':thread_id,'requestId':approval});approval=None
        suffix='Approved once. ' if accepted else 'Denied; continuing without the requested action. '
        remaining=list(suffix)+remaining;next_delta=time.monotonic()+.05
    elif m and rid is not None:send({'id':rid,'error':{'code':-32601,'message':'Unsupported mock method'}})
    if turn and not approval and time.monotonic()>=next_delta:
        if remaining:
            size=1 if '[slow]' in turn['prompt'] or '[no-cancel]' in turn['prompt'] else 5
            delta=''.join(remaining[:size]);remaining=remaining[size:];turn['text']+=delta
            notify('item/agentMessage/delta',{'threadId':thread_id,'turnId':turn['id'],'itemId':'answer','delta':delta});next_delta=time.monotonic()+(.3 if size==1 else .06)
        else:
            notify('item/completed',{'threadId':thread_id,'turnId':turn['id'],'item':{'id':'answer','type':'agentMessage','text':turn['text']}});finish('completed')
