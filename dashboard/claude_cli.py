#!/usr/bin/env python3
"""Explicit local Claude background tasks. No scheduler, automatic retry or terminal UI."""
import argparse
import copy
import json
import os
from pathlib import Path
import re
import shutil
import shlex
import sys
import tempfile
import subprocess
import uuid

from execution_records import (active, canonical, clean, confined, digest, file_bytes,
                               identity, import_receipt, now, project, register, verify_files, manifest_version)
from grok_dispatch import records, find
from grok_cli import publish
from claude_usage import refresh as refresh_usage


class Native:
    def __init__(self, executable=None):
        self.executable = str(Path(executable or shutil.which('claude') or 'missing').resolve())

    def run(self, args, cwd):
        # CLI diagnostics may contain private paths or credentials. Never export them.
        command=[self.executable, *args]
        if args and args[0]=='agents':
            if sys.platform!='darwin' or not Path('/usr/bin/sandbox-exec').exists():
                raise ValueError('readonly_observer_sandbox_unavailable')
            command=['/usr/bin/sandbox-exec','-p','(version 1)(allow default)(deny network*)(deny process-fork)(deny file-write*)',*command]
        result = subprocess.run(command, cwd=cwd, stdin=subprocess.DEVNULL,
                                capture_output=True, text=True, timeout=30)
        if result.returncode:
            raise ValueError('native_command_failed_check_trust_auth_and_version')
        if len(result.stdout) > 4 * 1024 * 1024:
            raise ValueError('native_output_too_large')
        return result.stdout

    def version(self, cwd):
        cwd = str(Path(cwd).resolve())
        # Check native trust without changing it or launching a model request.
        config_root = Path(os.environ.get('CLAUDE_CONFIG_DIR', str(Path.home()/'.claude')))
        config = Path(str(config_root)+'.json')
        projects = json.loads(config.read_text()).get('projects', {}) if config.exists() else {}
        trusted = any(v.get('hasTrustDialogAccepted') and
                      (Path(k).resolve() == Path(cwd) or Path(k).resolve() in Path(cwd).parents)
                      for k, v in projects.items())
        if not trusted:
            raise ValueError('native_workspace_not_trusted_open_claude_in_execution_directory_first')
        value = self.run(['--version'], cwd).strip()
        if not re.fullmatch(r'2\.1\.(?:335|336|337|355) \(Claude Code\)', value):
            raise ValueError('unsupported_cli_version')
        return value

    def rows(self, cwd):
        rows = json.loads(self.run(['agents', '--json', '--all', '--cwd', cwd], cwd))
        if not isinstance(rows, list) or any(not isinstance(r, dict) for r in rows):
            raise ValueError('unsupported_native_schema')
        return rows

    def launch(self, binding, prompt):
        args = ['--bg', '--name', binding['name'], '--permission-mode', 'manual']
        if binding.get('session_settings'):
            args += ['--settings', json.dumps(binding['session_settings'])]
        # Explicit opt-in profile for tiny text trials; regular work uses native tools/settings.
        if binding['text_only'] and binding.get('context_files'):
            # A text response can still require native reads of confirmed inputs.
            args += ['--tools', 'Read', '--strict-mcp-config']
        elif binding['text_only']:
            args += ['--safe-mode', '--tools', '', '--strict-mcp-config', '--effort', 'low']
        if binding.get('predecessor'):
            args += ['--resume', binding['predecessor']]
        args += ['--', prompt]
        self.run(args, binding['cwd'])

    def open_terminal(self, binding, directory):
        # A navigation request only: attach the registered job, never launch a task.
        if sys.platform != 'darwin':
            return 'unsupported_use_attach_command'
        directory.mkdir(parents=True, exist_ok=True, mode=0o700)
        job = identity(binding['job_id'])
        with tempfile.NamedTemporaryFile(mode='w', suffix='.command', prefix='claude-',
                                         dir=directory, delete=False) as f:
            f.write('#!/bin/zsh -f\ncd -- '+shlex.quote(binding['cwd'])+' || exit 1\nexec '+
                    shlex.quote(binding['executable'])+' attach '+shlex.quote(job)+'\n')
            path = Path(f.name)
        path.chmod(0o700)
        result = subprocess.run(['/usr/bin/open', '-a', 'Terminal', str(path)],
                                capture_output=True, timeout=5)
        if result.returncode != 0:
            return 'open_failed_use_attach_command'
        # User-requested foreground navigation; no keystrokes or permission approval.
        foreground = subprocess.run(['/usr/bin/osascript', '-e', 'tell application "Terminal" to activate'], capture_output=True, timeout=5)
        return 'open_requested_not_verified' if foreground.returncode == 0 else 'foreground_failed_use_dock'

    def result_text(self, binding):
        # Only this explicitly registered session, never scan other conversations.
        sid = str(uuid.UUID(binding['session_id']))
        key = re.sub(r'[^a-zA-Z0-9]', '-', binding['cwd'])
        root = Path(os.environ.get('CLAUDE_CONFIG_DIR', str(Path.home()/'.claude')))/'projects'/key
        path = confined(root, sid + '.jsonl')
        if path.stat().st_size > 8 * 1024 * 1024:
            raise ValueError('transcript_too_large_for_supported_reader')
        matched = False
        answer = None
        for line in path.read_text().splitlines():
            event = json.loads(line)
            if event.get('sessionId') != sid:
                continue
            message = event.get('message', {})
            content = message.get('content', [])
            if isinstance(content, str):
                content = [{'type': 'text', 'text': content}]
            text = '\n'.join(x.get('text', '') for x in content if isinstance(x, dict) and x.get('type') == 'text')
            if event.get('type') == 'user' and binding['marker'] in text:
                matched = True
                answer = None
            elif event.get('type') == 'user' and text:
                matched = False
                answer = None
            elif matched and event.get('type') == 'assistant' and text and not any(x.get('type') == 'tool_use' for x in content if isinstance(x, dict)):
                answer = text
        if not answer or len(answer.encode()) > 12000:
            raise ValueError('matching_final_result_unavailable')
        # Final text is a bounded local artifact, not exported task metadata.
        # Deliveries may legitimately contain local output paths.
        return answer


