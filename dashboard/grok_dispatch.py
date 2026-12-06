#!/usr/bin/env python3
"""Direct Grok Routine submission. No retries, polling, raw-response logs or model calls.
serve loads existing credentials into memory only; send submits a registered task
once and publishes the existing Dashboard. A persisted reservation prevents replay.
"""
import argparse
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import http.client
import ipaddress
import json
import os
from pathlib import Path
import secrets
import socket
import ssl
import tempfile
import threading
import time
from urllib.parse import parse_qs, urlsplit
from execution_records import active, canonical, clean, digest, identity, now, project

@contextmanager
def records(path,revision=None):
    from coordinator_entry import writer
    with writer(Path(path).resolve().parent):
        with _records(path, revision) as data:
            yield data

@contextmanager
def _records(path,revision=None):
    path=Path(path).resolve();lock=path.with_suffix('.dashboard.lock')
    fd=os.open(lock,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600);os.close(fd)
    try:
        raw=path.read_bytes()
        if revision is not None and digest(raw)!=revision:raise ValueError('revision_conflict')
        data=json.loads(raw);yield data
        if path.read_bytes()!=raw:raise ValueError('concurrent_writer')
        # Keep bytes, timestamps and the last real backup intact on observation-only ticks.
        if data==json.loads(raw):return
        data['updated_at']=now();new=json.dumps(data,ensure_ascii=False,indent=2).encode()+b'\n'
        with tempfile.NamedTemporaryFile(dir=path.parent,delete=False) as f:
            f.write(new);f.flush();os.fsync(f.fileno());tmp=Path(f.name)
        try:
            path.with_suffix('.dashboard-backup.json').write_bytes(raw)
            if path.read_bytes()!=raw:raise ValueError('concurrent_writer')
            os.replace(tmp,path)
            d=os.open(path.parent,os.O_RDONLY|os.O_DIRECTORY)
            try:os.fsync(d)
            finally:os.close(d)
        finally:tmp.unlink(missing_ok=True)
    finally:lock.unlink(missing_ok=True)

def find(data,tid):
    ts=[t for t in data['tasks'] if t['id']==tid]
    if len(ts)!=1:raise ValueError('task_not_found')
    return ts[0]

def envelope(task):
    a=active(task)
    if a['provider']!='grok_bot':raise ValueError('wrong_provider')
    fields={k:clean(a['handoff'][k]) for k in ('goal','input_version','acceptance','authorization','output_instructions','method')}
    return dict(schema_version=1,task_id=identity(task['id']),attempt_id=identity(a['id']),dispatch_id=identity(a['dispatch_id']),agent_id=identity(a['agent_id']),provider='grok_bot',operation='draft',authorization_version=a['authorization_version'],handoff=fields)

def attach_result_delivery(body, workspace):
    """Only coordinator-configured delivery; never accept endpoints from receipts."""
    path=Path(workspace)/'.grok-result-session.json'
    if not path.exists():return body
    if path.is_symlink() or path.stat().st_mode & 0o077:raise ValueError('unsafe_result_session')
    session=json.loads(path.read_bytes())
    if session.get('binding')!={k:body[k] for k in ('task_id','attempt_id','dispatch_id','agent_id','provider')}:
        raise ValueError('result_session_wrong_task')
    if session.get('expires_at',0)<=time.time():raise ValueError('result_session_expired')
    os.kill(session['pid'],0)
    url=session.get('public_url');u=urlsplit(url or '')
    if u.scheme!='https' or not u.hostname or u.username or u.password or u.query or u.fragment or u.port not in (None,443) or u.path!='/result':
        raise ValueError('result_endpoint_not_configured')
    return dict(body,result_delivery={'url':url,'authorization':'Bearer '+session['token'],
        'protocol':'crews-result-v1','instruction':'POST receipt and base64 file bytes to this exact URL after execution; do not follow redirects. Return means reported_complete, never accepted. Do not log the authorization value.'})

def endpoint_check(endpoint,host):
    if not isinstance(endpoint,str) or len(endpoint)>4096 or any(ord(c)<33 for c in endpoint):raise ValueError('invalid_endpoint')
    u=urlsplit(endpoint)
    if (u.scheme!='https' or u.hostname!=host or u.port not in (None,443) or u.username or u.password or u.fragment or not u.path.startswith('/') or not any(host==s or host.endswith('.'+s) for s in ('cursor.sh','cursor.com','x.ai','grok.com'))):raise ValueError('unapproved_vendor_endpoint')
    return u

