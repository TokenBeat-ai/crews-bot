#!/usr/bin/env python3
"""Small direct Grok Bot client. Private protocol; no automatic send retries."""
import argparse
import base64
import copy
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import tempfile
import time
import uuid
import urllib.error
import urllib.parse
import urllib.request
from contextlib import contextmanager
from execution_records import active, canonical, digest, now, project, confined, LIMIT
from grok_dispatch import records, find, envelope
from grok_results import Receiver

API = 'https://api2.cursor.sh'
CLIENT_ID = 'KbZUR41cY7W6zRSdpSUJ7I7mLYBKOCmB'

class ConnectionError(ValueError):
    pass

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        raise ConnectionError('redirect_refused')

def http(url, body=None, headers=None, limit=4*1024*1024):
    request = urllib.request.Request(url, data=None if body is None else canonical(body), headers=headers or {})
    try:
        with urllib.request.build_opener(NoRedirect()).open(request, timeout=20) as response:
            raw = response.read(limit+1)
            if len(raw)>limit: raise ConnectionError('response_too_large')
            return raw
    except urllib.error.HTTPError as e:
        raise ConnectionError('http_'+str(e.code)) from None
    except (OSError, urllib.error.URLError):
        raise ConnectionError('network_unavailable') from None

def b64(raw): return base64.urlsafe_b64encode(raw).decode().rstrip('=')

class Auth:
    """Dedicated local credentials; never embedded in tasks, HTML or CLI output."""
    def __init__(self, workspace):
        self.root = Path(workspace).resolve()/'.grok'
        if self.root.is_symlink(): raise ConnectionError('unsafe_auth_directory')
        self.root.mkdir(mode=0o700, exist_ok=True)
        if self.root.stat().st_mode & 0o077: raise ConnectionError('auth_directory_requires_0700')
        self.path = self.root/'credentials.json'
    @contextmanager
    def locked(self):
        lock=self.root/'auth.lock'
        fd=os.open(lock,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600); os.close(fd)
        try: yield
        finally: lock.unlink(missing_ok=True)
    def read(self, name='credentials.json'):
        path=self.root/name
        fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW)
        with os.fdopen(fd) as f:
            if os.fstat(f.fileno()).st_mode & 0o077: raise ConnectionError('auth_file_requires_0600')
            return json.load(f)
    def save(self, data, name='credentials.json'):
        path=self.root/name
        if path.is_symlink(): raise ConnectionError('unsafe_auth_file')
        with tempfile.NamedTemporaryFile(mode='w',dir=self.root,delete=False) as f:
            json.dump(data,f);f.flush();os.fsync(f.fileno());tmp=Path(f.name)
        try: os.replace(tmp,path)
        finally: tmp.unlink(missing_ok=True)
    def begin(self):
        with self.locked():
            verifier=b64(secrets.token_bytes(32)); login_id=str(uuid.uuid4())
            self.save(dict(verifier=verifier,uuid=login_id,created=time.time()),'pending.json')
        return API.replace('api2.cursor.sh','cursor.com')+'/loginDeepControl?'+urllib.parse.urlencode(dict(challenge=b64(hashlib.sha256(verifier.encode()).digest()),uuid=login_id,mode='login',redirectTarget='cli'))
    def finish(self):
        with self.locked():
            p=self.read('pending.json')
            if time.time()-p['created']>600: raise ConnectionError('login_expired')
            d=json.loads(http(API+'/auth/poll?'+urllib.parse.urlencode({k:p[k] for k in ('uuid','verifier')})))
            if not d.get('accessToken') or not d.get('refreshToken'): raise ConnectionError('login_not_complete')
            self.save(dict(access=d['accessToken'],refresh=d['refreshToken'],machine=secrets.token_hex(32),refreshed=time.time()))
            (self.root/'pending.json').unlink()
        return {'authenticated':True}
    def token(self, force=False):
        with self.locked():
            d=self.read()
            if force or time.time()-d['refreshed']>900:
                result=json.loads(http(API+'/oauth/token',dict(grant_type='refresh_token',client_id=CLIENT_ID,refresh_token=d['refresh']),{'Content-Type':'application/json'}))
                if result.get('shouldLogout') or not result.get('access_token'): raise ConnectionError('login_required')
                d.update(access=result['access_token'],refresh=result.get('refresh_token',d['refresh']),refreshed=time.time());self.save(d)
            return d

