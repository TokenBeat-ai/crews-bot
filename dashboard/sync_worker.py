"""One durable local consumer. Observation never enters the dispatch branch."""
import copy
import fcntl
import json
from pathlib import Path
import threading
import time
import traceback
from execution_records import active, canonical, digest, manifest_version, now, project, register, verify_files
from grok_dispatch import records, find
from sync_state import state, basis, target
import claude_cli
import codex_cli
import grok_cli

from interactive_state import resumable

FINAL={'reported_complete','review','accepted'}

from coordinator_entry import guarded

@guarded()
def continue_task(w,reply):
    from workspace_snapshot import require_local
    require_local(w,reply['task_id'])
    path=w/'tasks.json'; raw=path.read_bytes();data=json.loads(raw);t=find(data,reply['task_id']);a=active(t)
    if basis(a)!=reply['basis_revision']:raise ValueError('stale_reply_review_latest_version')
    if a['phase'] not in FINAL and not resumable(a):raise ValueError('target_not_ready')
    if not resumable(a):verify_files(w,a)
    spec=dict(task_id=t['id'],attempt_id=reply['dispatch_id'],dispatch_id=reply['dispatch_id'],title=t['title'],
        goal=reply['text'],authorization=a['handoff']['authorization'],acceptance=a['handoff']['acceptance'],basis_artifact_version=manifest_version(a))
    if a.get('claude'):
        b=a['claude'];spec.update({k:copy.deepcopy(b[k]) for k in ('cwd','text_only','context_files','output_files')})
        spec.update(b.get('permission_spec',{}));spec['visible_terminal']=False
        return claude_cli.execute(w,spec,digest(raw),claude_cli.Native(b['executable']))
    if a.get('codex'):
        if a['codex'].get('subscription_route'):spec['subscription_route']=copy.deepcopy(a['codex']['subscription_route'])
        if 'file_scope' in a['codex']:spec['file_scope']=copy.deepcopy(a['codex']['file_scope'])
        spec['cwd']=a['codex']['cwd'];spec['executable']=a['codex']['executable']
        return codex_cli.execute(w,spec,digest(raw))
    b=a['direct'];client=grok_cli.Client(w)
    statuses=client.rpc('ListGrokBotAgentStatuses',{'agentIds':[b['bot']]}).get('statuses',[])
    rows=[x for x in statuses if x.get('agentId')==b['bot']]
    if len(rows)!=1:raise ValueError('native_bot_state_unavailable')
    live=rows[0].get('live',{});settlement=live.get('lastTurnSettlement',{})
    if live.get('isRunning') or live.get('isComposingMessage') or live.get('currentActivity') or live.get('awaitingUserResponse'):raise ValueError('native_bot_busy')
    # A missing/aged-out live row is not proof the bot is free.
    if settlement.get('clientNonce')!=b['message_id'] or settlement.get('turnId')!=b.get('turn_id'):raise ValueError('native_bot_changed_reconcile_before_reply')
    with records(path,digest(raw)) as data:
        current=active(find(data,t['id']))
        if basis(current)!=reply['basis_revision']:raise ValueError('stale_reply')
        for other in data['tasks']:
            if other['id']!=t['id'] and other.get('execution') and target(active(other))==target(a) and active(other)['phase'] not in FINAL:raise ValueError('bot_has_unresolved_task')
        p=dict(spec,provider='grok_bot',agent_id=a['agent_id'],display_name=a['display_name'],bot_id=b['bot'],
            input_version=reply['dispatch_id'],output_instructions=a['handoff']['output_instructions'],method=a['handoff']['method'],
            acknowledge_prior_may_continue=True,checkpoint='Explicit revision; prior review preserved',external_actions='No new authorization')
        register(data,p)
    return grok_cli.send(w,t['id'],b['bot'],digest(path.read_bytes()),client)

