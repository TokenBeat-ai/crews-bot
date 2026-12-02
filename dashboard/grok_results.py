#!/usr/bin/env python3
"""Bounded result receiver. Expose only this server, never the Dashboard.

One process authorizes one existing task/attempt/dispatch. The bearer capability
expires with the process; external reports cannot accept work or grant authority.
"""
import argparse
import base64
import hmac
import json
import os
from pathlib import Path
import re
import secrets
import threading
import time
from urllib.parse import urlsplit
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from execution_records import active, canonical, digest, import_receipt, now, confined
from grok_dispatch import records, find

MAX_BODY = 3 * 1024 * 1024

class Receiver:
    def __init__(self, workspace, task_id, ttl=7200):
        self.workspace = Path(workspace).resolve()
        self.tasks = self.workspace / 'tasks.json'
        a = active(find(json.loads(self.tasks.read_bytes()), task_id))
        if a['provider'] != 'grok_bot':
            raise ValueError('wrong_provider')
        self.binding = dict(task_id=task_id, attempt_id=a['id'],
                            dispatch_id=a['dispatch_id'], agent_id=a['agent_id'], provider='grok_bot')
        self.token = secrets.token_urlsafe(32)
        self.deadline = time.monotonic() + ttl
        self.mutex = threading.Lock()

    def receive(self, token, body, expected_direct=None, direct_update=None):
        if not hmac.compare_digest(token, self.token) or time.monotonic() >= self.deadline:
            return 403, {'error': 'unauthorized_or_expired'}
        if not isinstance(body, dict) or set(body) != {'receipt', 'files'}:
            return 400, {'error': 'invalid_envelope'}
        receipt, files = body['receipt'], body['files']
        if not isinstance(receipt, dict) or any(receipt.get(k) != v for k, v in self.binding.items()):
            return 409, {'error': 'wrong_task_attempt_or_executor'}
        # Files are bytes, never paths or remote URLs. All manifests are checked
        # before creating any staging file. No remote code or commands are run.
        try:
            if not isinstance(files, list) or len(files) > 10: raise ValueError()
            manifests = receipt.get('artifacts', [])
            if len(manifests) != len(files): raise ValueError()
            staged = []
            names = set()
            total = 0
            for item, manifest in zip(files, manifests):
                if set(item) != {'name', 'base64'}: raise ValueError()
                name = item['name']
                if not isinstance(name, str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,99}', name): raise ValueError()
                if name in names or Path(name).suffix.lower() not in {'.md','.txt','.json','.csv','.pdf','.png','.jpg'}: raise ValueError()
                names.add(name)
                raw = base64.b64decode(item['base64'], validate=True)
                total += len(raw)
                if total > 2 * 1024 * 1024: raise ValueError()
                if manifest.get('name') != name or manifest.get('size') != len(raw) or manifest.get('sha256') != digest(raw): raise ValueError()
                staged.append((name, raw))
            if receipt.get('phase') == 'reported_complete' and not staged:
                return 422, {'error': 'completion_requires_artifact'}
            if receipt.get('source') != 'executor_report': raise ValueError()
        except (ValueError, TypeError, KeyError, AttributeError):
            return 400, {'error': 'invalid_artifact'}
        with self.mutex:
            with records(self.tasks) as data:
                task = find(data, self.binding['task_id'])
                a = active(task)
                if expected_direct is not None and a.get('direct') != expected_direct:
                    return 409, {'error':'observation_superseded'}
                if a['id'] != self.binding['attempt_id'] or a['dispatch_id'] != self.binding['dispatch_id']:
                    return 409, {'error': 'attempt_changed'}
                # An isolated staging root keeps rejected requests from replacing
                # existing files. import_receipt copies content-addressed bytes.
                import tempfile
                with tempfile.TemporaryDirectory(dir=self.workspace) as scratch:
                    root = Path(scratch)
                    for name, raw in staged:
                        dest = confined(root, f'inbox/{task["id"]}/{a["id"]}/{name}')
                        dest.parent.mkdir(parents=True, exist_ok=True)
                        dest.write_bytes(raw)
                    result = import_receipt(data, task, receipt, root)
                    if result['result'] == 'recorded':
                        for manifest in a['artifacts']:
                            source = confined(root, manifest['path'])
                            # Progress-only receipts preserve existing artifacts.
                            if not source.exists(): continue
                            dest = confined(self.workspace, manifest['path'])
                            dest.parent.mkdir(parents=True, exist_ok=True)
                            if dest.exists():
                                if digest(dest.read_bytes()) != manifest['sha256']: raise ValueError('stored_artifact_changed')
                            else:
                                with dest.open('xb') as f:
                                    f.write(source.read_bytes()); f.flush(); os.fsync(f.fileno())
                        if direct_update is not None:
                            a['direct']['last_fingerprint'] = direct_update['fingerprint']
                            a['direct']['watermark'] = direct_update['watermark']
                            a['direct']['settled'] = direct_update['settled']
                            a['direct']['settlement'] = direct_update['settlement']
                            a['direct']['last_phase'] = direct_update['phase']
                            a['direct']['turn_id'] = direct_update['turn']
                        a['result_transport'] = {'kind':'direct_rpc' if direct_update is not None else 'authenticated_callback', 'received_at':now(),
                                                 'event_id':receipt.get('event_id')}
            # Receipt is durable even if rendering fails. Refresh re-renders it.
            published = True
            try:
                from render_dashboard import render
                with records(self.tasks):
                    render(self.tasks, self.workspace/'workflows.json', self.workspace/'dashboard.html', workspace_path=self.workspace)
            except (OSError, ValueError): published = False
            return 200, dict(result, dashboard_published=published)