def all_attempts(data):
    for task in data['tasks'] + data.get('archived_tasks', []):
        for attempt in task.get('execution', {}).get('attempts', []):
            yield task, attempt


def overlaps(a, b):
    a, b = Path(a).resolve(), Path(b).resolve()
    return a == b or a in b.parents or b in a.parents


def validated_row(rows, binding):
    matches = [r for r in rows if r.get('name') == binding['name'] or
               (binding.get('job_id') and r.get('id') == binding['job_id'])]
    if len(matches) != 1:
        raise ValueError('native_binding_missing_or_ambiguous')
    row = matches[0]
    if Path(row.get('cwd', '')).resolve() != Path(binding['cwd']):
        raise ValueError('native_directory_changed')
    identity(row['id'])
    sid = str(uuid.UUID(row['sessionId']))
    if binding.get('session_id') and sid != binding['session_id']:
        raise ValueError('native_session_changed')
    return row


def session_settings(spec, cwd, context_files, output_files, workspace):
    def rule(tool, path):
        path = str(Path(path).resolve())
        if any(c in path for c in '*?[]\\\n\r'):
            raise ValueError('permission_path_contains_pattern_characters')
        return tool+'(/'+path+')'
    allow = [rule('Read', f) for f in context_files]
    allow += [rule(tool, confined(cwd, f)) for f in output_files for tool in ['Read', 'Edit']]
    files = spec.get('authorized_write_files', [])
    if not isinstance(files, list) or len(files) > 20:
        raise ValueError('invalid_authorized_write_files')
    for f in files:
        if not isinstance(f, str) or not Path(f).is_absolute() or Path(f).is_dir():
            raise ValueError('authorized_write_requires_absolute_file')
        allow.extend(rule(tool, f) for tool in ['Read', 'Edit'])
    domains = spec.get('authorized_web_domains', [])
    if not isinstance(domains, list) or len(domains) > 20:
        raise ValueError('invalid_authorized_web_domains')
    for domain in domains:
        if not isinstance(domain, str) or not re.fullmatch(r'[a-zA-Z0-9](?:[a-zA-Z0-9.-]*[a-zA-Z0-9])?', domain) or '.' not in domain or domain.endswith('.local') or re.fullmatch(r'[0-9.]+', domain):
            raise ValueError('invalid_public_web_domain')
        allow.append('WebFetch(domain:'+domain.lower()+')')
    search = spec.get('authorized_web_search', False)
    if not isinstance(search, bool): raise ValueError('invalid_web_search_authorization')
    if search: allow.append('WebSearch')
    policy_path = workspace/'claude-runtime.json'
    policy = json.loads(policy_path.read_text()) if policy_path.exists() else {}
    compat = spec.get('gateway_compatibility', policy.get('gateway_compatibility', False))
    if not isinstance(compat, bool): raise ValueError('invalid_gateway_compatibility')
    result = {'permissions': {'allow': sorted(set(allow))}}
    if compat:
        result['env'] = {'ENABLE_TOOL_SEARCH':'false', 'CLAUDE_CODE_DISABLE_EXPERIMENTAL_BETAS':'1'}
    return result


