"""Explicit per-app directory changes. Never persist credentials or config snapshots."""
import contextlib
import hashlib
import json
import os
import re
import stat
import tomllib
from pathlib import Path
from project_materials import atomic, records
from folder_discovery import discover, default_owner

TARGETS = {
    'codex': ('CODEX_HOME','.codex','config.toml','sandbox_workspace_write','writable_roots'),
    'claude_code': ('CLAUDE_CONFIG_DIR','.claude','settings.json','permissions','additionalDirectories')
}


def unique(pairs):
    if len(dict(pairs)) != len(pairs):
        raise ValueError('Ambiguous JSON settings')
    return dict(pairs)


def parse(agent, raw):
    try:
        text = raw.decode()
        cfg = (tomllib.loads(text) if agent=='codex' else
               json.loads(text, object_pairs_hook=unique)) if raw else {}
        section, key = TARGETS[agent][-2:]
        paths = cfg.get(section,{}).get(key,[])
        if not isinstance(paths,list) or not all(isinstance(p,str) for p in paths):
            raise ValueError()
        return cfg,paths
    except (AttributeError,ValueError,TypeError):
        raise ValueError('Unsupported native configuration. No settings changed.') from None


def read(agent):
    env, directory, name, _, _ = TARGETS[agent]
    parent = Path(os.environ.get(env,Path.home()/directory))
    path = parent/name
    if not parent.is_dir() or parent.resolve()!=parent or path.is_symlink():
        raise ValueError('Unsafe or missing settings directory')
    if path.exists():
        st=path.stat()
        if not stat.S_ISREG(st.st_mode) or st.st_uid!=os.getuid() or st.st_nlink!=1 or st.st_size>4000000:
            raise ValueError('Unsafe native settings file')
        raw=path.read_bytes()
        if not raw:
            raise ValueError('Empty settings file')
    else:
        raw=b''
    cfg,paths=parse(agent,raw)
    return path,raw,cfg,paths


def revision(path,raw):
    return hashlib.sha256(os.fsencode(path)+b'\0'+raw).hexdigest()


def encode(agent,raw,cfg,paths,origin):
    section,key = TARGETS[agent][-2:]
    old=raw.decode()
    existing=key in cfg.get(section,{})
    if paths or origin['key']:
        cfg.setdefault(section,{})[key]=paths
    else:
        cfg[section].pop(key)
        if not cfg[section] and not origin['section']:
            del cfg[section]
    if not cfg and not origin['file']:
        return b''
    if agent=='claude_code':
        new=json.dumps(cfg,ensure_ascii=False,indent=2,allow_nan=False)+('\n' if old.endswith('\n') or not old else '')
    else:
        # Preserve every unrelated TOML line, including comments.
        line='writable_roots = '+json.dumps(paths,ensure_ascii=False)
        header='[sandbox_workspace_write]'
        if not existing and not origin['section']:
            new=old+'\n'+header+'\n'+line+'\n'
        else:
            match=re.search(r'(?m)^\[sandbox_workspace_write\][ \t]*(?:#[^\n]*)?$',old)
            if not match:
                raise ValueError('Custom TOML layout. Edit in Codex.')
            end=old.find('\n[',match.end())
            end=len(old) if end<0 else end+1
            block=old[match.start():end]
            if not existing:
                new=old[:match.end()]+'\n'+line+old[match.end():]
            else:
                entry=re.search(r'(?m)^([ \t]*writable_roots[ \t]*=[ \t]*)(\[.*\])([ \t]*(?:#[^\n]*)?)$',block)
                if not entry:
                    raise ValueError('Complex writable roots. Edit in Codex.')
                if key in cfg.get(section,{}):
                    block=block[:entry.start(2)]+json.dumps(paths,ensure_ascii=False)+block[entry.end(2):]
                else:
                    block=block[:entry.start()]+block[entry.end():].removeprefix('\n')
                start=match.start()
                if section not in cfg and block==header+'\n':
                    block=''
                    if start and old[start-1]=='\n':
                        start-=1
                new=old[:start]+block+old[end:]
    if parse(agent,new.encode())[0]!=cfg:
        raise ValueError('Could not preserve unrelated settings')
    return new.encode()


