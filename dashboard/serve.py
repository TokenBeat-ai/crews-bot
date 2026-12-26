#!/usr/bin/env python3
"""Serve only the dashboard and design on loopback; no directory listing."""
import argparse
import json
import re
import os, hashlib, secrets, tempfile
from datetime import datetime, timezone
from render_dashboard import render
from usage_snapshot import refresh_selected
from execution_records import file_bytes, digest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit, parse_qs

D = Path(__file__).resolve().parent

class Handler(BaseHTTPRequestHandler):
    def do_POST(self):
        origin = 'http://' + self.headers.get('Host', '')
        expected = 'http://127.0.0.1:' + str(self.server.server_port)
        if origin != expected or self.headers.get('Origin') != expected:
            self.send_error(403); return
        if self.headers.get('X-Dashboard-Token') != self.server.token:
            payload=json.dumps({'error':'Page session expired; reconnect before trying again','code':'stale_action_token','action_applied':False}).encode()
            self.send_response(403);self.send_header('Content-Type','application/json');self.send_header('Cache-Control','no-store');self.end_headers();self.wfile.write(payload);return
        if getattr(self.server,'plan_preview',False) and self.path not in {'/my-day','/schedules','/refresh'}:
            self.send_error(403,'Read-only Dashboard preview')
            return
        if self.path not in {'/my-day','/schedules', '/agents', '/skills', '/materials', '/refresh', '/bulk-tasks', '/task-action', '/reply', '/review', '/chat-link', '/workspace-status', '/workspace-submit', '/workspace-sessions', '/workspace-control', '/workspace-stream','/master-state','/master-message','/master-confirm'} or not self.server.tasks_path or not self.server.workflows_path:
            self.send_error(400, 'Explicit tasks and workflows configuration required'); return
        lock = self.server.tasks_path.with_suffix('.dashboard.lock')
        acquired = False
        body={}
        ownership = None
        try:
            length = int(self.headers.get('Content-Length','0'))
            if length < 0 or length > (3*1024*1024 if self.path in {'/my-day','/review','/materials','/bulk-tasks'} else 32768 if self.path in {'/workspace-submit','/reply','/master-message'} else 120000 if self.path=='/skills' else 10000): raise ValueError('Request too large')
            body = json.loads(self.rfile.read(length) or '{}')
            if self.path == '/my-day':
                from my_day import store
                path = self.server.dashboard_path
                tasks = json.loads(self.server.tasks_path.read_text())['tasks']
                result = store(path.with_suffix('.myday.sqlite'), body, tasks)
                self.send_response(200)
                self.send_header('Content-Type', 'application/json')
                self.send_header('Cache-Control', 'no-store')
                self.end_headers()
                self.wfile.write(json.dumps(result).encode())
                return
            if self.path == '/refresh' and getattr(self.server,'plan_preview',False):
                # Only regenerate the isolated snapshot. Never trigger native sync or dispatch.
                render(self.server.tasks_path, self.server.workflows_path, self.server.dashboard_path)
                self.send_response(200)
                self.send_header('Content-Type','application/json')
                self.end_headers()
                self.wfile.write(b'{"ok":true}')
                return
            if self.path == '/schedules':
                service = getattr(self.server, 'schedules', None)
                if not service or body.get('op') == 'tick':
                    raise ValueError('Schedule service unavailable')
                from schedules import work_plan
                result = work_plan(service,body)
                self.send_response(200)
                self.send_header('Content-Type','application/json')
                self.send_header('Cache-Control','no-store')
                self.end_headers()
                self.wfile.write(json.dumps(result).encode())
                return
            if self.path == '/agents':
                from agent_directory import inventory
                if not isinstance(body,dict) or set(body)!={'group'}: raise ValueError('Expected agent group')
                result=inventory(self.server.tasks_path.parent,body['group'])
                self.send_response(200);self.send_header('Content-Type','application/json');self.send_header('Cache-Control','no-store');self.end_headers()
                self.wfile.write(json.dumps(result).encode());return
            if self.path == '/skills':
                from business_skills import action
                result=action(self.server.tasks_path.parent,body)
                if body.get('action')=='save': render(self.server.tasks_path,self.server.workflows_path,self.server.dashboard_path)
                self.send_response(200);self.send_header('Content-Type','application/json');self.end_headers();self.wfile.write(json.dumps(result,ensure_ascii=False).encode());return
            if self.path == '/materials':
                from project_materials import action
                result = action(self.server.tasks_path.parent, body)
                self.send_response(200); self.send_header('Content-Type','application/json'); self.send_header('Cache-Control','no-store'); self.end_headers(); self.wfile.write(json.dumps(result).encode()); return
            if self.path in {'/master-state','/master-message','/master-confirm'}:
                if not getattr(self.server,'independent_workspace',False):raise ValueError('Coordinator is not enabled')
                from master_chat import view,submit as master_submit,confirm
                workspace=self.server.tasks_path.parent;mock=getattr(self.server,'workspace_runtime','codex')=='mock'
                result=view(workspace) if self.path=='/master-state' else master_submit(workspace,body,mock) if self.path=='/master-message' else confirm(workspace,body,mock)
                if self.path=='/master-confirm' and self.server.worker:self.server.worker.wake.set()
                self.send_response(200);self.send_header('Content-Type','application/json');self.end_headers();self.wfile.write(json.dumps(result).encode());return
            if self.path in {'/workspace-status','/workspace-submit','/workspace-sessions','/workspace-control','/workspace-stream'}:
                if not getattr(self.server,'independent_workspace',False):raise ValueError('Independent workspace is not enabled')
                from workspace_entry import status, submit
                workspace=self.server.tasks_path.parent
                mock=getattr(self.server,'workspace_runtime','codex')=='mock'
                if self.path=='/workspace-stream':
                    self.stream_workspace(workspace,body);return
                if self.path=='/workspace-sessions':
                    from interactive_state import list_sessions
                    result=list_sessions(workspace)
                elif self.path=='/workspace-control':
                    from interactive_state import control
                    result=control(workspace,body)
                elif self.path=='/workspace-status':result=status(workspace,mock=mock)
                else:result=submit(workspace,body,mock=mock)
                if self.path=='/workspace-submit':
                    render(self.server.tasks_path,self.server.workflows_path,self.server.dashboard_path)
                    if self.server.worker:self.server.worker.wake.set()
                self.send_response(200);self.send_header('Content-Type','application/json');self.end_headers();self.wfile.write(json.dumps(result).encode());return
            if self.path == '/bulk-tasks':
                from bulk_tasks import apply_selection
                try:
                    result = apply_selection(self.server.tasks_path, body)
                except ValueError:
                    # Supply a fresh snapshot for explicit reconfirmation after conflicts.
                    render(self.server.tasks_path, self.server.workflows_path, self.server.dashboard_path)
                    raise
                try:
                    render(self.server.tasks_path, self.server.workflows_path, self.server.dashboard_path)
                except Exception:
                    result['refresh_error'] = True
                self.send_response(200)
                self.send_header('Content-Type', 'application/json')
                self.end_headers()
                self.wfile.write(json.dumps(result).encode())
                return
            if self.path=='/review':
                if (getattr(self.server,'independent_workspace',False) or getattr(self.server,'workspace_runtime','codex')=='mock') and body.get('action') in {'request_review','policy'}:raise ValueError('Background model review has no confirmed subscription route in this client; use human review')
                from task_review import action
                result=action(self.server.tasks_path.parent,body)
                worker=getattr(self.server,'worker',None)
                if worker:worker.wake.set()
                render(self.server.tasks_path,self.server.workflows_path,self.server.dashboard_path)
                self.send_response(200);self.send_header('Content-Type','application/json');self.end_headers();self.wfile.write(json.dumps(result).encode());return
            if self.path=='/chat-link':
                from execution_records import mutate
                revision=body.pop('revision',None)
                result=mutate(self.server.tasks_path,revision,'relationships',body)
                render(self.server.tasks_path,self.server.workflows_path,self.server.dashboard_path)
                self.send_response(200);self.send_header('Content-Type','application/json');self.end_headers();self.wfile.write(json.dumps(result).encode());return
            if self.path=='/reply':
                from sync_state import submit
                result=submit(self.server.tasks_path.parent,body)
                worker=getattr(self.server,'worker',None)
                if worker:worker.wake.set()
                render(self.server.tasks_path,self.server.workflows_path,self.server.dashboard_path)
                self.send_response(200);self.send_header('Content-Type','application/json');self.end_headers();self.wfile.write(json.dumps(result).encode());return
            grok_result={'enabled':False,'results':[]}
            claude_result={'enabled':False,'results':[]}
            if self.path=='/refresh' and getattr(self.server,'worker',None):
                self.server.worker.tick(force=True,dispatch=False)
            if self.path=='/refresh' and not getattr(self.server,'worker',None):
                from grok_cli import refresh_registered
                grok_result=refresh_registered(self.server.tasks_path.parent)
                from claude_cli import refresh_registered as refresh_claude
                claude_result=refresh_claude(self.server.tasks_path.parent)
            if self.path == '/task-action':
                from coordinator_entry import writer
                pending_ownership = writer(self.server.tasks_path.parent)
                pending_ownership.__enter__()
                ownership = pending_ownership
            fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY); os.close(fd); acquired = True
            source = self.server.tasks_path
            raw = source.read_bytes(); data = json.loads(raw)
            if self.path == '/task-action':
                if body.get('revision') != hashlib.sha256(raw).hexdigest(): raise ValueError('Task records changed. Refresh the dashboard first.')
                matches = [t for t in data['tasks'] if t['id'] == body.get('id')]
                if len(matches) != 1: raise ValueError('Task not uniquely found')
                task = matches[0]; action = body.get('action')
                now = datetime.now(timezone.utc).isoformat()
                if action == 'remove':
                    if task.get('execution'):
                        data.setdefault('archived_tasks', []).append(task)
                    data['tasks'] = [t for t in data['tasks'] if t['id'] != task['id']]
                else:
                    raise ValueError('Your agent verifies and records completion. The dashboard only supports removing tasks from view.')
                data['updated_at'] = now
            usage_result={'enabled':False,'updated':0,'failed':0}
            allowlist=getattr(self.server,'usage_allowlist',None)
            if self.path=='/refresh' and allowlist:
                usage_result=refresh_selected(source.parent,allowlist,tasks_path=source)
            with tempfile.TemporaryDirectory(dir=source.parent) as temp:
                staged = Path(temp)/'tasks.json'; staged.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n')
                page = Path(temp)/'dashboard.html'
                render(staged if self.path=='/task-action' else source,self.server.workflows_path,page, workspace_path=source.parent)
                if source.read_bytes() != raw: raise ValueError('Another writer changed the task. Refresh and try again.')
                if self.path=='/task-action':
                    source.with_suffix('.dashboard-backup.json').write_bytes(raw)
                    os.replace(staged,source)
                os.replace(page,self.server.dashboard_path)
            self.server.dashboard_path.with_suffix('.error.json').unlink(missing_ok=True)
            self.send_response(200); self.send_header('Content-Type','application/json'); self.end_headers(); self.wfile.write(json.dumps({'ok':True,'usage':usage_result,'grok':grok_result,'claude':claude_result}).encode())
        except Exception as e:
            error={'error':str(e)}
            if self.path=='/workspace-submit':
                try:
                    import uuid
                    tid='local-'+str(uuid.UUID(body.get('request_id','')))
                    saved=json.loads(self.server.tasks_path.read_text())
                    error['reserved']=any(t['id']==tid for t in saved['tasks']+saved.get('archived_tasks',[]))
                except Exception:error['reserved']=None
            self.send_response(409); self.send_header('Content-Type','application/json'); self.end_headers(); self.wfile.write(json.dumps(error,ensure_ascii=False).encode())
        finally:
            if acquired: lock.unlink(missing_ok=True)
            if ownership: ownership.__exit__(None, None, None)

    def stream_workspace(self,workspace,body):
        import time
        from interactive_state import locate, load, public, TERMINAL
        if set(body)!={'task_id','attempt_id','after'}:raise ValueError('Invalid stream request')
        after=body['after']
        if not isinstance(after,int) or after<0:raise ValueError('Invalid stream cursor')
        _,_,directory=locate(workspace,body['task_id'],body['attempt_id'])
        self.send_response(200);self.send_header('Content-Type','text/event-stream');self.send_header('Cache-Control','no-store');self.send_header('X-Accel-Buffering','no');self.send_header('Connection','close');self.end_headers()
        self.close_connection=True;end=time.monotonic()+10
        try:
            first=True
            while time.monotonic()<end:
                _,_,current=locate(workspace,body['task_id'],body['attempt_id'])
                if current!=directory:break
                s=load(directory)
                # A full snapshot on reconnect makes old/compacted cursors safe.
                if first:
                    payload={'type':'snapshot','snapshot':public(s)};after=s['seq'];first=False
                    self.wfile.write(('data: '+json.dumps(payload)+'\n\n').encode());self.wfile.flush()
                else:
                    for e in s['events']:
                        if e['seq']>after:
                            self.wfile.write(('data: '+json.dumps(e)+'\n\n').encode());after=e['seq']
                    self.wfile.flush()
                if s['status'] in TERMINAL:break
                time.sleep(.1)
        except (BrokenPipeError,ConnectionResetError,OSError,ValueError):pass

    def do_GET(self):
        if self.headers.get('Host')!='127.0.0.1:'+str(self.server.server_port):
            self.send_error(403);return
        route = urlsplit(self.path).path
        if route == '/action-session':
            expected='http://127.0.0.1:'+str(self.server.server_port)
            if self.headers.get('X-Crews-Session')!='refresh' or self.headers.get('Origin',expected)!=expected or self.headers.get('Sec-Fetch-Site','same-origin') not in {'same-origin','none'}:
                self.send_error(403);return
            payload=json.dumps({'token':self.server.token}).encode()
            self.send_response(200);self.send_header('Content-Type','application/json');self.send_header('Cache-Control','no-store');self.end_headers();self.wfile.write(payload);return
        if route == '/runtime-info':
            workspace=self.server.tasks_path.parent.resolve() if self.server.tasks_path else None
            payload=json.dumps(dict(application='crews-bot',protocol=1,workspace_id=hashlib.sha256(str(workspace).encode()).hexdigest() if workspace else None,chat=bool(getattr(self.server,'independent_workspace',False)),runtime=getattr(self.server,'workspace_runtime','codex'))).encode()
            self.send_response(200);self.send_header('Content-Type','application/json');self.send_header('Cache-Control','no-store');self.end_headers();self.wfile.write(payload);return
        if route == '/project-material':
            try:
                from project_materials import open_material
                query = parse_qs(urlsplit(self.path).query)
                name = query.get('file',[''])[0]
                payload = open_material(self.server.tasks_path.parent, query.get('project',[''])[0], name)
                self.send_response(200)
                self.send_header('Content-Type', 'text/plain; charset=utf-8' if Path(name).suffix.lower() in {'.md','.txt','.csv','.json'} else 'application/octet-stream')
                self.send_header('X-Content-Type-Options','nosniff'); self.send_header('Cache-Control','no-store')
                self.send_header('Content-Security-Policy',"default-src 'none'; sandbox")
                self.end_headers(); self.wfile.write(payload)
            except (OSError, ValueError, KeyError): self.send_error(404, 'Material missing, unreadable or outside the selected scope')
            return
        if route == '/artifact':
            try:
                content = self.server.dashboard_path.read_text()
                data = json.loads(re.search(r'<script type="application/json" id="data">(.*?)</script>', content, re.S).group(1))
                task_id = parse_qs(urlsplit(self.path).query).get('id', [''])[0]
                task = next(t for t in data['tasks'] if t['id'] == task_id)
                if task.get('execution_view') and parse_qs(urlsplit(self.path).query).get('delivery')!=['submitted']:
                    index = int(parse_qs(urlsplit(self.path).query).get('index', ['0'])[0])
                    if index < 0: raise ValueError('Invalid artifact')
                    requested_attempt = parse_qs(urlsplit(self.path).query).get('attempt', [None])[0]
                    manifests = task['execution_view']['artifacts']
                    if requested_attempt and requested_attempt != task['execution_view']['attempts'][-1]['id']:
                        manifests = next(x['artifacts'] for x in task['execution_view'].get('artifact_history', []) if x['attempt_id'] == requested_attempt)
                    manifest = manifests[index]
                    payload = file_bytes(self.server.tasks_path.parent, manifest['path'])
                    if digest(payload) != manifest['sha256']: raise ValueError('Artifact changed')
                    self.send_response(200)
                    self.send_header('Content-Type', 'application/octet-stream')
                    self.send_header('Content-Disposition', 'attachment; filename="'+Path(manifest['path']).name+'"')
                    self.send_header('X-Content-Type-Options', 'nosniff')
                    self.end_headers(); self.wfile.write(payload); return
                if task.get('review_view',{}).get('artifacts') or (parse_qs(urlsplit(self.path).query).get('delivery')==['submitted'] and parse_qs(urlsplit(self.path).query).get('attempt')):
                    v=task['review_view']; manifests=v['artifacts']
                    requested=parse_qs(urlsplit(self.path).query).get('attempt',[None])[0]
                    if requested:manifests=next(x['artifacts'] for x in v['history'] if x['attempt']==requested)
                    index=int(parse_qs(urlsplit(self.path).query).get('index',['0'])[0])
                    if index<0:raise ValueError('Invalid artifact')
                    m=manifests[index];payload=file_bytes(self.server.tasks_path.parent,m['path'])
                    if digest(payload)!=m['sha256']:raise ValueError('Artifact changed')
                    self.send_response(200);self.send_header('Content-Type','application/octet-stream');self.send_header('Content-Disposition','attachment; filename="result'+Path(m['path']).suffix+'"');self.send_header('X-Content-Type-Options','nosniff');self.end_headers();self.wfile.write(payload);return
                path = Path(task['artifact'])
                if not path.is_absolute(): path = self.server.dashboard_path.parent / path
                if path.suffix.lower() not in {'.md', '.txt'}: raise ValueError('unsupported preview')
                payload = path.read_bytes()
                self.send_response(200)
                self.send_header('Content-Type', 'text/plain; charset=utf-8')
                self.send_header('X-Content-Type-Options', 'nosniff')
                self.end_headers()
                self.wfile.write(payload)
            except Exception:
                self.send_error(404, 'Artifact not available for text preview')
            return
        if route in {'/snapshot-status','/snapshot'}:
            try:
                page = self.server.dashboard_path
                error_file = page.with_suffix('.error.json')
                error = json.loads(error_file.read_text())['error'] if error_file.exists() else getattr(getattr(self.server,'worker',None),'error',None)
                content = page.read_text()
                data = json.loads(re.search(r'<script type="application/json" id="data">(.*?)</script>', content, re.S).group(1))
                payload = json.dumps(data if route=='/snapshot' else {'revision': data['snapshot_revision'], 'error': error}).encode()
                self.send_response(200)
                self.send_header('Content-Type', 'application/json')
                self.send_header('Cache-Control', 'no-store')
                self.end_headers()
                self.wfile.write(payload)
            except Exception:
                self.send_error(503, 'Snapshot unavailable')
            return
        if route not in {'/', '/dashboard.html', '/design', '/conversation'}:
            self.send_error(404)
            return
        path = D / 'guide.md' if route == '/design' else self.server.dashboard_path
        if not path.is_file():
            self.send_error(503, 'Run render_dashboard.py first')
            return
        content = path.read_bytes()
        if route != '/design':
            if getattr(self.server, 'schedules', None) and route != '/conversation':
                if getattr(self.server,'plan_preview',False):
                    content += b'<script>window.schedulePreview=true</script>'
                content += b'<script>' + (D/'schedules.js').read_bytes() + b'</script>'
            content = content.replace(b'__ACTION_TOKEN__', self.server.token.encode())
            if route=='/conversation':
                if not getattr(self.server,'independent_workspace',False):
                    self.send_error(404);return
                styles=b''.join(re.findall(rb'<style[^>]*>.*?</style>',content,re.S))
                content=b'<!doctype html><html><head><meta charset="utf-8"><title>Crews Bot - Codex</title>'+styles+b'</head><body><main><a href="/dashboard.html">Back to Dashboard</a></main></body></html>'
                content+=b'<script>'+ (D/'master_ui.js').read_bytes().replace(b'__ACTION_TOKEN__',self.server.token.encode()).replace(b'__WORKSPACE_MODE__',getattr(self.server,'workspace_runtime','codex').encode())+b'</script>'
        if route != '/design':
            session_script=b'<script>'+(D/'action_session.js').read_bytes()+b'</script>'
            if b'</head>' in content: content=content.replace(b'</head>',session_script+b'</head>',1)
            else: content=content.replace(b'<script',session_script+b'<script',1)
        self.send_response(200)
        self.send_header('Content-Type', ('text/plain' if route == '/design' else 'text/html') + '; charset=utf-8')
        self.send_header('Cache-Control', 'no-store')
        self.send_header('Content-Length', str(len(content)))
        self.end_headers()
        self.wfile.write(content)