class Worker:
    def __init__(self,workspace,publish=None,clock=time.time,dispatch=continue_task,usage_allowlist=None):
        self.w=Path(workspace);self.publish=publish or (lambda:grok_cli.publish(self.w));self.clock=clock;self.dispatch=dispatch
        self.lock=threading.RLock();self.stop_event=threading.Event();self.wake=threading.Event();self.thread=None;self.owner=None
        self.usage_allowlist=usage_allowlist;self.usage_due=0
        self.last_source=None;self.error=None;self.desktop_due={};self.review_due=0;self.chat_due=0
    def start(self):
        self.owner=(self.w/'.dashboard-worker.lock').open('a')
        try:fcntl.flock(self.owner,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:self.owner.close();raise ValueError('A synchronization worker already owns this workspace')
        with state(self.w) as s:
            for r in s['replies']:
                if r['status']=='dispatching':r.update(status='unknown',detail='Service restarted during dispatch. Reconcile saved attempt; never resend.')
            for o in s['observations'].values():o['next_at']=0 # one recovery observation, no sends
        self.thread=threading.Thread(target=self.run,daemon=True);self.thread.start()
    def close(self):
        self.stop_event.set();self.wake.set()
        if self.thread:self.thread.join(timeout=2)
        if self.owner and (not self.thread or not self.thread.is_alive()):self.owner.close()
    def run(self):
        while not self.stop_event.is_set():
            try:self.tick();self.error=None
            except Exception:
                traceback.print_exc() # local service log only; no raw provider payload
                # Preserve provider diagnostics privately; publish only actionable generic errors.
                self.error='Background synchronization could not complete. Refresh after repair; no automatic resend.'
                with state(self.w) as s:s['error']='Background synchronization could not complete. Refresh to retry; no automatic resend.'
                try:self.publish()
                except Exception:pass
            self.wake.wait(1);self.wake.clear()
    def observe(self,t,force=False,grok_batch=None):
        a=active(t);tid=t['id'];key=target(a)
        if not key or a['phase']=='prepared':return
        with state(self.w) as s:o=copy.deepcopy(s['observations'].get(tid,{}))
        if o.get('dispatch_id')!=a['dispatch_id']:o={}
        due=self.clock()
        if force and not o.get('error') and due-o.get('checked_at',-1000)<5:return
        if not force:
            if a['phase'] in FINAL and a['artifacts']:return
            if a['phase']=='blocked' and not a.get('claude',{}).get('waiting_reason')=='permission':return
            if o.get('paused') or o.get('next_at',0)>due:return
        try:
            if a.get('claude'):result=claude_cli.collect(self.w,tid)
            elif a.get('codex'):result=codex_cli.collect(self.w,tid)
            else:
                if grok_batch is not None:
                    client,statuses=grok_batch
                    if statuses is None:raise ValueError('native_status_batch_unavailable')
                else:
                    client=grok_cli.ObserverClient(grok_cli.Client(self.w))
                    statuses=client.rpc('ListGrokBotAgentStatuses',{'agentIds':[a['direct']['bot']]}).get('statuses',[])
                matches=[x for x in statuses if x.get('agentId')==a['direct']['bot']]
                if len(matches)!=1:raise ValueError('missing_native_status')
                sig=digest(canonical(matches));changed=sig!=o.get('native_signature')
                # Cheap status tick; bounded transcript reconciliation at most once per 120s when unchanged.
                if force or changed or due-o.get('history_at',0)>=120:
                    result=grok_cli.collect(self.w,tid,client,statuses=statuses,max_pages=2);o['history_at']=due
                else:result={'result':'unchanged'}
                o['native_signature']=sig
            if result.get('result','').startswith('unavailable'):raise ValueError('observer_unavailable')
            a=active(find(json.loads((self.w/'tasks.json').read_text()),tid))
            o.update(failures=0,paused=False,error=None,checked_at=due,observed_at=now(),next_at=due+(1 if a.get('codex',{}).get('transport')=='app-server' else 60 if a.get('claude',{}).get('waiting_reason')=='permission' else 30))
        except Exception:
            count=o.get('failures',0)+1
            o.update(failures=count,paused=count>=3,error='Native status unavailable. Saved evidence retained; Refresh after repair.',next_at=due+[60,120,300][min(count-1,2)])
        o['dispatch_id']=a['dispatch_id']
        with state(self.w) as s:s['observations'][tid]=o
    def drain(self):
        with state(self.w) as s:pending=copy.deepcopy([r for r in s['replies'] if r['status'] in {'queued','unknown','dispatched'}])
        seen=set()
        for r in pending:
            data=json.loads((self.w/'tasks.json').read_text())
            t=next((t for t in data['tasks'] if t['id']==r['task_id']),None)
            status=None;detail=None
            if not t:status,detail='cancelled','Task was removed; no new dispatch.'
            else:
                a=active(t)
                if r['status']!='queued':
                    attempt=next((x for x in t['execution']['attempts'] if x['dispatch_id']==r['dispatch_id']),None)
                    if attempt:
                        if resumable(attempt):status,detail='cancelled','Native interruption confirmed. You may continue this task with a new reply.'
                        elif attempt['phase'] in FINAL and attempt['artifacts']:status,detail='result_ready','New output is awaiting your review.'
                        elif attempt['phase']=='started':status,detail='dispatched','Agent execution confirmed.'
                        elif attempt['phase']=='sent':status,detail='dispatched','Delivered; waiting for execution evidence.'
                        elif attempt['phase'] in {'unknown','sending','blocked'}:status,detail='unknown','Execution needs attention. Reconcile this attempt; do not resend.'
                    if status:
                        with state(self.w) as s:next(x for x in s['replies'] if x['reply_id']==r['reply_id']).update(status=status,detail=detail)
                    continue
                if r['target'] in seen:continue
                seen.add(r['target'])
                if basis(a)!=r['basis_revision']:status,detail='stale','Task or output changed. Review the new version and submit a new reply.'
                elif a['phase'] not in FINAL and not resumable(a):continue
                else:
                    with state(self.w) as s:next(x for x in s['replies'] if x['reply_id']==r['reply_id']).update(status='dispatching',detail='Reserved for delivery; not execution proof.')
                    try:
                        self.dispatch(self.w,r);status,detail='dispatched','Submission attempted. Waiting for matching native evidence.'
                    except Exception:
                        latest=json.loads((self.w/'tasks.json').read_text())
                        attempts=[a for t in latest['tasks']+latest.get('archived_tasks',[]) for a in t.get('execution',{}).get('attempts',[]) if a['dispatch_id']==r['dispatch_id']]
                        status='unknown' if attempts else 'not_sent'
                        detail='Dispatch is unresolved; inspect the saved attempt, do not resend.' if attempts else 'Not sent: native target, scope or version could not be verified. Ask the coordinator to reconcile; your text is retained.'
            if status:
                with state(self.w) as s:next(x for x in s['replies'] if x['reply_id']==r['reply_id']).update(status=status,detail=detail)
    def tick(self,force=False,dispatch=True):
        with self.lock:
            data=json.loads((self.w/'tasks.json').read_text())
            from workspace_snapshot import imported_ids
            excluded=imported_ids(self.w)
            data['tasks']=[t for t in data['tasks'] if t['id'] not in excluded]
            # Batch due Grok status reads; rotate through every chunk instead of truncating at 20.
            with state(self.w) as saved:observations=copy.deepcopy(saved['observations'])
            bots=[]
            for t in data['tasks']:
                if not t.get('execution'):continue
                a=active(t);o=observations.get(t['id'],{})
                if o.get('dispatch_id')!=a['dispatch_id']:o={}
                if not a.get('direct') or a['phase']=='prepared':continue
                if force and not o.get('error') and self.clock()-o.get('checked_at',-1000)<5:continue
                if not force and (a['phase'] in FINAL or a['phase']=='blocked' or o.get('paused') or o.get('next_at',0)>self.clock()):continue
                if a['direct']['bot'] not in bots:bots.append(a['direct']['bot'])
            batches={}
            if bots:
                client=grok_cli.ObserverClient(grok_cli.Client(self.w))
                for start in range(0,len(bots),20):
                    chunk=bots[start:start+20]
                    try:statuses=client.rpc('ListGrokBotAgentStatuses',{'agentIds':chunk}).get('statuses',[])
                    except Exception:statuses=None
                    for bot in chunk:batches[bot]=(client,statuses)
            for t in data['tasks']:
                if t.get('execution'):self.observe(t,force,batches.get(active(t).get('direct',{}).get('bot')))
            import desktop_observer
            for t in data['tasks']:
                if desktop_observer.eligible(t) and (force or self.clock()>=self.desktop_due.get(t['id'],0)):
                    desktop_observer.collect(self.w,t['id']);self.desktop_due[t['id']]=self.clock()+30
            if force or self.clock()>=self.chat_due:
                from chat_activity import collect as collect_activity
                observations=collect_activity(self.w)
                from task_resumption import reconcile
                reconcile(self.w,observations);self.chat_due=self.clock()+30
            usage_changed=False
            if self.usage_allowlist and (force or self.clock()>=self.usage_due):
                from usage_snapshot import refresh_selected
                refresh_selected(self.w,self.usage_allowlist)
                self.usage_due=self.clock()+60;usage_changed=True
            if dispatch:self.drain()
            if self.clock()>=self.review_due:
                from coordinator_review import tick as review_tick
                marker=self.w/'.workspace-runtime.json'
                # Independent candidates have no authorized billing route for background reviewers.
                if not marker.exists():review_tick(self.w,dispatch=dispatch)
                self.review_due=self.clock()+5
            with state(self.w) as saved:
                saved.pop('error',None) # a successful complete tick clears stale global failure
            signature=digest((self.w/'tasks.json').read_bytes()+(self.w/'.dashboard-sync.json').read_bytes()+((self.w/'.chat-activity.json').read_bytes() if (self.w/'.chat-activity.json').exists() else b''))
            if force or usage_changed or signature!=self.last_source:
                self.publish();self.last_source=signature
