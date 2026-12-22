"""Read-only agent inventory. Return only display fields, never raw account data."""
import json
import os
from pathlib import Path
import re
import shutil
import subprocess


def label(value):
    if isinstance(value, str) and re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9 ._:/+-]{0,95}', value):
        return value
    return None


def row(name, status, model=None, plan=None, source=None, version=None):
    return dict(name=name, status=status, model=model, plan=plan, source=source, version=version)


def claude_models(workspace):
    path = workspace/'claude-usage.json'
    if not path.is_file() or path.is_symlink():
        return None
    records = json.loads(path.read_text()).get('tasks', {})
    models = {m for entry in records.values()
              for m in (entry.get('snapshot') or {}).get('models', []) if label(m)}
    return ', '.join(sorted(models)) or None


def inventory(workspace, group):
    w = Path(workspace)
    if group not in ('codex', 'claude', 'grok'):
        raise ValueError('Unknown agent group')
    errors = (OSError, ValueError, KeyError, AttributeError, TypeError, subprocess.SubprocessError, RuntimeError)
    if group == 'codex':
        try:
            from workspace_runtime import inspect
            info = inspect(cwd=w)
            plan = label(info.get('plan'))
            return [row('Codex', 'Connected', label(info.get('model')),
                        'ChatGPT '+plan.title() if plan and plan.lower()!='unknown' else None,
                        'Configured', label(info.get('version')))]
        except errors as exc:
            missing = not shutil.which('codex') or str(exc).startswith('ChatGPT login required')
            return [row('Codex', 'Not connected' if missing else 'Unknown')]
    if group == 'claude':
        status, plan, models = 'Not connected', None, None
        try:
            models = claude_models(w)
        except errors:
            pass
        cli = shutil.which('claude')
        if cli:
            status = 'Unknown'
            try:
                info = json.loads(subprocess.run([cli, 'auth', 'status'], cwd=w,
                                  capture_output=True, text=True, timeout=8).stdout)
                if info.get('loggedIn') is True:
                    status, plan = 'Connected', label(info.get('subscriptionType'))
                elif info.get('loggedIn') is False:
                    status = 'Not connected'
            except errors:
                pass
        return [row('Claude Code', status, models, plan, 'Task history' if models else None)]
    root = Path(os.environ.get('CREWS_GROK_AUTH_WORKSPACE') or w)
    if not (root/'.grok/credentials.json').is_file():
        return [row('Grok Bot', 'Not connected')]
    try:
        from grok_cli import Client
        Client(w).bots()
        return [row('Grok Bot', 'Connected')]
    except errors:
        return [row('Grok Bot', 'Unknown')]