if __name__ == '__main__':
    from coordinator_entry import service_process
    service_process()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--workspace-runtime',choices=['codex','mock'],default='codex',help='Explicit isolated local protocol mock or real Codex; never selected by browser input')
    parser.add_argument('--independent-workspace',action='store_true',help='Enable explicit subscription-only managed task entry')
    parser.add_argument('--no-auto-sync',action='store_true',help='Disable background native observation and queued dispatch for rollback')
    parser.add_argument('--plan-preview',action='store_true',help='Isolate Schedule data and block task mutations')
    parser.add_argument('--schedules-db', type=Path, help='Enable local Schedules with a read-only Codex SQLite source')
    parser.add_argument('--port', type=int, default=18761)
    parser.add_argument('--dashboard', type=Path, default=D / 'dashboard.html')
    parser.add_argument('--tasks', type=Path)
    parser.add_argument('--workflows', type=Path)
    parser.add_argument('--usage-allowlist',type=Path,help='Explicit approved Chat configuration for collection on Refresh dashboard')
    args = parser.parse_args()
    settings=args.tasks.resolve().parent/'.desktop-service.json' if args.tasks else None
    if args.plan_preview:
        args.no_auto_sync=True
        args.independent_workspace=False
    if not args.plan_preview and not args.independent_workspace and settings and settings.exists():
        saved=json.loads(settings.read_text())
        if saved.get('schema')!=1 or saved.get('runtime') not in {'codex','mock'}:raise ValueError('Unsupported desktop service configuration')
        if saved.get('chat') is True:
            args.independent_workspace=True;args.workspace_runtime=saved['runtime']
    server = ThreadingHTTPServer(('127.0.0.1', args.port), Handler)
    server.token = secrets.token_urlsafe(32)
    server.independent_workspace=args.independent_workspace
    server.workspace_runtime=args.workspace_runtime
    server.daemon_threads=True
    server.tasks_path = args.tasks.resolve() if args.tasks else None
    server.workflows_path = args.workflows.resolve() if args.workflows else None
    server.dashboard_path = args.dashboard.resolve()
    server.usage_allowlist = args.usage_allowlist.resolve() if args.usage_allowlist else None
    if server.tasks_path and server.workflows_path and not server.dashboard_path.is_file():
        render(server.tasks_path, server.workflows_path, server.dashboard_path)
    if args.independent_workspace and server.tasks_path:
        marker=server.tasks_path.parent/'.workspace-runtime.json'
        mode={'runtime':args.workspace_runtime}
        if marker.exists() and json.loads(marker.read_text())!=mode:raise ValueError('Runtime mode differs from this workspace; use a separate workspace')
        existing=json.loads(server.tasks_path.read_text()).get('tasks',[])
        for task in existing:
            routes=[a.get('codex',{}).get('subscription_route',{}).get('mode') for a in task.get('execution',{}).get('attempts',[])]
            if args.workspace_runtime=='mock' and (not routes or any(r!='mock' for r in routes)):raise ValueError('Mock mode requires an isolated mock-only workspace')
            if args.workspace_runtime=='codex' and 'mock' in routes:raise ValueError('Mock records cannot be used in the real runtime workspace')
        if not marker.exists():
            with marker.open('x') as f:json.dump(mode,f)
    server.plan_preview=args.plan_preview
    server.schedules = None
    if args.schedules_db:
        if not server.tasks_path or not server.workflows_path:
            parser.error('Schedules requires tasks and workflows')
        from schedules import Scheduler
        server.schedules = Scheduler(server.tasks_path, args.schedules_db, server.server_port)
        if args.plan_preview:
            server.schedules.path = server.dashboard_path.with_suffix('.schedules.sqlite')
    server.worker=None
    if server.tasks_path and server.workflows_path and not args.no_auto_sync:
        from sync_worker import Worker
        server.worker=Worker(server.tasks_path.parent, usage_allowlist=server.usage_allowlist, publish=lambda:render(server.tasks_path,server.workflows_path,server.dashboard_path))
        server.worker.start()
    print(f'Open http://127.0.0.1:{args.port}/dashboard.html', flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        if server.schedules:server.schedules.stop.set()
        if server.worker:server.worker.close()
        server.server_close()
