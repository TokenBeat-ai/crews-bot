"""Read directory metadata only. Discovery never grants cross-agent access."""
import json
import os
import platform
import re
from pathlib import Path

BUILTINS = {'codex':'Codex', 'claude_code':'Claude Code', 'grok_bot':'Grok Bot'}


def config(p):
    try:
        if p.is_symlink() or not p.is_file():
            return {}
        obj = json.loads(p.read_text())
        return obj if isinstance(obj, dict) else {}
    except (ValueError, OSError):
        return {}


def registry(w):
    names = dict(BUILTINS)
    roots = []
    def add(key, label, paths):
        if not isinstance(key, str) or not re.fullmatch('[a-z][a-z0-9_-]{0,63}',key):
            return
        names.setdefault(key, label if isinstance(label,str) and label else key)
        if isinstance(paths, list):
            roots.extend((key,p,'Registered folder') for p in paths if isinstance(p,str))
    # New integrations may declare roots before their first managed task.
    for key, item in config(w/'agents.json').items():
        if isinstance(item,dict):
            add(key,item.get('name'),item.get('folders',[]))
    for task in config(w/'tasks.json').get('tasks',[]):
        for a in task.get('execution',{}).get('attempts',[]):
            key = a.get('provider')
            if key and key not in BUILTINS:
                info = a.get(key,{})
                add(key,a.get('display_name'),[info.get('workspace_root'),info.get('default_folder')])
    return names,roots


def saved_projects(codex):
    """Read only the project roots catalog, never thread contents."""
    import sqlite3
    from contextlib import closing
    for db in sorted(codex.glob('state_*.sqlite'),reverse=True):
        if db.is_symlink() or not db.is_file():
            continue
        try:
            with closing(sqlite3.connect(db.as_uri()+'?mode=ro',uri=True,timeout=.2)) as conn:
                return [r[0] for r in conn.execute('SELECT path FROM project_roots') if isinstance(r[0],str)]
        except sqlite3.Error:
            continue
    return None


def default_owner(path):
    documents=Path.home()/'Documents'
    return {str(documents/'Codex'):'codex',
            str(documents/'ClaudeProjects'):'claude_code'}.get(path)


def discover(w):
    names, roots = registry(w)
    home = Path.home()
    codex = Path(os.environ.get('CODEX_HOME',home/'.codex'))
    state=config(codex/'.codex-global-state.json')
    saved=saved_projects(codex)
    base=home/'Documents'/'Codex'
    for k, paths in state.items():
        if saved is None and 'electron-saved-workspace-roots' in k and isinstance(paths,list):
            roots.extend(('codex',p,'Saved project') for p in paths if isinstance(p,str))
        if 'thread-workspace-root-hints' in k and isinstance(paths,dict) and str(base) in paths.values() and base.is_dir():
            roots.append(('codex',str(base),'Chat files'))
    roots.extend(('codex',p,'Saved project') for p in (saved or []))
    claude = Path(os.environ.get('CLAUDE_CONFIG_DIR',home/'.claude'))
    extra = config(claude/'settings.json').get('permissions',{}).get('additionalDirectories',[])
    if isinstance(extra,list):
        roots.extend(('claude_code',p,'Additional directory') for p in extra if isinstance(p,str))
    parent=home/'Documents'/'ClaudeProjects'
    projects=config(Path(str(claude)+'.json')).get('projects',{})
    if isinstance(projects,dict) and parent.is_dir():
        for path,entry in projects.items():
            if Path(path).parent==parent and isinstance(entry,dict) and entry.get('hasTrustDialogAccepted'):
                roots.append(('claude_code',str(parent),'Projects location'))
                break  # The parent represents this collection. Do not enumerate its projects.
    found = {}
    for key,path,kind in roots:
        try:
            p = Path(path).expanduser()
            if not p.is_absolute() or p.is_symlink() or p.resolve()!=p or p in (home,Path('/')):
                continue
            if any(x.startswith('.') or not x.isprintable() for x in p.parts):
                continue
            found.setdefault(str(p),{})[key]=kind
        except (RuntimeError,OSError):
            continue
    return names,found


def matrix(w, rows):
    names, found = discover(w)
    by_path = {r['root']:r for r in rows}
    for path, owners in found.items():
        p = Path(path)
        row = by_path.setdefault(path,dict(root=path,name=p.name,agents=[],available=p.is_dir() and os.access(p,os.R_OK|os.X_OK)))
        row['owners']=owners
    device=device_status(w)
    proof=read_proof(w)
    return dict(agents=names,folders=list(by_path.values()),grok_device=device,
                local_read_checked=proof.get('time') if proof and proof.get('device')==platform.node() else None)


def read_proof(w):
    """Only show a positive test result for three matching sample responses."""
    import hashlib
    data = config(w/'project-materials'/'read-proof.json')
    values = data.get('values')
    if not isinstance(values, dict) or set(values)!=set(BUILTINS):
        return {}
    line = values['codex']
    if not isinstance(line,str) or not line or any(v!=line for v in values.values()):
        return {}
    if hashlib.sha256((line+'\n').encode()).hexdigest()!=data.get('sha256'):
        return {}
    if not all(isinstance(data.get(k),str) for k in ('file','time')):
        return {}
    return data


def device_status(w):
    # A dated observation from the device's own settings, never inferred from a task.
    from datetime import datetime
    item=config(w/'project-materials'/'grok-device.json')
    if item.get('device')!=platform.node() or item.get('mode') not in ('always','ask','never'):
        return {}
    try:
        checked=datetime.fromisoformat(item['checked'])
        if not checked.tzinfo or checked>datetime.now().astimezone():
            return {}
    except (KeyError,ValueError,TypeError):
        return {}
    return dict(mode=item['mode'],checked=checked.isoformat(timespec='minutes'))