class Client:
    def __init__(self, workspace):
        self.auth=Auth(os.environ.get('CREWS_GROK_AUTH_WORKSPACE') or workspace)
    def rpc(self, method, body):
        d=self.auth.token(); prev=165; out=[]
        for i,x in enumerate(int(time.time()*1000/1000000).to_bytes(6,'big')):
            prev=((x^prev)+i)&255;out.append(prev)
        headers={'Content-Type':'application/json','Connect-Protocol-Version':'1','Authorization':'Bearer '+d['access'],
          'x-cursor-client-type':'sand','x-cursor-client-version':'0.78.0','x-cursor-client-os':'darwin','x-cursor-client-source':'sand-desktop',
          'x-sand-box-namespace':'prod','x-ghost-mode':'true','x-cursor-checksum':b64(bytes(out))+d['machine'],'x-request-id':str(uuid.uuid4())}
        return json.loads(http(API+'/aiserver.v1.GrokBotService/'+method,body,headers))
    def bots(self):
        return [{k:a.get(k) for k in ('agentId','name','description')} for a in self.rpc('ListGrokBotAgents',{}).get('agents',[])]
    def download(self, agent, path):
        prefix='/home/box/agent-data/agents/'+agent+'/assets/'
        if not re.fullmatch(re.escape(prefix)+r'[A-Za-z0-9][A-Za-z0-9._-]{0,199}',path): raise ConnectionError('unsafe_remote_attachment')
        reads=self.rpc('ResolveGrokBotAttachmentReads',{'agentId':agent,'paths':[path]}).get('reads',[])
        if len(reads)!=1 or reads[0].get('path')!=path: raise ConnectionError('attachment_resolution_mismatch')
        item=reads[0]; u=urllib.parse.urlsplit(item.get('url',''))
        # An explicit storage host, no redirects, no authorization sent to storage.
        if u.scheme!='https' or u.hostname!='agent-stores.s3.us-east-1.amazonaws.com' or u.port not in (None,443) or u.username or u.password or u.fragment: raise ConnectionError('unapproved_attachment_host')
        if int(item.get('sizeBytes',LIMIT+1))>LIMIT: raise ConnectionError('attachment_too_large')
        raw=http(item['url'],limit=LIMIT)
        if len(raw)!=int(item['sizeBytes']): raise ConnectionError('attachment_size_mismatch')
        return raw

def publish(workspace):
    from render_dashboard import render
    w=Path(workspace)
    lock=w/'tasks.dashboard.lock';fd=os.open(lock,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600);os.close(fd)
    try: render(w/'tasks.json',w/'workflows.json',w/'dashboard.html',workspace_path=w)
    finally:lock.unlink(missing_ok=True)

from coordinator_entry import guarded

