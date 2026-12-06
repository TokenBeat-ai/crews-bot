"""Run from any directory after npm run package. Always uses a fresh local mock workspace."""
import json,os,re,socket,subprocess,time,uuid,urllib.request
from pathlib import Path
root=Path(__file__).resolve().parents[2];w=root/'work'/('packaged-smoke-'+uuid.uuid4().hex)/'board';url='http://127.0.0.1:18788'
env=dict(os.environ,CREWS_DESKTOP_RUNTIME='mock',CREWS_DESKTOP_WORKSPACE=str(w),CREWS_DESKTOP_PORT='18788')
exe=root/'electron/out/Crews Bot Candidate-darwin-arm64/Crews Bot Candidate.app/Contents/MacOS/Crews Bot Candidate'
p=subprocess.Popen([str(exe)],env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
def wait(fn,seconds=12):
 end=time.monotonic()+seconds
 while time.monotonic()<end:
  try:
   if r:=fn():return r
  except OSError:pass
  time.sleep(.08)
 raise AssertionError('Timed out')
def get(path):
 with urllib.request.urlopen(url+path,timeout=2) as r:return r.read()
def api(path,body):
 with urllib.request.urlopen(urllib.request.Request(url+path,data=json.dumps(body).encode(),headers={'Origin':url,'Content-Type':'application/json','X-Dashboard-Token':token}),timeout=12) as r:return json.load(r)
def session():return api('/workspace-sessions',{})['sessions'][0]
try:
 html=wait(lambda:get('/')).decode();token=re.search("'X-Dashboard-Token':'([^']+)'",html).group(1)
 route=api('/workspace-status',{});assert route['mode']=='mock'
 tid=api('/workspace-submit',dict(request_id=str(uuid.uuid4()),title='Packaged mock loop',message='Plan [approval]',acceptance='A fictional plan',identity=route['identity'],confirmed=True))['task_id']
 s=wait(lambda:session() if session()['status']=='approval' else None);assert s['messages'][-1]['text']
 api('/workspace-control',dict(task_id=tid,attempt_id=s['attempt_id'],turn_id=s['turn_id'],control_id='package-approve',action='accept',approval_id=s['approvals'][0]['id']))
 done=wait(lambda:session() if session()['status']=='completed' and session()['can_reply'] else None)
 api('/reply',dict(task_id=tid,reply_id='package-reply',basis_revision=done['basis_revision'],text='Revised plan [slow]'))
 s=wait(lambda:session() if session()['status']=='running' and session()['attempt_id']!=done['attempt_id'] else None)
 api('/workspace-control',dict(task_id=tid,attempt_id=s['attempt_id'],turn_id=s['turn_id'],control_id='package-cancel',action='cancel'))
 cancelled=wait(lambda:session() if session()['status']=='cancelled' and session()['can_reply'] else None)
 api('/reply',dict(task_id=tid,reply_id='package-resume',basis_revision=cancelled['basis_revision'],text='Complete the revised text'))
 final=wait(lambda:session() if session()['status']=='completed' and session()['attempt_id']!=cancelled['attempt_id'] and session()['can_reply'] else None)
 snapshot=json.loads(get('/snapshot'));t=next(t for t in snapshot['tasks'] if t['id']==tid)
 api('/review',dict(task_id=tid,basis=t['review_view']['basis'],action='submit',note='Whole test task ready'))
 snapshot=json.loads(get('/snapshot'));t=next(t for t in snapshot['tasks'] if t['id']==tid)
 api('/review',dict(task_id=tid,basis=t['review_view']['basis'],action='accept'))
 task=next(t for t in json.loads((w/'tasks.json').read_text())['tasks'] if t['id']==tid);assert task['status']=='done';assert len(task['execution']['attempts'])==3
 assert len({a['remote_session']['id'] for a in task['execution']['attempts']})==1
 assert not task['execution']['attempts'][1]['artifacts']
 print(json.dumps(dict(packaged_interactive='PASS',approval=True,cancel=True,resume_same_session=True,artifact_versions=2,human_acceptance_mock=True,model_calls=0)))
finally:p.terminate();p.wait(timeout=10)
s=socket.socket();assert s.connect_ex(('127.0.0.1',18788))!=0;s.close();print('owned backend stopped: PASS')
