"""Copied daily records are references, never implicit execution authorization."""
import json
from pathlib import Path

def imported_ids(workspace):
    marker=Path(workspace)/'.source-snapshot.json'
    return set(json.loads(marker.read_text())['task_ids']) if marker.exists() else set()

def require_local(workspace,task_id):
    if task_id in imported_ids(workspace):
        raise ValueError('This task was copied from your daily workspace. Continue it in its original Chat; copied records cannot dispatch native work.')
