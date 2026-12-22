import copy
import json
import sys
import tempfile
import unittest
import uuid
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from claude_cli import execute, collect, Native
from execution_records import active, digest, mutate, manifest_version, display

class FakeNative:
    executable='/fixture/claude'
    def __init__(self): self.sessions=[];self.calls=0;self.fail=False;self.copy_resume=False;self.terminal_calls=[]
    def version(self,cwd):return '2.1.336 (Claude Code)'
    def rows(self,cwd):return copy.deepcopy([r for r in self.sessions if r['cwd']==cwd])
    def launch(self,b,prompt):
        self.calls+=1
        if self.fail:raise TimeoutError()
        sid=str(uuid.uuid4()) if not b['predecessor'] or self.copy_resume else b['predecessor']
        self.sessions=[r for r in self.sessions if r['sessionId']!=sid]
        self.sessions.append(dict(id=str(uuid.uuid4())[:8],sessionId=sid,name=b['name'],cwd=b['cwd'],state='working'))
    def open_terminal(self,b,directory):
        self.terminal_calls.append(copy.deepcopy(b));return 'open_requested_not_verified'
    def result_text(self,b):return 'Tiny verified answer'

class ClaudeTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name)
        self.w=self.root/'board';self.w.mkdir();self.path=self.w/'tasks.json';self.path.write_text('{"tasks":[]}');(self.w/'workflows.json').write_text('[]')
        self.native=FakeNative()
    def tearDown(self):self.tmp.cleanup()
    def spec(self,n='a',attempt='A1'):
        cwd=self.root/n;cwd.mkdir(exist_ok=True)
        return dict(task_id=n,attempt_id=attempt,dispatch_id=n+'-'+attempt,cwd=str(cwd),title='Test '+n,goal='Say hello',authorization='Text only',acceptance='Hello',text_only=True)
    def run_task(self,s):return execute(self.w,s,digest(self.path.read_bytes()),self.native)
    def task(self,n='a'):return next(t for t in json.loads(self.path.read_bytes())['tasks'] if t['id']==n)
    def finish(self,n='a'):
        a=active(self.task(n));row=next(r for r in self.native.sessions if r['name']==a['claude']['name']);row['state']='done'
        collect(self.w,n,self.native)
        for op in ['review','accept']:
            a=active(self.task(n))
            mutate(self.path,digest(self.path.read_bytes()),op,dict(target_task=n,artifact_version=manifest_version(a),reviewer='Test',note='Checked result'))
    def test_task_published_before_launch_and_handoff_returns_without_waiting(self):
        s=self.spec();original=self.native.launch
        def launch(binding,prompt):
            self.assertIn('Test a',(self.w/'dashboard.html').read_text())
            self.assertEqual(active(self.task())['phase'],'sending')
            return original(binding,prompt)
        with patch.object(self.native,'launch',side_effect=launch):result=self.run_task(s)
        self.assertEqual(result['coordinator_action'],'return_to_user_do_not_wait')
        self.assertTrue(result['attach_command'].startswith('claude attach '))
        self.assertEqual(active(self.task())['phase'],'started')
        self.assertEqual(self.native.calls,1)
        self.assertIn('Manage Claude session',(self.w/'dashboard.html').read_text())
    def test_workflow_context_private_but_sent_to_executor(self):
        f=self.root/'workflow.md';f.write_text('Return a short answer.')
        s=self.spec();s['context_files']=[str(f)]
        original=self.native.launch
        with patch.object(self.native,'launch',side_effect=original) as launch:self.run_task(s)
        self.assertIn(str(f),launch.call_args.args[1])
        self.assertNotIn(str(f),(self.w/'dashboard.html').read_text())
    def test_managed_route_explicitly_overrides_generic_claude(self):
        root=Path(__file__).resolve().parents[2]
        skill=(root/'skills/crews-bot/SKILL.md').read_text()
        for required in ['before every new assignment','raw claude -p','end the coordinating turn promptly','context_files']:
            self.assertIn(required,skill)

    def test_default_directories_survive_new_adapter_and_keep_tasks_separate(self):
        for n in ['new-chat-a', 'new-chat-b']:
            s=self.spec(n);del s['cwd'];self.run_task(s)
            self.assertEqual(active(self.task(n))['claude']['cwd'],str((self.root/'claude-tasks'/n).resolve()))
        self.assertEqual(self.native.calls,2)
        self.finish('new-chat-a')
        s=self.spec('new-chat-a','A2');del s['cwd'];self.run_task(s)
        self.assertEqual(active(self.task('new-chat-a'))['claude']['cwd'],str((self.root/'claude-tasks/new-chat-a').resolve()))
    def test_default_directory_rejects_symlink(self):
        (self.root/'claude-tasks').symlink_to(self.w,target_is_directory=True)
        s=self.spec();del s['cwd']
        with self.assertRaises(ValueError):self.run_task(s)
        self.assertEqual(self.native.calls,0)

    def test_scoped_permissions_and_compatibility_keep_manual_mode(self):
        f=self.root/'input.md';f.write_text('fixture')
        s=self.spec();s.update(context_files=[str(f)],output_files=['note.md'],authorized_web_domains=['example.com'],authorized_web_search=True,gateway_compatibility=True)
        self.run_task(s);b=active(self.task())['claude'];rules=b['session_settings']['permissions']['allow']
        self.assertIn('Read(/'+str(f.resolve())+')',rules)
        self.assertIn('Edit(/'+str((self.root/'a/note.md').resolve())+')',rules)
        self.assertIn('Read(/'+str((self.root/'a/note.md').resolve())+')',rules)
        self.assertIn('WebFetch(domain:example.com)',rules)
        self.assertNotIn('Bash',rules);self.assertNotIn('Edit',rules)
        with patch.object(Native,'run') as run:Native().launch(b,'fixture')
        args=run.call_args.args[0]
        self.assertEqual(args[args.index('--permission-mode')+1],'manual')
        settings=json.loads(args[args.index('--settings')+1])
        self.assertEqual(settings['env']['ENABLE_TOOL_SEARCH'],'false')
    def test_permission_patterns_and_nonpublic_domain_rejected(self):
        for extra in [dict(authorized_write_files=['/tmp/*']),dict(authorized_web_domains=['127.0.0.1']),dict(authorized_web_domains=['*.com'])]:
            with self.assertRaises(ValueError):self.run_task(dict(self.spec(),**extra))
        self.assertEqual(self.native.calls,0)

    def test_observer_skips_accepted_results(self):
        self.run_task(self.spec());self.finish()
        from claude_cli import refresh_registered
        with patch('claude_cli.collect') as collector:
            result=refresh_registered(self.w,active_only=True)
        self.assertFalse(result['enabled']);collector.assert_not_called()

    def test_coordinator_receipt_reports_start_without_visual_access(self):
        r=self.run_task(self.spec())
        self.assertTrue(r['started_confirmed']);self.assertEqual(r['execution_status'],'running')
        self.assertEqual(r['terminal_status'],'open_requested_not_verified')
        self.assertIsNone(r['final_response'])
    def test_coordinator_receipt_returns_result_and_permission_without_relaunch(self):
        from claude_cli import coordinator_receipt
        self.run_task(self.spec())
        self.native.sessions[0].update(state='blocked',status='waiting',waitingFor='permission prompt')
        r=coordinator_receipt(self.w,'a',collect(self.w,'a',self.native))
        self.assertEqual(r['execution_status'],'waiting_for_permission');self.assertTrue(r['started_confirmed'])
        self.native.sessions[0].update(state='done',status='idle',waitingFor=None)
        r=coordinator_receipt(self.w,'a',collect(self.w,'a',self.native))
        self.assertEqual(r['execution_status'],'completed');self.assertEqual(r['final_response'],'Tiny verified answer')
        self.assertTrue(Path(r['delivery_artifacts'][0]['path']).exists())
        self.assertEqual(self.native.calls,1)
        with patch.object(self.native,'rows',side_effect=OSError()):
            r=coordinator_receipt(self.w,'a',collect(self.w,'a',self.native))
        self.assertEqual(r['execution_status'],'unknown');self.assertFalse(r['delivery_current'])

    def test_terminal_attaches_exact_job_once_without_another_dispatch(self):
        s=self.spec();r=self.run_task(s);self.run_task(s)
        self.assertEqual(self.native.calls,1)
        self.assertEqual(len(self.native.terminal_calls),1)
        self.assertEqual(self.native.terminal_calls[0]['job_id'],self.native.sessions[0]['id'])
        self.assertEqual(r['terminal'],'open_requested_not_verified')
    def test_terminal_failure_does_not_resend_and_is_actionable(self):
        with patch.object(self.native,'open_terminal',side_effect=OSError()):r=self.run_task(self.spec())
        self.assertEqual(r['terminal'],'open_failed_use_attach_command')
        self.assertIn('Terminal could not be opened',self.task()['next'])
        self.assertEqual(self.native.calls,1)
    def test_permission_wait_is_visible_and_refresh_never_opens_terminal(self):
        self.run_task(self.spec())
        self.native.sessions[0].update(state='blocked',status='waiting',waitingFor='permission prompt')
        collect(self.w,'a',self.native)
        self.assertIn('Waiting for your permission',self.task()['next'])
        self.assertEqual(len(self.native.terminal_calls),1)
    def test_unknown_dispatch_never_opens_terminal(self):
        self.native.fail=True;self.run_task(self.spec())
        self.assertEqual(self.native.terminal_calls,[])
    def test_terminal_launcher_only_attaches_and_quotes_paths(self):
        b=dict(cwd=str(self.root/"folder with 'quotes'"),executable='/some path/claude',job_id='1234abcd')
        with patch('claude_cli.sys.platform','darwin'), patch('claude_cli.subprocess.run') as run:
            run.return_value.returncode=0
            self.assertEqual(Native().open_terminal(b,self.root/'launchers'),'open_requested_not_verified')
            args=run.call_args_list[0].args[0]
            self.assertEqual(run.call_args_list[1].args[0],['/usr/bin/osascript','-e','tell application "Terminal" to activate'])
            self.assertEqual(args[:3],['/usr/bin/open','-a','Terminal'])
            script=Path(args[3]).read_text()
            self.assertIn("exec '/some path/claude' attach 1234abcd",script)
            self.assertNotIn('--bg',script)
            self.assertEqual(Path(args[3]).stat().st_mode & 0o777,0o700)

    def test_three_tasks_no_cap_duplicate_and_revision(self):
        specs=[self.spec(n) for n in 'abc']
        for s in specs:self.run_task(s)
        self.assertEqual(self.native.calls,3)
        execute(self.w,specs[0],'stale',self.native)
        self.assertEqual(self.native.calls,3)
        with self.assertRaises(ValueError):self.run_task(dict(specs[0],goal='Changed'))
        with self.assertRaises(ValueError):execute(self.w,self.spec('d'),'stale',self.native)
        self.assertEqual(self.native.calls,3)
    def test_directory_conflict_and_busy_continuation(self):
        s=self.spec();self.run_task(s)
        with self.assertRaises(ValueError):self.run_task(dict(self.spec('b'),cwd=s['cwd']))
        with self.assertRaises(ValueError):self.run_task(self.spec(attempt='A2'))
        self.assertEqual(self.native.calls,1)
    def test_unknown_never_resends(self):
        s=self.spec();self.native.fail=True;self.run_task(s)
        self.assertEqual(active(self.task())['phase'],'unknown')
        self.run_task(s);collect(self.w,'a',self.native)
        self.assertEqual(self.native.calls,1)
    def test_restart_reconciles_reservation_without_launch(self):
        s=self.spec();self.run_task(s)
        with patch.object(self.native,'rows',side_effect=OSError()):collect(self.w,'a',self.native)
        self.assertEqual(active(self.task())['phase'],'unknown')
        collect(self.w,'a',self.native)
        self.assertEqual(active(self.task())['phase'],'started');self.assertEqual(self.native.calls,1)
    def test_results_review_and_continuation_copy(self):
        self.run_task(self.spec());self.finish();first=copy.deepcopy(active(self.task()))
        self.native.copy_resume=True;self.run_task(self.spec(attempt='A2'));self.finish()
        task=self.task();self.assertEqual(len(task['execution']['attempts']),2)
        self.assertEqual(active(task)['claude']['predecessor'],first['remote_session']['id'])
        self.assertNotEqual(active(task)['remote_session']['id'],first['remote_session']['id'])
        self.assertTrue((self.w/first['artifacts'][0]['path']).exists())
        self.assertEqual(task['status'],'done')
    def test_unknown_state_and_missing_session_not_done(self):
        self.run_task(self.spec());self.native.sessions[0]['state']='future-state';collect(self.w,'a',self.native)
        self.assertEqual(self.task()['status'],'running');self.assertTrue(active(self.task())['claude'].get('error') or active(self.task())['phase']=='unknown')
        self.native.sessions=[];collect(self.w,'a',self.native);self.assertEqual(self.task()['status'],'running');self.assertTrue(active(self.task())['claude'].get('error') or active(self.task())['phase']=='unknown')
    def test_permission_failure_and_stopped(self):
        self.run_task(self.spec())
        for state in ['blocked','failed','stopped']:
            self.native.sessions[0]['state']=state;collect(self.w,'a',self.native)
            self.assertEqual(self.task()['status'],'running');self.assertEqual(active(self.task())['phase'],'blocked');self.assertIn(state,self.task()['next'])
    def test_export_hides_private_binding(self):
        self.run_task(self.spec());view=display(self.task(),self.w)
        self.assertNotIn(str(self.root),json.dumps(view));self.assertIn('Claude Code',json.dumps(view))
    def test_wrong_native_identity_and_directory(self):
        self.run_task(self.spec());self.native.sessions[0]['sessionId']=str(uuid.uuid4());collect(self.w,'a',self.native)
        self.assertEqual(self.task()['status'],'running');self.assertTrue(active(self.task())['claude'].get('error') or active(self.task())['phase']=='unknown')
    def test_files_confined_and_tamper_reopens(self):
        s=self.spec();s['output_files']=['../private.txt']
        with self.assertRaises(ValueError):self.run_task(s)
        self.run_task(self.spec());self.finish();a=active(self.task())
        (self.w/a['artifacts'][0]['path']).write_text('changed')
        self.assertEqual(display(self.task(),self.w)['status'],'review')
    def test_projection_failure_can_recover_without_resend(self):
        self.run_task(self.spec());self.native.sessions[0]['state']='done'
        with patch('grok_dispatch.os.replace',side_effect=OSError('disk failure')):
            with self.assertRaises(OSError):collect(self.w,'a',self.native)
        self.assertEqual(active(self.task())['phase'],'started')
        collect(self.w,'a',self.native)
        self.assertEqual(active(self.task())['phase'],'reported_complete')
        self.assertEqual(self.native.calls,1)
    def test_missing_output_and_symlink_cannot_complete(self):
        s=self.spec();s['output_files']=['missing.txt'];self.run_task(s)
        self.native.sessions[0]['state']='done';collect(self.w,'a',self.native)
        self.assertEqual(self.task()['status'],'running');self.assertTrue(active(self.task())['claude'].get('error') or active(self.task())['phase']=='unknown')
        (Path(s['cwd'])/'missing.txt').symlink_to(self.path)
        collect(self.w,'a',self.native);self.assertEqual(self.task()['status'],'running');self.assertTrue(active(self.task())['claude'].get('error') or active(self.task())['phase']=='unknown')
    def test_permission_and_scope_change_rejected_on_continue(self):
        self.run_task(self.spec());self.finish()
        self.native.sessions[0]['status']='waiting'
        with self.assertRaises(ValueError):self.run_task(self.spec(attempt='A2'))
        self.native.sessions[0]['status']='idle'
        with self.assertRaises(ValueError):self.run_task(dict(self.spec(attempt='A2'),authorization='Expanded scope'))
        self.assertEqual(self.native.calls,1)
    def test_lock_prevents_launch(self):
        self.path.with_suffix('.dashboard.lock').touch()
        with self.assertRaises(FileExistsError):self.run_task(self.spec())
        self.assertEqual(self.native.calls,0)
    def test_archived_binding_keeps_directory_owned(self):
        self.run_task(self.spec());self.finish()
        data=json.loads(self.path.read_bytes());data['archived_tasks']=data['tasks'];data['tasks']=[];self.path.write_text(json.dumps(data))
        with self.assertRaises(ValueError):self.run_task(dict(self.spec('b'),cwd=str(self.root/'a')))
        self.assertEqual(self.native.calls,1)
    def test_unknown_refresh_does_not_erase_accepted_artifact(self):
        self.run_task(self.spec());self.finish();before=active(self.task())['artifacts']
        with patch.object(self.native,'rows',side_effect=OSError()):collect(self.w,'a',self.native)
        self.assertEqual(active(self.task())['artifacts'],before)
        self.assertIn('unavailable',self.task()['next'])
    def test_http_refresh_and_current_previous_artifacts(self):
        import threading,urllib.request
        from serve import Handler,ThreadingHTTPServer
        from render_dashboard import render
        self.run_task(self.spec());self.finish();self.run_task(self.spec(attempt='A2'));self.finish()
        wf=self.w/'workflows.json';wf.write_text('[]');page=self.w/'dashboard.html';render(self.path,wf,page)
        server=ThreadingHTTPServer(('127.0.0.1',0),Handler)
        server.token='fixture';server.tasks_path=self.path;server.workflows_path=wf;server.dashboard_path=page
        thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        base='http://127.0.0.1:'+str(server.server_port)
        try:
            with patch('claude_cli.Native',return_value=self.native):
                req=urllib.request.Request(base+'/refresh',data=b'{}',headers={'Origin':base,'X-Dashboard-Token':'fixture'},method='POST')
                with urllib.request.urlopen(req) as response:self.assertTrue(json.load(response)['claude']['enabled'])
            for suffix in ['', '&attempt=A1']:
                with urllib.request.urlopen(base+'/artifact?id=a'+suffix) as response:self.assertEqual(response.read(),b'Tiny verified answer')
            self.assertEqual(self.native.calls,2)
        finally:server.shutdown();server.server_close();thread.join()

    def test_trust_preflight_does_not_launch_or_edit_config(self):
        config=self.root/'isolated-config'
        with patch.dict('os.environ',{'CLAUDE_CONFIG_DIR':str(config)}),patch.object(Native,'run') as command:
            with self.assertRaisesRegex(ValueError,'not_trusted'):Native().version(str(self.root/'untrusted'))
            command.assert_not_called()
        self.assertFalse(Path(str(config)+'.json').exists())
    def test_cross_agent_skill_reaches_prompt(self):
        with patch.object(self.native,'launch',wraps=self.native.launch) as launch:
            self.run_task(dict(self.spec(),skill_text='\nTest method from approved source'))
            self.assertIn('Test method from approved source',launch.call_args.args[1])
            self.assertNotIn('Test method from approved source',self.path.read_text())

    def test_unsupported_version_fails_before_launch(self):
        config=self.root/'isolated-config';cwd=self.root/'trusted';cwd.mkdir()
        Path(str(config)+'.json').write_text(json.dumps({'projects':{str(cwd):{'hasTrustDialogAccepted':True}}}))
        with patch.dict('os.environ',{'CLAUDE_CONFIG_DIR':str(config)}),patch.object(Native,'run',return_value='2.2.0 (Claude Code)'):
            with self.assertRaisesRegex(ValueError,'unsupported_cli_version'):Native().version(str(cwd))

    def test_result_paths_stay_in_local_artifact_not_dashboard_metadata(self):
        self.run_task(self.spec())
        self.native.sessions[0]['state']='done'
        with patch.object(self.native,'result_text',return_value='Saved: /Users/example/notes/Notes.md'):
            collect(self.w,'a',self.native)
        a=active(self.task())
        self.assertEqual(a['phase'],'reported_complete')
        self.assertIn('/Users/example/',(self.w/a['artifacts'][0]['path']).read_text())
        from grok_cli import publish
        publish(self.w)
        self.assertNotIn('/Users/example/',(self.w/'dashboard.html').read_text())

    def test_transcript_scoped_to_dispatch(self):
        sid=str(uuid.uuid4());cwd=self.root/'project';cwd.mkdir();config=self.root/'config'
        import re
        folder=config/'projects'/re.sub(r'[^a-zA-Z0-9]','-',str(cwd));folder.mkdir(parents=True)
        rows=[dict(sessionId=sid,type='assistant',message={'content':[{'type':'text','text':'Old answer'}]}),dict(sessionId=sid,type='user',message={'content':'CREWS_DISPATCH_a-A2\nSay hello'}),dict(sessionId=sid,type='assistant',message={'content':[{'type':'text','text':'Saved output: /Users/example/notes/Notes.md'}]})]
        (folder/(sid+'.jsonl')).write_text('\n'.join(json.dumps(x) for x in rows))
        with patch.dict('os.environ',{'CLAUDE_CONFIG_DIR':str(config)}):
            self.assertEqual(Native().result_text(dict(session_id=sid,cwd=str(cwd),marker='CREWS_DISPATCH_a-A2')),'Saved output: /Users/example/notes/Notes.md')
            with self.assertRaises(ValueError):Native().result_text(dict(session_id=sid,cwd=str(cwd),marker='CREWS_DISPATCH_a-A3'))

if __name__=='__main__':unittest.main()
