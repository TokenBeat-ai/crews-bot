"""Workspace coordinator ownership. Host receipts are explicit, never inferred.

This is concurrency protection for cooperating local clients, not a filesystem
security boundary. Host observation/authorization remains the calling agent's job.
"""
import argparse
from contextlib import contextmanager
from functools import wraps
import fcntl
import hashlib
import json
import os
from pathlib import Path
import tempfile
import threading
import uuid
from datetime import datetime, timezone

_LOCK = threading.RLock()
_LOCAL = threading.local()
_SERVICE = False


def service_process():
    """Only the independent Dashboard server calls this at process startup."""
    global _SERVICE
    _SERVICE = True


def identity(value):
    if not isinstance(value, dict) or value.get('host') != 'local' or value.get('provider') != 'codex':
        raise ValueError('Only verified local Codex Chat identities are supported')
    return dict(provider='codex', host='local', chat_id=str(uuid.UUID(value['chat_id'])))


def read(workspace):
    w = Path(workspace).resolve()
    path = w / 'coordinator-entry.json'
    data = json.loads(path.read_text()) if path.exists() else dict(schema_version=1, workspace=str(w), revision=0, active=None, pending=None, retired=[])
    if data['workspace'] != str(w):
        raise ValueError('Coordinator record belongs to another workspace')
    if data.get('active'):
        identity(data['active']['identity'])
    return data


@contextmanager
def locked(workspace):
    w = Path(workspace).resolve()
    with _LOCK:
        held = getattr(_LOCAL, 'held', set())
        if str(w) in held:
            yield
            return
        with (w / '.coordinator-entry.lock').open('a') as lock:
            os.chmod(lock.name, 0o600)
            fcntl.flock(lock, fcntl.LOCK_EX)
            _LOCAL.held = held | {str(w)}
            try:
                yield
            finally:
                _LOCAL.held = held


def check_writer(workspace):
    data = read(workspace)
    if not data['active'] or _SERVICE:
        return
    actor = os.environ.get('CODEX_THREAD_ID') or os.environ.get('CREWS_COORDINATOR_CHAT_ID')
    if actor != data['active']['identity']['chat_id']:
        raise ValueError('Coordinator ownership changed or caller is unidentified; return to the active coordinator')


@contextmanager
def writer(workspace):
    with locked(workspace):
        check_writer(workspace)
        yield


def guarded(path_is_file=False):
    def decorate(fn):
        @wraps(fn)
        def wrapped(path, *args, **kwargs):
            with writer(Path(path).parent if path_is_file else path):
                return fn(path, *args, **kwargs)
        return wrapped
    return decorate