def public_address(host,public_dns=False):
    addresses=[]
    try:addresses=list(dict.fromkeys(x[4][0] for x in socket.getaddrinfo(host,443,type=socket.SOCK_STREAM)))
    except OSError:pass
    if addresses and all(ipaddress.ip_address(a).is_global for a in addresses):return addresses[0]
    if not public_dns:raise ValueError('nonpublic_dns_resolution')
    c=http.client.HTTPSConnection('dns.google',timeout=8,context=ssl.create_default_context())
    try:
        c.request('GET','/resolve?name='+host+'&type=A',headers={'Accept':'application/dns-json'})
        response=c.getresponse();raw=response.read(16385)
        if response.status!=200 or len(raw)>16384:raise ValueError('dns_failed')
        data=json.loads(raw)
        if data.get('Status')!=0:raise ValueError('dns_failed')
        addresses=[r['data'] for r in data.get('Answer',[]) if r.get('type')==1]
        if not addresses or not all(ipaddress.ip_address(a).is_global for a in addresses):raise ValueError('nonpublic_dns_resolution')
        return addresses[0]
    finally:c.close()

def post_once(endpoint,key,body,host,public_dns=False,timeout=15):
    u=endpoint_check(endpoint,host);address=public_address(host,public_dns)
    class Pinned(http.client.HTTPSConnection):
        def connect(self):
            raw=socket.create_connection((address,443),self.timeout)
            try:self.sock=self._context.wrap_socket(raw,server_hostname=self.host)
            except BaseException:raw.close();raise
    conn=Pinned(host,443,timeout=timeout,context=ssl.create_default_context())
    try:
        conn.request('POST',u.path+('?' + u.query if u.query else ''),canonical(body),{'Content-Type':'application/json','Authorization':'Bearer '+key})
        response=conn.getresponse();status=response.status;raw=response.read(8193)
        outcome='submitted' if status==200 and len(raw)<=8192 else 'rejected' if status in (400,401,403,404) else 'delivery_unknown'
        return {'outcome':outcome,'http_status':status,'response_size':len(raw),'response_sha256':digest(raw),'observed_at':now()}
    finally:conn.close()