@guarded()
def send(workspace, tid, bot, revision, client, *, skill_text="", local_scope=None):
    w=Path(workspace);path=w/'tasks.json'
    uuid.UUID(bot)
    bots=client.bots()
    if not any(x['agentId']==bot for x in bots): raise ConnectionError('bot_not_in_account')
    native_rows=client.rpc('ListGrokBotAgentStatuses',{'agentIds':[bot]}).get('statuses',[])
    native_matches=[x for x in native_rows if x.get('agentId')==bot]
    if len(native_matches)!=1:raise ConnectionError('native_bot_state_unavailable')
    live=native_matches[0].get('live',{})
    if any(live.get(k) for k in ('isRunning','isComposingMessage','currentActivity','awaitingUserResponse')):
        raise ConnectionError('native_bot_busy')
    baseline=client.rpc('ListGrokBotTranscriptEntries',{'agentId':bot,'limit':1}).get('entries',[])
    cursor=max([int(x['seq']) for x in baseline]+[0])
    with records(path,revision) as data:
        task=find(data,tid);a=active(task);payload=envelope(task)
        if a.get('direct') or a.get('transport'): raise ConnectionError('already_attempted_use_result_do_not_resend')
        if a['phase']!='prepared': raise ConnectionError('not_prepared')
        if a.get('bot_id') not in (None,bot): raise ConnectionError('wrong_bot')
        if a['remote_session']['id']: raise ConnectionError('only_main_session_supported')
        for other in data['tasks']:
            if other['id']!=tid and other.get('execution'):
                old=active(other)
                if old.get('direct',{}).get('bot')==bot and old['phase'] not in ('accepted','review','reported_complete'): raise ConnectionError('bot_has_unresolved_task')
        text='Execute this authorized task. Return substantive results and requested attachments in this conversation. Do not access the coordinator local filesystem. Remote completion is subject to coordinator review. Prefix your final substantive text result with CREWS_RESULT.\n'+json.dumps(payload,ensure_ascii=False)
        if local_scope:
            from agent_folders import grok_instruction
            text = grok_instruction(w, local_scope) + '\nPrefix your final result with CREWS_RESULT.\n' + json.dumps(payload, ensure_ascii=False)
        if skill_text:
            text += skill_text
        mid=str(uuid.uuid4())
        a['direct']=dict(bot=bot,message_id=mid,baseline=cursor,payload_sha256=digest(text.encode()),reserved_at=now(),last_fingerprint=None)
        a['bot_id']=bot;a['phase']='sending';project(task)
        from task_review import start_work
        start_work(task,'Authorized Grok dispatch',actor='Grok adapter')
    # Reservation is durable before sending. Exceptions never trigger a resend.
    try:
        result=client.rpc('SendGrokBotUserMessage',dict(agentId=bot,messageId=mid,text=text,sentAtMs=str(int(time.time()*1000)),source='GROK_BOT_CLIENT_SURFACE_DESKTOP',initiator='GROK_BOT_USER_MESSAGE_INITIATOR_USER',sendSource='GROK_BOT_SEND_SOURCE_CHAT'))
        delivery=result.get('delivery','')
        phase='sent' if delivery.startswith('GROK_BOT_USER_MESSAGE_DELIVERY_ACCEPTED') else 'blocked' if delivery=='GROK_BOT_USER_MESSAGE_DELIVERY_REFUSED' else 'unknown'
    except (ValueError,OSError): phase='unknown'
    with records(path) as data:
        a=active(find(data,tid))
        if a.get('direct',{}).get('message_id')!=mid: raise ConnectionError('attempt_changed')
        if a['phase']=='sending': a['phase']=phase;project(find(data,tid))
    publish(w)
    return dict(task_id=tid,message_id=mid,phase=phase)

def transcript(client, binding, max_pages=20):
    entries=[];before=None
    for _ in range(max_pages):
        body=dict(agentId=binding['bot'],limit=200)
        if before is not None:body['beforeSeq']=str(before)
        page=client.rpc('ListGrokBotTranscriptEntries',body).get('entries',[])
        if not page:break
        low=min(int(x['seq']) for x in page)
        if before is not None and low>=before: raise ConnectionError('transcript_cursor_stalled')
        for e in page:
            if int(e['seq'])>binding['baseline']:
                value=json.loads(base64.b64decode(e['body'],validate=True))
                value['_revision']=int(e.get('updatedSeq',e['seq']))
                entries.append((int(e['seq']),value))
        if low<=binding['baseline'] or len(page)<200:break
        before=low
    else:raise ConnectionError('transcript_scan_limit')
    matches=[v for _,v in entries if v.get('clientNonce')==binding['message_id'] and v.get('role')=='user']
    turns={v.get('requestId') for v in matches}
    if len(turns)!=1 or None in turns: return None,[]
    turn=turns.pop()
    # Additional turns are explicit coordinator-verified migration bindings, never inferred from proximity.
    allowed={turn,*binding.get('related_turn_ids',[])}
    return turn,sorted([(s,v) for s,v in entries if v.get('requestId') in allowed],key=lambda x:x[0])