def enabled():
    return os.environ.get('CREWS_NATIVE_FOLDER_CONTROLS')=='1'


def status(w, result):
    with records(w) as state:
        owners=state.get('native_folders',{})
    rows={r['root']:r for r in result['folders']}
    result['native']={}
    for agent in TARGETS:
        try:
            path,raw,cfg,paths=read(agent)
            managed=owners.get(str(path),{}).get('added',[])
            result['native'][agent]=dict(revision=revision(path,raw),enabled=enabled())
            for item in paths:
                p=Path(item)
                if not p.is_absolute() or any(x.startswith('.') for x in p.parts):
                    continue
                row=rows.setdefault(item,dict(root=item,name=p.name,agents=[],available=p.is_dir() and not p.is_symlink()))
                row.setdefault('native',{})[agent]='managed' if item in managed else 'existing'
            if agent=='codex':
                for item,row in rows.items():
                    row['trusted']=cfg.get('projects',{}).get(item,{}).get('trust_level')=='trusted'
        except (OSError,ValueError,AttributeError):
            result['native'][agent]=dict(enabled=False,error=True)
    for row in rows.values():
        row['default_owner']=default_owner(row['root'])
    def order(row):
        owner=row['default_owner']
        priority={'codex':0,'claude_code':1}.get(owner,2 if row.get('id') else 3)
        return priority,row['name'].casefold()
    result['folders']=sorted(rows.values(),key=order)
    return result


@contextlib.contextmanager
def transaction(w):
    # Roll back only our own bytes if saving ownership or verification fails.
    revert=[]
    try:
        with records(w) as state:
            yield state,revert
    except Exception:
        if revert:
            path,raw,new=revert
            if not path.is_symlink() and (path.read_bytes() if path.exists() else b'')==new:
                if raw:
                    atomic(path,raw)
                elif path.exists():
                    path.unlink()
        raise


def change(w,b):
    agent=b.get('agent')
    target=b.get('path')
    add=b.get('checked')
    if not enabled() or agent not in TARGETS or type(add)!=bool or b.get('confirmed') is not True:
        raise ValueError('Confirm a supported native change')
    if not isinstance(target,str) or not target:
        raise ValueError('Missing folder')
    if default_owner(target)==agent:
        raise ValueError('This app owns the default folder. Its setting is locked.')
    with transaction(w) as (state,revert):
        path,raw,cfg,paths=read(agent)
        if b.get('revision')!=revision(path,raw):
            raise ValueError('Native settings changed. Refresh folders first.')
        all_owners=state.setdefault('native_folders',{})
        section,key=TARGETS[agent][-2:]
        owner=all_owners.setdefault(str(path),dict(added=[],file=bool(raw),section=section in cfg,key=key in cfg.get(section,{})))
        if add:
            roots={r['root'] for r in state.get('agent_folders',{}).values()}
            roots.update(discover(w)[1])
            p=Path(target)
            if (target not in roots or not p.is_dir() or p.resolve()!=p or p in (Path('/'),Path.home())
                    or any(x.startswith('.') for x in p.parts)):
                raise ValueError('Choose a listed, available local folder')
            if target in paths:
                raise ValueError('Existing native settings are preserved')
            paths=paths+[target]
            if target not in owner['added']:
                owner['added'].append(target)
        else:
            if target not in owner['added'] or paths.count(target)!=1:
                raise ValueError('Only entries added here can be removed')
            paths=[v for v in paths if v!=target]
            owner['added'].remove(target)
        new=encode(agent,raw,cfg,paths,owner)
        if not owner['added']:
            del all_owners[str(path)]
        if read(agent)[:2]!=(path,raw):
            raise ValueError('Native settings changed before saving. Refresh first.')
        revert.extend([path,raw,new])
        if new:
            atomic(path,new)
        else:
            path.unlink()
        if read(agent)[3]!=paths:
            raise ValueError('Native verification failed. Refresh and check the app.')
    return {'verified':True,'checked':add}
