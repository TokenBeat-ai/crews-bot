"""Read local skill metadata only. No installation or execution."""
from pathlib import Path
import re
import os


import hashlib
import json


def discover(workspace, home=None):
    home = Path(home or Path.home())
    codex = Path(os.environ.get('CODEX_HOME') or home/'.codex') if home == Path.home() else home/'.codex'
    claude = Path(os.environ.get('CLAUDE_CONFIG_DIR') or home/'.claude') if home == Path.home() else home/'.claude'
    found = []
    for agent, root in [('Codex', codex/'skills'), ('Claude Code', claude/'skills'),
                        ('Shared', home/'.agents/skills')]:
        if not root.is_absolute() or not root.is_dir():
            continue
        system = root/'.system'
        key = json.dumps([agent, str(root), str(root.resolve()),
                          str(system.resolve()) if agent == 'Codex' else None])
        uid = hashlib.sha256(key.encode()).hexdigest()
        found.append(dict(agent=agent, path=str(root), id=uid,
                          approved=workspace is None or marker(workspace, uid).is_file()))
    return found


def marker(workspace, uid):
    return Path(workspace)/'.skill-folders'/uid


def approve(workspace, uid, home=None):
    if not any(f['id'] == uid for f in discover(workspace, home)):
        raise ValueError('Folder changed. Refresh Skills.')
    path = marker(workspace, uid)
    path.parent.mkdir(exist_ok=True)
    path.touch(exist_ok=True)


def catalog(home=None, *, workspace=None):
    found = discover(workspace, home)
    roots = []
    for f in found:
        if f['approved']:
            root = Path(f['path'])
            roots.append((f['agent'], root))
            if f['agent'] == 'Codex':
                roots.append(('Codex', root/'.system'))
    items, folders = {}, []
    for agent, root in roots:
        folder = dict(agent=agent, path=str(root), count=0, available=root.is_dir())
        folders.append(folder)
        for path in sorted(root.glob('*/SKILL.md')):
            try:
                target = path.resolve(strict=True)
                if target.name != 'SKILL.md' or not target.is_file(): continue
                with target.open('rb') as f:
                    header = f.read(32768).decode('utf-8-sig', errors='replace').replace('\r\n','\n')
                parts = re.split(r'(?m)^---[ \t]*$', header, maxsplit=2)
                if len(parts)!=3 or parts[0].strip(): continue
                def field(key):
                    m = re.search(r'(?m)^'+key+r':[ \t]*(.*(?:\n[ \t]+.*)*)',parts[1])
                    return re.sub(r'\s+',' ',re.sub(r'^[>|][-+]?\s*','',m[1].strip())).strip("'\"") if m else ''
                name, description = field('name'), field('description')
                if not name or not description: continue
                item = items.setdefault(str(target),dict(name=name,description=description[:1600],file=str(target),locations=[]))
                item['locations'].append(dict(agent=agent,path=str(path)))
                folder['count']+=1
            except (OSError, RuntimeError): continue
    return dict(pending=[f for f in found if not f['approved']], folders=folders,items=sorted(items.values(),key=lambda x:x['name'].casefold()))


def lookup(data, names):
    results = []
    for name in names:
        matches = [x for x in data['items'] if x['name'].casefold() == name.casefold()]
        results.append(dict(name=name, candidates=matches,
                            status='ask' if len(matches)>1 else 'found' if matches else 'missing'))
    return results


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument('--workspace', required=True, type=Path)
    parser.add_argument('names', nargs='*')
    args = parser.parse_args()
    data = catalog(workspace=args.workspace)
    print(json.dumps(lookup(data, args.names) if args.names else data, ensure_ascii=False))