def collect(workspace, tid, client, statuses=None, max_pages=20):
    w=Path(workspace);path=w/'tasks.json'
    task=find(json.loads(path.read_bytes()),tid);a=active(task); binding=copy.deepcopy(a.get('direct'))
    if not binding:return {'task_id':tid,'result':'not_direct'}
    receiver=Receiver(w,tid)
    try:
        if statuses is None: statuses=client.rpc('ListGrokBotAgentStatuses',{'agentIds':[binding['bot']]}).get('statuses',[])
        turn,entries=transcript(client,binding,max_pages)
        live=next((x.get('live',{}) for x in statuses if x.get('agentId')==binding['bot']),{})
        settlement=live.get('lastTurnSettlement',{})
        if settlement.get('turnId')!=turn and binding.get('settlement',{}).get('turnId')==turn:
            settlement=binding['settlement']
        settled=bool(turn and settlement.get('turnId')==turn and settlement.get('clientNonce')==binding['message_id'])
        relevant={'entries':entries,'settlement':settlement if settled else None}
        fingerprint=digest(canonical(relevant))
        if not entries:
            delivery=client.rpc('GetGrokBotSendStatus',{'agentId':binding['bot'],'messageId':binding['message_id']}).get('status')
            with records(path) as data:
                t=find(data,tid);current=active(t)
                if current.get('direct')==binding and current['phase'] in ('sending','sent','unknown'):
                    current['phase']='blocked' if delivery=='GROK_BOT_SEND_STATUS_REJECTED' else 'sent' if delivery=='GROK_BOT_SEND_STATUS_ACCEPTED' else 'unknown'
                    project(t)
            return {'task_id':tid,'result':'awaiting_echo'}
        if fingerprint==binding.get('last_fingerprint'):
            if a['phase']=='unknown' and binding.get('last_phase'):
                with records(path) as data:
                    t=find(data,tid);current=active(t)
                    if current.get('direct')==binding and current['phase']=='unknown':
                        current['phase']=binding['last_phase'];project(t)
            return {'task_id':tid,'result':'unavailable_output' if binding.get('settled') and a['phase']=='unknown' and not a['artifacts'] else 'unchanged'}
        watermark=max(v['_revision'] for _,v in entries)
        if watermark<binding.get('watermark',0) or (watermark==binding.get('watermark',0) and binding.get('settled')):
            return {'task_id':tid,'result':'stale_remote_observation'}
        files=[]; texts=[]; attachment_names={}
        for seq,v in entries:
            if not settled or settlement.get('outcome')!='success' or v.get('kind')!='send-message':continue
            m=v.get('message',{})
            if m.get('type')=='text':texts.append(str(m.get('content','')))
            if m.get('type')=='attachment':
                u=urllib.parse.urlsplit(m.get('url',''))
                if u.scheme!='file' or u.netloc or u.query or u.fragment:raise ConnectionError('unsupported_attachment_reference')
                suffix=Path(m.get('file_name','')).suffix.lower()
                if suffix not in {'.txt','.md','.csv','.json','.pdf','.png','.jpg'}:raise ConnectionError('unsupported_attachment_type')
                raw=client.download(binding['bot'],u.path)
                name=m.get('file_name','')
                if name in attachment_names:
                    files=[f for f in files if f[0]!=attachment_names[name]]
                local_name=f'result-{seq}{suffix}'
                attachment_names[name]=local_name
                files.append((local_name,raw))
        # Progress remains progress; a bare completion claim never becomes evidence.
        if not files and settled and settlement.get('outcome')=='success' and len('\n'.join(texts).strip())>=20:
            files.append(('result.md',('\n\n'.join(texts)).encode()))
        if len(files)>10 or sum(len(raw) for _,raw in files)>LIMIT:raise ConnectionError('result_too_large')
        execution_proof=any(v.get('kind')=='send-message' or v.get('role')=='assistant' for _,v in entries)
        phase='reported_complete' if files else 'unknown' if settled and settlement.get('outcome')=='success' else 'blocked' if settled or live.get('awaitingUserResponse') else 'started' if execution_proof else 'sent'
        receipt=dict(receiver.binding,event_id='rpc-'+fingerprint[:48],phase=phase,observed_at=now(),source='executor_report',artifacts=[dict(name=name,size=len(raw),sha256=digest(raw),version=digest(raw)) for name,raw in files])
        # Recheck binding and current observations before staging/importing anything.
        current=active(find(json.loads(path.read_bytes()),tid))
        if current.get('direct')!=binding: return {'task_id':tid,'result':'superseded'}
        if current['phase'] in ('review','accepted') and not settled: return {'task_id':tid,'result':'unchanged'}
        status,result=receiver.receive(receiver.token,{'receipt':receipt,'files':[dict(name=n,base64=base64.b64encode(b).decode()) for n,b in files]},expected_direct=binding,direct_update={'fingerprint':fingerprint,'turn':turn,'watermark':watermark,'settled':settled,'phase':phase,'settlement':settlement if settled else {}})
        if status!=200 or result.get('result')!='recorded':raise ConnectionError('receipt_not_recorded')
        publish(w)
        return dict(task_id=tid,result='unavailable_output' if phase=='unknown' and settled else 'recorded',phase=phase,artifact_count=len(files))
    except (ValueError,OSError,KeyError,TypeError):
        with records(path) as data:
            t=find(data,tid);current=active(t)
            if current.get('direct')==binding and current['phase'] not in ('review','accepted','reported_complete'):
                current['phase']='unknown';project(t)
        return {'task_id':tid,'result':'unavailable','detail':'Connection or result verification failed; no resend. Run login or inspect the task.'}