def execution_directory(workspace, spec):
    """Stable installation-owned task folders; never inherit the coordinator cwd."""
    if spec.get('cwd'):
        return Path(spec['cwd']).resolve(strict=True)
    tid = identity(spec['task_id'])
    data = json.loads((workspace/'tasks.json').read_bytes())
    existing = next((t for t in data['tasks'] if t['id'] == tid), None)
    if existing:
        binding = active(existing).get('claude', {})
        if binding.get('cwd'):
            return Path(binding['cwd']).resolve(strict=True)
    root = workspace.parent/'claude-tasks'
    target = root/tid
    if root.is_symlink() or target.is_symlink():
        raise ValueError('managed_execution_directory_must_not_be_symlink')
    target.mkdir(parents=True, exist_ok=True, mode=0o700)
    return target.resolve(strict=True)


from coordinator_entry import guarded

@guarded()
def execute(workspace, spec, revision, native=None):
    w = Path(workspace).resolve()
    native = native or Native()
    # Local CLI input only. Private paths are kept out of exported task fields.
    tid, aid, did = (identity(spec[k]) for k in ('task_id', 'attempt_id', 'dispatch_id'))
    cwd = execution_directory(w, spec)
    if not cwd.is_dir() or overlaps(cwd, w):
        raise ValueError('use_a_dedicated_execution_directory_outside_dashboard_workspace')
    fields = {k: clean(spec[k]) for k in ('title', 'goal', 'authorization', 'acceptance')}
    if not all(v.strip() for v in fields.values()):
        raise ValueError('required_task_fields')
    output_files = spec.get('output_files', [])
    if not isinstance(output_files, list) or len(output_files) > 10:
        raise ValueError('invalid_output_files')
    for relative in output_files:
        confined(cwd, relative)
    text_only = spec.get('text_only', False)
    if not isinstance(text_only, bool):
        raise ValueError('invalid_text_only')
    context_files = spec.get('context_files', [])
    if not isinstance(context_files, list) or len(context_files) > 10:
        raise ValueError('invalid_context_files')
    context_files = [str(Path(f).resolve(strict=True)) for f in context_files]
    if any(not Path(f).is_file() for f in context_files):
        raise ValueError('context_must_be_explicit_files')
    if not isinstance(spec.get('visible_terminal', True), bool):
        raise ValueError('invalid_visible_terminal')
    settings = session_settings(spec, cwd, context_files, output_files, w)
    fingerprint = digest(canonical(spec))
    # Check duplicates before revision/native access: a retry only returns its saved reservation.
    data = json.loads((w/'tasks.json').read_bytes())
    for task, a in all_attempts(data):
        if a['dispatch_id'] == did:
            if a.get('claude', {}).get('request_hash') != fingerprint:
                raise ValueError('changed_duplicate_request')
            return {'task_id': task['id'], 'phase': a['phase'], 'result': 'already_reserved_no_resend'}
    version = native.version(str(cwd))
    rows = native.rows(str(cwd))
    with records(w/'tasks.json', revision) as data:
        predecessor = None
        existing = next((t for t in data['tasks'] if t['id'] == tid), None)
        if existing:
            old = active(existing)
            b = old.get('claude', {})
            if old['phase'] != 'accepted':
                if old['phase'] not in {'reported_complete','review'} or spec.get('basis_artifact_version') != manifest_version(old):
                    raise ValueError('validated_revision_basis_required')
                verify_files(w, old)
            if not b.get('session_id') or b.get('error'):
                raise ValueError('review_accept_and_reconcile_before_continuation')
            if b['cwd'] != str(cwd) or b['text_only'] != text_only or old['handoff']['authorization'] != fields['authorization']:
                raise ValueError('continuation_scope_changed')
            row = validated_row(rows, b)
            if row.get('state') != 'done' or row.get('status') in {'busy', 'waiting'}:
                raise ValueError('native_target_busy_or_unresolved')
            if spec.get('basis_artifact_version'):
                if context_files != b.get('context_files',[]) or output_files != b.get('output_files',[]):
                    raise ValueError('continuation_permissions_changed')
                settings = copy.deepcopy(b['session_settings'])
            predecessor = b['session_id']
        for task, a in all_attempts(data):
            if a['dispatch_id'] == did:
                raise ValueError('duplicate_dispatch')
            b = a.get('claude')
            if b and task['id'] != tid and overlaps(b['cwd'], cwd):
                raise ValueError('workspace_already_owned_by_another_task')
        # Refuse unmanaged native work in this directory rather than overlap it.
        for row in rows:
            if row.get('state') in {'working', 'blocked'} or row.get('status') in {'busy', 'waiting'}:
                raise ValueError('native_workspace_busy')
        p = dict(task_id=tid, attempt_id=aid, dispatch_id=did, provider='claude_code',
                 agent_id='claude-local', display_name='Claude Code', **fields,
                 input_version=aid, output_instructions='Return the bounded result and requested files',
                 method='Follow the authorized task scope', locator='Binding pending',
                 acknowledge_prior_may_continue=bool(existing), checkpoint='Explicit continuation; previous review preserved', external_actions='No new authorization')
        register(data, p)
        task = find(data, tid)
        a = active(task)
        a['claude'] = dict(cwd=str(cwd), workspace_label=cwd.name, name='crews-'+did,
                           marker='CREWS_DISPATCH_'+did, request_hash=fingerprint,
                           version=version, text_only=text_only, output_files=output_files, context_files=context_files, session_settings=settings,
                           predecessor=predecessor, reserved_at=now(), executable=native.executable,
                           session_id=None, job_id=None,
                           permission_spec={k:copy.deepcopy(spec[k]) for k in ('authorized_write_files','authorized_web_domains','authorized_web_search','gateway_compatibility') if k in spec})
        a['phase'] = 'sending'
        project(task)
        from task_review import start_work
        start_work(task,'Authorized Claude dispatch',actor='Claude adapter')
        binding = copy.deepcopy(a['claude'])
    # The business task must be visible even while native launch is still pending.
    publish(w)
    prompt = binding['marker']+'\n'+fields['goal']+'\nAuthorization: '+fields['authorization']+'\nAcceptance: '+fields['acceptance']
    if spec.get('skill_text'):
        prompt += spec['skill_text']
    if context_files:
        prompt += '\nRead and follow these authorized local workflow/input files: '+json.dumps(context_files)
    prompt += '\nPrefer native Read/Glob/Grep and Write/Edit over shell commands. Only the explicitly authorized input files, output files and public web tools are pre-approved; other actions may require permission.'
    if output_files:
        prompt += '\nRequested output files relative to your working directory: '+json.dumps(output_files)
    # Reservation remains unknown on timeout, crash, trust failure or binding failure. Never retry.
    try:
        native.launch(binding, prompt)
    except (OSError, ValueError, subprocess.SubprocessError):
        pass
    result = collect(w, tid, native)
    terminal = open_registered_terminal(w, tid, native) if spec.get('visible_terminal', True) else 'disabled_by_request'
    publish(w)
    current = active(find(json.loads((w/'tasks.json').read_bytes()), tid))
    job = current['claude'].get('job_id')
    return dict(coordinator_receipt(w, tid, result), terminal=terminal, coordinator_action='return_to_user_do_not_wait',
                attach_command=('claude attach '+identity(job)) if job else None,
                management='Find this Task ID in Dashboard. Refresh for progress and results.')


