"""Local subscription-only readiness. Never reads, returns or copies credential files."""
import json
import re
import os
from pathlib import Path
import select
import shutil
import subprocess
import time
from execution_records import canonical, digest

VERSION = 'codex-cli 0.174.0'

def environment():
    return {k:v for k,v in os.environ.items() if k in {'PATH','HOME','CODEX_HOME','TMPDIR','LANG','LC_ALL','USER'}}

class Probe:
    def __init__(self, executable, cwd):
        self.process = subprocess.Popen([executable, 'app-server'], cwd=cwd, env=environment(), stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, bufsize=0)
        self.buffer=b''; self.number=0
    def call(self, method, params):
        self.number+=1; n=self.number
        self.process.stdin.write((json.dumps(dict(id=n,method=method,params=params))+'\n').encode())
        end=time.monotonic()+12
        while time.monotonic()<end:
            if b'\n' not in self.buffer:
                if not select.select([self.process.stdout],[],[],max(0,end-time.monotonic()))[0]:break
                chunk=os.read(self.process.stdout.fileno(),65536)
                if not chunk:break
                self.buffer+=chunk
                if len(self.buffer)>2*1024*1024:raise ValueError('runtime_response_too_large')
                continue
            line,self.buffer=self.buffer.split(b'\n',1); row=json.loads(line)
            if row.get('id')==n:
                if 'error' in row:raise ValueError('runtime_protocol_unavailable')
                return row['result']
        raise ValueError('runtime_check_timed_out')
    def close(self):
        self.process.terminate()
        try:self.process.wait(timeout=3)
        except subprocess.TimeoutExpired:self.process.kill();self.process.wait()
        self.process.stdin.close();self.process.stdout.close()

def inspect(executable=None,cwd=None):
    executable=executable or shutil.which('codex')
    if not executable:raise ValueError('Install Codex CLI and sign in with codex login')
    cwd=str(cwd or Path.cwd())
    v=subprocess.run([executable,'--version'],cwd=cwd,env=environment(),capture_output=True,text=True,timeout=10)
    if v.returncode or v.stdout.strip()!=VERSION:raise ValueError('Independent workspace requires Codex CLI 0.174.0; no global installation is changed')
    p=Probe(executable,cwd)
    try:
        p.call('initialize',{'clientInfo':{'name':'crews_bot_local','version':'0.1.0'}})
        account=p.call('account/read',{'refreshToken':False}).get('account') or {}
        config=p.call('config/read',{'includeLayers':False}).get('config',{})
        if account.get('type')!='chatgpt':raise ValueError('ChatGPT login required; API fallback is disabled. Run codex login, then check again')
        if config.get('model_provider') not in (None,'openai') or config.get('model_providers') or config.get('chatgpt_base_url') not in (None,'https://chatgpt.com/backend-api','https://chatgpt.com/backend-api/'):
            raise ValueError('Custom model/provider endpoint detected; subscription route cannot be verified')
        models=p.call('model/list',{}).get('data',[])
        model=config.get('model') or next((x.get('model') for x in models if x.get('isDefault')),None)
        if not model or model not in {x.get('model') for x in models}:raise ValueError('Configured model is not in the account model catalog')
        email=account.get('email',''); masked=(email[:1]+'***@'+email.split('@')[-1]) if '@' in email else 'Account identity unavailable'
        if not email:raise ValueError('Account identity unavailable; cannot bind a new session')
        return dict(executable=str(Path(executable).resolve()),version=VERSION,account=digest(canonical(account)),account_label=masked,plan=account.get('planType','unknown'),model=model,provider='OpenAI',billing='ChatGPT subscription',inference_verified=False,disabled_mcp=sorted(config.get('mcp_servers',{})))
    finally:p.close()

def same_identity(expected,actual):
    if any(expected.get(k)!=actual.get(k) for k in ('account','model','provider','billing','version','disabled_mcp')):
        raise ValueError('Account, model or runtime changed; reconcile this session before sending')

def flags(route):
    args=['-c','features.apps=false','-c','web_search="disabled"','-c','forced_login_method="chatgpt"','-c','model_provider="openai"','-c','model='+json.dumps(route['model'])]
    for name in route.get('disabled_mcp',[]):
        if not re.fullmatch(r'[A-Za-z0-9_-]+',name):raise ValueError('Unsupported MCP configuration name; cannot safely disable it')
        args+=['-c','mcp_servers.'+name+'.enabled=false']
    return args