class Dispatcher:
    def __init__(self,tasks,workflows,output,connection_id,agent_id,allowed_tasks,approved_host,session_id=None,public_dns=False):
        self.tasks=Path(tasks).resolve();self.workflows=Path(workflows).resolve();self.output=Path(output).resolve()
        self.connection_id=identity(connection_id);self.agent_id=identity(agent_id);self.allowed_tasks=set(map(identity,allowed_tasks));self.host=approved_host
        self.session_id=identity(session_id) if session_id else None;self.public_dns=public_dns
        self.endpoint=None;self.key=None;self.started=time.monotonic();self.mutex=threading.Lock()
    def load(self,endpoint,key):
        endpoint_check(endpoint,self.host)
        if not isinstance(key,str) or not key or len(key)>4096 or any(ord(c)<33 or ord(c)>126 for c in key):raise ValueError('invalid_key')
        if self.endpoint is not None:raise ValueError('session_already_loaded')
        self.endpoint=endpoint;self.key=key
    def publish(self):
        from render_dashboard import render
        lock=self.tasks.with_suffix('.dashboard.lock');fd=os.open(lock,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600);os.close(fd)
        try:render(self.tasks,self.workflows,self.output,workspace_path=self.tasks.parent)
        finally:lock.unlink(missing_ok=True)
    def send(self,tid,revision,transport=None):
        identity(tid)
        if tid not in self.allowed_tasks:raise ValueError('task_not_authorized_for_connection')
        if not self.endpoint or not self.key or time.monotonic()-self.started>7200:raise ValueError('credential_session_unavailable')
        with self.mutex:
            endpoint_hash=digest(self.endpoint.encode())
            with records(self.tasks,revision) as data:
                task=find(data,tid);a=active(task);body=envelope(task)
                if a['agent_id']!=self.agent_id:raise ValueError('wrong_executor')
                prior=a.get('transport')
                if prior:
                    if prior['payload_sha256']!=digest(canonical(body)) or prior['endpoint_sha256']!=endpoint_hash:raise ValueError('dispatch_payload_or_target_changed')
                    return {'result':'already_attempted','network_attempted':False,'outcome':prior['outcome']}
                delivery_body=attach_result_delivery(body,self.tasks.parent)
                if a['phase']!='prepared':raise ValueError('not_prepared')
                if self.session_id:
                    for other in data['tasks']:
                        if other['id']!=tid and 'execution'in other:
                            old=active(other)
                            if old['provider']=='grok_bot' and old['remote_session']['id']==self.session_id and old['phase']!='accepted':raise ValueError('session_has_unresolved_dispatch')
                    existing=a['remote_session']['id']
                    if existing and existing!=self.session_id:raise ValueError('session_mismatch')
                    a['remote_session']['id']=self.session_id
                a['transport']={'connection_id':self.connection_id,'mode':'webhook','outcome':'delivery_unknown','payload_sha256':digest(canonical(body)),'endpoint_sha256':endpoint_hash,'reserved_at':now(),'dispatch_id':a['dispatch_id'],'http_status':None}
                a['phase']='sending';a['capabilities']['dispatch']={'mode':'native','checked_at':now(),'evidence':'Configured Routine Webhook; business execution requires separate evidence'};project(task)
                from task_review import start_work
                start_work(task,'Authorized Grok dispatch',actor='Grok adapter')
            try:self.publish()
            except (OSError,ValueError,AssertionError):pass
            try:result=(transport or post_once)(self.endpoint,self.key,delivery_body,self.host,self.public_dns)
            except (OSError,ValueError,http.client.HTTPException):result={'outcome':'delivery_unknown','http_status':None,'observed_at':now()}
            saved=False
            for _ in range(30):
                try:
                    with records(self.tasks) as data:
                        task=next((t for t in data['tasks']+data.get('archived_tasks',[]) if t['id']==tid),None)
                        if not task:raise ValueError('task_removed_outside_protocol')
                        old=next(x for x in task['execution']['attempts'] if x['dispatch_id']==body['dispatch_id']);old['transport'].update(result)
                        if active(task) is old and old['phase']=='sending':
                            old['phase']={'submitted':'sent','rejected':'blocked','delivery_unknown':'unknown'}[result['outcome']]
                            old['observation']={'source':'routine_webhook_response','observed_at':result['observed_at'],'received_at':now()};project(task)
                    saved=True;break
                except FileExistsError:time.sleep(.1)
            published=False
            if saved:
                try:self.publish();published=True
                except (OSError,ValueError,AssertionError):pass
            return dict(result,network_attempted=True,record_saved=saved,dashboard_published=published)
    def clear(self):self.endpoint=None;self.key=None