def coordinator_receipt(workspace, tid, observation):
    """Return execution evidence and bounded local delivery to the calling coordinator."""
    w=Path(workspace).resolve()
    task=find(json.loads((w/'tasks.json').read_bytes()),tid)
    a=active(task);b=a['claude']
    observed=observation.get('result')=='observed'
    state=b.get('state') if observed else 'unknown'
    status=('completed' if state=='done' and a['phase'] in {'reported_complete','review','accepted'} else
            'waiting_for_permission' if state=='blocked' and b.get('waiting_reason')=='permission' else
            'running' if state=='working' else 'failed' if state in {'failed','stopped'} else
            'blocked' if state=='blocked' else 'unknown')
    artifacts=[];answer=None
    for i,m in enumerate(a['artifacts']):
        raw=file_bytes(w,m['path'])
        if digest(raw)!=m['sha256']:raise ValueError('saved_delivery_changed')
        artifacts.append({'path':str(w/m['path']),'sha256':m['sha256'],'size':len(raw)})
        if i==0 and m['path'].endswith('.txt') and len(raw)<=12000:answer=raw.decode('utf-8')
    summaries={
        'running':'Claude execution is confirmed running. Terminal visibility is a separate property.',
        'waiting_for_permission':'Claude started and is waiting for a permission decision in its native session.',
        'completed':'Claude finished; the delivery below is available to the coordinator for review.',
        'failed':'Claude execution failed or stopped; inspect this same session. Do not redispatch.',
        'blocked':'Claude started but is blocked; inspect this same session.',
        'unknown':'Current execution state could not be verified. Query this same Task ID; do not redispatch.'}
    return dict(observation, execution_status=status, started_confirmed=bool(observed and b.get('session_id')),
                session_id=b.get('session_id'), observed_at=b.get('observed_at'),
                terminal_status=b.get('terminal','not_requested'),
                coordinator_summary=summaries[status], final_response=answer,
                delivery_artifacts=artifacts, delivery_current=observed and state=='done',
                next_action=('present_delivery_for_review' if status=='completed' else
                             'tell_user_permission_needed' if status=='waiting_for_permission' else
                             'report_confirmed_status_and_return'),
                status_command=['python3',str(Path(__file__).resolve()),'--workspace',str(w),'result','--task',tid])


