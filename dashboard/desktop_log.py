"""Stream only an explicitly registered native log, including host-compressed logs."""
from contextlib import contextmanager
import json
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess
import uuid

@contextmanager
def registered_log(sid, home=None):
    sid=str(uuid.UUID(sid))
    home=Path(home or os.environ.get('CODEX_HOME',str(Path.home()/'.codex'))).resolve()
    db=sqlite3.connect((home/'state_5.sqlite').as_uri()+'?mode=ro',uri=True)
    try:row=db.execute('select rollout_path from threads where id=?',(sid,)).fetchone()
    finally:db.close()
    if not row:raise ValueError('Registered Chat is unavailable')
    path=Path(row[0])
    # The host keeps the original index path when compressing dormant logs.
    # Prefer a live uncompressed log; never scan unrelated transcripts.
    if not path.exists() and not path.is_symlink():path=Path(str(path)+'.zst')
    if path.is_symlink() or not any(path.resolve().is_relative_to(home/x) for x in ('sessions','archived_sessions')):
        raise ValueError('Invalid registered path')
    proc=None
    with path.open('rb') as raw:
        if path.suffix=='.zst':
            executable=shutil.which('zstd')
            if not executable:raise ValueError('Compressed native evidence requires zstd')
            proc=subprocess.Popen([executable,'-d','-q','-c'],stdin=raw,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL)
            stream=proc.stdout
        else:stream=raw
        try:
            yield stream
            if proc and proc.wait(timeout=10)!=0:raise ValueError('Invalid compressed native evidence')
        finally:
            if proc:
                stream.close()
                if proc.poll() is None:proc.kill()
                proc.wait()

def events(sid, home=None, budget=256*1024*1024):
    with registered_log(sid,home) as stream:
        first=stream.readline(65536)
        meta=json.loads(first)
        if meta.get('type')!='session_meta' or meta.get('payload',{}).get('id')!=sid:
            raise ValueError('Identity mismatch')
        used=len(first)
        while True:
            line=stream.readline(budget-used+1)
            if not line:break
            used+=len(line)
            if used>budget:raise ValueError('Native log exceeds read budget')
            if not line.endswith(b'\n'):
                break
            try:event=json.loads(line)
            except ValueError:continue
            if not isinstance(event,dict):continue
            yield event