class ObserverClient:
    """An explicit method allowlist; synchronization cannot invoke Send or inference."""
    ALLOWED={'ListGrokBotAgentStatuses','ListGrokBotTranscriptEntries','GetGrokBotSendStatus','ResolveGrokBotAttachmentReads'}
    def __init__(self,client):self.client=client
    def rpc(self,method,body):
        if method not in self.ALLOWED:raise ConnectionError('observer_method_forbidden')
        return self.client.rpc(method,body)
    def download(self,agent,path):return self.client.download(agent,path)


def refresh_registered(workspace, client=None):
    w=Path(workspace)
    tasks=json.loads((w/'tasks.json').read_bytes())['tasks']
    ids=[t['id'] for t in tasks if t.get('execution') and active(t).get('direct')]
    if not ids:return {'enabled':False,'results':[]}
    client=ObserverClient(client or Client(w))
    return {'enabled':True,'results':[collect(w,tid,client) for tid in ids[:20]],'remaining':max(0,len(ids)-20)}

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--workspace',required=True,type=Path)
    sub=p.add_subparsers(dest='command',required=True)
    login=sub.add_parser('login');login.add_argument('--finish',action='store_true')
    sub.add_parser('bots');sub.add_parser('refresh');sub.add_parser('auth-status');sub.add_parser('logout')
    sendp=sub.add_parser('send');sendp.add_argument('--task',required=True);sendp.add_argument('--bot',required=True);sendp.add_argument('--revision',required=True)
    result=sub.add_parser('result');result.add_argument('--task',required=True)
    args=p.parse_args();w=args.workspace.resolve();client=Client(w)
    if args.command=='login':out=client.auth.finish() if args.finish else {'login_url':client.auth.begin(),'next':'Complete browser sign-in, then run login --finish.'}
    elif args.command=='bots':out={'bots':client.bots()}
    elif args.command=='auth-status':client.auth.token();out={'authenticated':True}
    elif args.command=='logout':
        with client.auth.locked():client.auth.path.unlink(missing_ok=True)
        out={'local_credentials_removed':True,'remote_sessions_revoked':False}
    elif args.command=='send':out=send(w,args.task,args.bot,args.revision,client)
    elif args.command=='result':out=collect(w,args.task,client);publish(w)
    else:out=refresh_registered(w,client);publish(w)
    print(json.dumps(out,ensure_ascii=False,indent=2))

if __name__=='__main__':
    try:main()
    except (ValueError,OSError,KeyError,TypeError) as e:
        print(json.dumps({'error':str(e) if isinstance(e,ConnectionError) else type(e).__name__,'hint':'Inspect connection, task revision and permissions. Never resend an uncertain task.'}));raise SystemExit(1)