def open_registered_terminal(workspace, tid, native=None):
    w = Path(workspace).resolve()
    with records(w/'tasks.json') as data:
        task = find(data, tid)
        a = active(task)
        b = a['claude']
        if not b.get('job_id') or not b.get('session_id'):
            return 'unbound_do_not_open_or_resend'
        if b.get('terminal'):
            return b['terminal']
        b['terminal'] = 'open_requested_not_verified'
        dispatch = a['dispatch_id']
        binding = copy.deepcopy(b)
    native = native or Native(binding['executable'])
    try:
        outcome = native.open_terminal(binding, confined(w, '.claude-terminal'))
    except (OSError, ValueError, subprocess.SubprocessError):
        outcome = 'open_failed_use_attach_command'
    with records(w/'tasks.json') as data:
        task = find(data, tid)
        if active(task)['dispatch_id'] == dispatch:
            active(task)['claude']['terminal'] = outcome
            project(task)
    return outcome


def collect(workspace, tid, native=None):
    w = Path(workspace).resolve()
    data = json.loads((w/'tasks.json').read_bytes())
    a = active(find(data, tid))
    b = copy.deepcopy(a['claude'])
    native = native or Native(b['executable'])
    try:
        if not Path(b['cwd']).is_dir():
            raise ValueError('execution_directory_missing')
        row = validated_row(native.rows(b['cwd']), b)
        sid = str(uuid.UUID(row['sessionId']))
        b.update(session_id=sid, job_id=row['id'])
        state = row.get('state')
        if state not in {'working', 'blocked', 'done', 'failed', 'stopped'}:
            raise ValueError('unsupported_native_state')
        text = native.result_text(b) if state == 'done' and a['phase'] not in {'reported_complete', 'review', 'accepted'} else None
        with records(w/'tasks.json') as data:
            task = find(data, tid)
            current = active(task)
            if current['dispatch_id'] != a['dispatch_id']:
                raise ValueError('attempt_changed')
            for other, attempt in all_attempts(data):
                if other['id'] != tid and attempt.get('remote_session', {}).get('id') == sid and attempt['provider'] == 'claude_code':
                    raise ValueError('session_owned_by_another_task')
            current['claude'].update(session_id=sid, job_id=row['id'], state=state,
                                     observed_at=now(), error=None,
                                     waiting_reason=('permission' if row.get('waitingFor') == 'permission prompt' else 'input' if row.get('status') == 'waiting' else None))
            current['remote_session']['id'] = sid
            current['locator'] = 'Claude Code session '+sid+'; native job '+row['id']
            if b.get('predecessor') and b['predecessor'] != sid:
                current['locator'] += '; continued as a native copy of '+b['predecessor']
            if current['phase'] in {'reported_complete','review','accepted'} and (state != 'done' or row.get('status') in {'busy','waiting'}):
                current['claude']['error'] = 'Native session changed after delivery. Reconcile it before continuing; saved artifact acceptance applies only to its recorded version.'
            if current['phase'] not in {'reported_complete', 'review', 'accepted'}:
                current['phase'] = {'working':'started', 'blocked':'blocked', 'done':'unknown', 'failed':'blocked', 'stopped':'blocked'}[state]
            current['observation'] = {'observed_at': now(), 'source': 'executor_report'}
            if text is not None:
                files = [('result.txt', text.encode())]
                files += [(f'output-{i}'+Path(rel).suffix, file_bytes(b['cwd'], rel)) for i, rel in enumerate(b['output_files'])]
                manifests = []
                for name, raw in files:
                    rel = f'inbox/{tid}/{a["id"]}/{name}'
                    dest = confined(w, rel)
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    dest.write_bytes(raw)
                    manifests.append(dict(name=name, size=len(raw), sha256=digest(raw), version=a['id']))
                receipt = dict(task_id=tid, attempt_id=a['id'], dispatch_id=a['dispatch_id'], provider='claude_code',
                               agent_id=a['agent_id'], event_id='claude-'+a['dispatch_id'], phase='reported_complete',
                               observed_at=now(), source='executor_report', artifacts=manifests)
                result = import_receipt(data, task, receipt, w)
                if result['result'] != 'recorded':
                    raise ValueError('result_verification_failed')
            project(task)
            # Native errors remain execution diagnostics; business status is retained.
        refresh_usage(w, tid)
        return {'task_id': tid, 'result': 'observed', 'state': state, 'session_id': sid}
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError):
        with records(w/'tasks.json') as data:
            task = find(data, tid)
            current = active(task)
            if current['dispatch_id'] != a['dispatch_id']:
                return {'task_id': tid, 'result': 'old_attempt_ignored'}
            current['claude']['error'] = 'Observation unavailable; check native trust, permissions, connection and saved binding. Do not resend.'
            if current['phase'] not in {'reported_complete', 'review', 'accepted'}:
                current['phase'] = 'unknown'
            project(task)
        return {'task_id': tid, 'result': 'unavailable_no_resend'}