def handler(receiver):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args): pass
        def do_GET(self):
            self.send_error(404)
        def do_POST(self):
            self.connection.settimeout(15)
            if self.path != '/result': self.send_error(404); return
            try:
                n = int(self.headers.get('Content-Length','0'))
                if n <= 0 or n > MAX_BODY or self.headers.get('Transfer-Encoding'):
                    self.send_error(413); return
                auth = self.headers.get('Authorization','')
                if not hmac.compare_digest(auth, 'Bearer '+receiver.token):
                    self.send_error(403); return
                raw = self.rfile.read(n)
                if len(raw) != n: raise ValueError()
                status, result = receiver.receive(auth[7:], json.loads(raw))
            except FileExistsError: status, result = 503, {'error':'busy_retry_same_event'}
            except (OSError, ValueError, KeyError, TypeError): status, result = 400, {'error':'invalid_request'}
            payload = canonical(result)
            self.send_response(status); self.send_header('Content-Type','application/json')
            self.send_header('Content-Length',str(len(payload))); self.send_header('Cache-Control','no-store')
            self.end_headers(); self.wfile.write(payload)
    return Handler

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--workspace',required=True,type=Path); p.add_argument('--task',required=True)
    p.add_argument('--port',type=int,default=18784)
    p.add_argument('--set-public-url',help='Bind the approved HTTPS relay to a running session')
    args = p.parse_args()
    descriptor = args.workspace/'.grok-result-session.json'
    if args.set_public_url:
        u=urlsplit(args.set_public_url)
        if u.scheme!='https' or not u.hostname or u.username or u.password or u.query or u.fragment or u.port not in (None,443) or u.path!='/result':
            raise ValueError('invalid_result_url')
        if descriptor.is_symlink() or descriptor.stat().st_mode & 0o077: raise ValueError('unsafe_session')
        session=json.loads(descriptor.read_bytes())
        if session['binding']['task_id']!=args.task or session['expires_at']<=time.time(): raise ValueError('wrong_or_expired_session')
        os.kill(session['pid'],0)
        session['public_url']=args.set_public_url
        with descriptor.open('w') as f: json.dump(session,f)
        print(json.dumps({'result':'return_channel_configured','task_id':args.task}));return
    r = Receiver(args.workspace,args.task)
    fd = os.open(descriptor,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    with os.fdopen(fd,'w') as f: json.dump(dict(pid=os.getpid(),port=args.port,token=r.token,binding=r.binding,expires_at=time.time()+7200),f)
    server = ThreadingHTTPServer(('127.0.0.1',args.port),handler(r))
    server.daemon_threads = True
    print(json.dumps({'ready':True,'port':args.port,'task_id':args.task}),flush=True)
    try: server.serve_forever()
    finally: server.server_close(); descriptor.unlink(missing_ok=True)

if __name__ == '__main__': main()