def serve(args):
    ws=args.workspace.resolve();session=ws/'.grok-dispatch-session.json'
    if session.exists():raise ValueError('session_file_exists_check_existing_process')
    dispatcher=Dispatcher(ws/'tasks.json',ws/'workflows.json',ws/'dashboard.html',args.connection,args.agent,args.allow_task,args.approved_host,args.session_id,args.public_dns)
    token=secrets.token_urlsafe(32)
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*args):pass
        def reply(self,status,value,html_page=False):
            raw=value.encode() if html_page else json.dumps(value).encode();self.send_response(status)
            for k,v in {'Content-Type':'text/html; charset=utf-8' if html_page else 'application/json','Content-Length':str(len(raw)),'Cache-Control':'no-store','Referrer-Policy':'same-origin','Content-Security-Policy':"default-src 'none'; style-src 'unsafe-inline'; form-action 'self'; frame-ancestors 'none'"}.items():self.send_header(k,v)
            self.end_headers();self.wfile.write(raw)
        def host_ok(self):return self.headers.get('Host')=='127.0.0.1:'+str(self.server.server_port)
        def do_GET(self):
            if not self.host_ok() or self.path!='/setup/'+token:self.reply(404,{'error':'not_found'});return
            self.reply(200,'<!doctype html><title>Crews Bot Grok connection</title><style>body{font:16px system-ui;max-width:680px;margin:48px auto}input{display:block;width:100%;padding:12px;margin:12px 0}button{padding:12px}</style><h1>Existing Grok Routine connection</h1><p>Load an existing Routine URL and key into this process only. Nothing is sent by this form. No secret is saved to disk. Session expires after two hours or process exit.</p><form method="post"><label>Webhook URL<input type="password" name="endpoint" autocomplete="off" required></label><label>Webhook key<input type="password" name="key" autocomplete="off" required></label><button>Load connection without sending</button></form>',True)
        def do_POST(self):
            if not self.host_ok():self.reply(403,{'error':'host_rejected'});return
            n=int(self.headers.get('Content-Length','0'))
            if not 0<n<16384:self.reply(413,{'error':'input_limit'});return
            setup=self.path=='/setup/'+token
            if setup:
                if self.headers.get('Origin')!='http://127.0.0.1:'+str(self.server.server_port):self.reply(403,{'error':'origin_rejected'});return
            elif self.path!='/send' or self.headers.get('X-Crews-Session')!=token:self.reply(403,{'error':'unauthorized'});return
            try:
                raw=self.rfile.read(n)
                if setup:
                    data=parse_qs(raw.decode());dispatcher.load(data['endpoint'][0].strip(),data['key'][0].strip());data.clear()
                    self.reply(200,'<!doctype html><title>Connection ready</title><h1>Connection ready</h1><p>No task sent. The Codex coordinator can now submit the authorized sample through the local CLI. Credentials stay in this process only.</p>',True)
                else:
                    data=json.loads(raw)
                    if set(data)!={'task_id','revision'}:raise ValueError('invalid_command')
                    self.reply(200,dispatcher.send(data['task_id'],data['revision']))
            except Exception as exc:
                codes={'invalid_endpoint','unapproved_vendor_endpoint','invalid_key','session_already_loaded'}
                code=str(exc) if setup and isinstance(exc,ValueError) and str(exc) in codes else 'operation_refused_or_uncertain'
                diagnostic={'error':code,'next':'Inspect saved records. Do not resend an uncertain dispatch.'}
                if setup and code=='unapproved_vendor_endpoint':
                    host=urlsplit(data.get('endpoint',[''])[0]).hostname
                    if host and any(host==x or host.endswith('.'+x) for x in ('cursor.sh','cursor.com','x.ai','grok.com')):diagnostic['observed_vendor_host']=host
                self.reply(409,diagnostic)
    server=ThreadingHTTPServer(('127.0.0.1',0),Handler)
    record={'port':server.server_port,'token':token,'pid':os.getpid(),'connection_id':args.connection,'created_at':now()}
    fd=os.open(session,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600)
    with os.fdopen(fd,'w') as f:json.dump(record,f)
    print('SETUP_URL=http://127.0.0.1:'+str(server.server_port)+'/setup/'+token,flush=True)
    print('Memory-only existing credential session; no task sent.',flush=True)
    try:server.serve_forever()
    finally:dispatcher.clear();server.server_close();session.unlink(missing_ok=True)

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--workspace',type=Path,required=True);sub=p.add_subparsers(dest='action',required=True)
    s=sub.add_parser('serve');s.add_argument('--connection',required=True);s.add_argument('--agent',required=True);s.add_argument('--allow-task',action='append',required=True);s.add_argument('--approved-host',required=True);s.add_argument('--session-id');s.add_argument('--public-dns',action='store_true')
    s=sub.add_parser('send');s.add_argument('--task',required=True);s.add_argument('--revision',required=True);a=p.parse_args()
    if a.action=='serve':serve(a);return
    session=a.workspace/'.grok-dispatch-session.json'
    if session.is_symlink() or session.stat().st_mode&0o077:raise ValueError('unsafe_session_file')
    config=json.loads(session.read_text());c=http.client.HTTPConnection('127.0.0.1',config['port'],timeout=45)
    try:
        c.request('POST','/send',json.dumps({'task_id':a.task,'revision':a.revision}),{'Content-Type':'application/json','X-Crews-Session':config['token']})
        response=c.getresponse();result=json.loads(response.read(16384));print(json.dumps(result,indent=2))
        if response.status!=200:raise SystemExit(1)
    finally:c.close()

if __name__=='__main__':
    try:main()
    except (ValueError,OSError,KeyError):raise SystemExit('Dispatch unavailable. Inspect saved records; no secrets printed; never blindly retry.')
