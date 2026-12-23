"""Host-neutral JSON stdin entry for My Day. No scheduler or Dashboard server."""
import argparse
import json
import sys
from pathlib import Path

skill = Path(__file__).resolve().parents[1]
cli = argparse.ArgumentParser()
cli.add_argument('--database', type=Path)
args = cli.parse_args()
config = skill / 'installation.json'
tasks = []
if args.database:
    path = args.database
    code = skill.parents[1] / 'dashboard'
    if config.exists():
        root = Path(json.loads(config.read_text())['root'])
        code = Path(json.loads((root / 'installation.json').read_text())['current']) / 'dashboard'
        if path.resolve()==(root/'workspace/dashboard.myday.sqlite').resolve():
            cli.error('Use the registered workspace without --database.')
else:
    root = Path(json.loads(config.read_text())['root'])
    code = Path(json.loads((root / 'installation.json').read_text())['current']) / 'dashboard'
    path = root / 'workspace/dashboard.myday.sqlite'
    tasks = json.loads((root / 'workspace/tasks.json').read_text())['tasks']
if not (code / 'my_day.py').exists():
    code = skill / 'scripts'
sys.path.insert(0, str(code))
from my_day import store
request=json.load(sys.stdin)
if request['op'] not in ('view','range','series','skip','remove_series','capture','undo'):
    cli.error('Unsupported personal planning action')
print(json.dumps(store(path,request,tasks),ensure_ascii=False))