def refresh_registered(workspace, active_only=False):
    w = Path(workspace)
    data = json.loads((w/'tasks.json').read_bytes())
    ids = [t['id'] for t in data['tasks'] if t.get('execution') and active(t).get('claude') and (not active_only or (active(t)['phase'] not in {'reported_complete','review','accepted'}))]
    return {'enabled':bool(ids), 'results':[collect(w, tid) for tid in ids]}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--workspace', type=Path, required=True)
    sub = p.add_subparsers(dest='command', required=True)
    run = sub.add_parser('run')
    run.add_argument('--input', type=Path, required=True)
    run.add_argument('--revision', required=True)
    result = sub.add_parser('result')
    result.add_argument('--task', required=True)
    sub.add_parser('refresh')
    args = p.parse_args()
    if args.command == 'run':
        if args.input.stat().st_size > 32000:
            raise ValueError('input_too_large')
        out = execute(args.workspace, json.loads(args.input.read_text()), args.revision)
    elif args.command == 'result':
        out = coordinator_receipt(args.workspace, args.task, collect(args.workspace, args.task))
    else:
        out = refresh_registered(args.workspace)
    publish(args.workspace)
    print(json.dumps(out, indent=2))


if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError):
        raise SystemExit('Claude operation refused. Inspect the current revision, scope and native connection; never retry an uncertain dispatch.')