def save(w, data):
    data['revision'] += 1
    data['updated_at'] = datetime.now(timezone.utc).isoformat()
    with tempfile.NamedTemporaryFile(mode='w', dir=w, delete=False) as f:
        json.dump(data, f, indent=2); f.flush(); os.fsync(f.fileno()); tmp = Path(f.name)
    try:
        os.replace(tmp, Path(w) / 'coordinator-entry.json')
        directory = os.open(w, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(directory)
        finally:
            os.close(directory)
    finally:
        tmp.unlink(missing_ok=True)


def pin_receipt(p, who):
    receipt = p.get('pin', {})
    if receipt.get('state') not in {'confirmed', 'unsupported', 'unavailable', 'failed'}:
        raise ValueError('Explicit pin outcome required')
    if receipt.get('state') == 'confirmed':
        if identity(receipt.get('identity')) != who or not receipt.get('readback_evidence'):
            raise ValueError('Pin needs matching host list readback evidence')
    if receipt.get('baseline') not in {'pinned', 'unpinned', 'unknown'}:
        raise ValueError('Pin baseline required')
    # No reliable user repin event exists: historical product ownership is never
    # enough to automatically remove a pin, including temporary preparation pins.
    provenance = ('preexisting_user_or_unknown' if receipt['baseline'] == 'pinned' else
                  'product_request' if receipt.get('requested_by_product') is True else 'unknown')
    return dict(receipt, provenance=provenance, cleanup='preserve_manual_or_uncertain')


def change(workspace, action, p):
    w = Path(workspace).resolve()
    with locked(w):
        d = read(w)
        who = identity(p['identity'])
        if not p.get('identity_evidence'):
            raise ValueError('Actual host Chat identity evidence required')
        active = d['active']
        if action == 'resolve' and active and active['identity'] != who:
            return dict(d, result='existing_coordinator', may_write=False)
        if p.get('revision') != d['revision']:
            raise ValueError('Coordinator revision conflict; inspect before retry')
        if action == 'resolve':
            if p.get('explicit_start') is not True:
                raise ValueError('Research and executor Chats cannot claim coordination')
            pin = pin_receipt(p, who)
            initial_pin = active.get('initial_pin', active['pin']) if active else pin
            d['active'] = dict(identity=who, identity_evidence=p['identity_evidence'], pin=pin, initial_pin=initial_pin)
        elif action == 'prepare':
            if not active or active['identity'] != who or p.get('authorized_handover') is not True:
                raise ValueError('Only the active coordinator can prepare an authorized handover')
            if d['pending']:
                raise ValueError('Resolve the existing pending handover first')
            target = identity(p['target'])
            if target == who or not p.get('scope'):
                raise ValueError('Different target and explicit handover scope required')
            d['pending'] = dict(id=str(uuid.uuid4()), source=who, target=target, scope=p['scope'],
                                tasks_revision=hashlib.sha256((w / 'tasks.json').read_bytes()).hexdigest(), acknowledged=False)
        elif action in {'acknowledge', 'commit', 'cancel'}:
            pending = d['pending']
            if not pending or p.get('handover_id') != pending['id']:
                raise ValueError('Pending handover does not match')
            if action == 'cancel':
                if who != pending['source']:
                    raise ValueError('Only the active source can cancel')
                d.setdefault('cancelled', []).append(dict(pending, cleanup='preserve_manual_or_uncertain'))
                d['pending'] = None
            else:
                if who != pending['target'] or str(w) != p.get('loaded_workspace') or p.get('loaded_scope') != pending['scope']:
                    raise ValueError('Replacement must acknowledge the exact workspace and scope')
                current_tasks = hashlib.sha256((w / 'tasks.json').read_bytes()).hexdigest()
                if p.get('loaded_tasks_revision') != pending['tasks_revision'] or current_tasks != pending['tasks_revision']:
                    raise ValueError('Task state changed during handover; source must cancel and prepare the current scope again')
                if action == 'acknowledge':
                    pin = pin_receipt(p, who)
                    if pin['state'] != 'confirmed':
                        raise ValueError('Replacement pin must be confirmed before handover')
                    pending.update(acknowledged=True, pin=pin, identity_evidence=p['identity_evidence'])
                else:
                    if not pending['acknowledged']:
                        raise ValueError('Replacement acknowledgment required')
                    # Require fresh readback at commit, not a stale preparation pin.
                    pin = pin_receipt(p, who)
                    if pin['state'] != 'confirmed':
                        raise ValueError('Replacement pin must still be confirmed')
                    d['retired'].append(dict(active, handover_id=pending['id'], cleanup='preserved_unverifiable_user_intervention'))
                    d['active'] = dict(identity=who, identity_evidence=p['identity_evidence'], pin=pin, initial_pin=pending['pin'])
                    d['pending'] = None
        else:
            raise ValueError('Unsupported coordinator operation')
        save(w, d)
        return dict(d, result=action, may_write=d['active']['identity'] == who)


def view(workspace):
    try:
        d = read(workspace)
        active = d['active']
        return dict(state='registered' if active else 'unregistered', revision=d['revision'],
                    url='codex://threads/' + active['identity']['chat_id'] if active else None,
                    pin=active['pin']['state'] if active else 'unknown', handover_pending=bool(d['pending']))
    except (ValueError, KeyError, OSError, TypeError):
        return dict(state='unresolved', url=None, pin='unknown')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--workspace', type=Path, required=True)
    parser.add_argument('action', choices=['inspect', 'resolve', 'prepare', 'acknowledge', 'commit', 'cancel'])
    parser.add_argument('--input', type=Path)
    args = parser.parse_args()
    if args.action == 'inspect':
        result = read(args.workspace)
    else:
        if not args.input: parser.error('--input required')
        result = change(args.workspace, args.action, json.loads(args.input.read_text()))
    print(json.dumps(result, indent=2))
