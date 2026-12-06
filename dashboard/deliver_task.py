#!/usr/bin/env python3
"""Register immutable delivery files, enter In Review, publish and verify. Never accept."""
import argparse
import base64
import json
from pathlib import Path
from task_review import action,basis,ready,version
from execution_records import LIMIT,digest
from grok_dispatch import find
from publish_snapshot import publish


def deliver(workspace,task_id,files,summary,actor='Responsible Agent'):
    w=Path(workspace).resolve()
    original=find(json.loads((w/'tasks.json').read_text()),task_id)
    revision=basis(original)
    if not isinstance(summary,str) or not summary.strip() or len(summary)>6000:raise ValueError('Provide a concise whole-task delivery summary')
    if not files or len(files)>20:raise ValueError('Supply 1–20 delivery files')
    payloads=[]
    for name in files:
        p=Path(name)
        if p.is_symlink() or not p.is_file() or p.stat().st_size>LIMIT:raise ValueError('Delivery must be a bounded regular file')
        raw=p.read_bytes()
        if p.read_bytes()!=raw:raise ValueError('Delivery changed while reading')
        payloads.append({'name':p.name,'content_base64':base64.b64encode(raw).decode()})
    action(w,dict(task_id=task_id,basis=revision,action='register',note=summary,actor=actor,files=payloads))
    task=find(json.loads((w/'tasks.json').read_text()),task_id)
    expected=version(task)
    publish(w/'tasks.json',w/'workflows.json',w/'dashboard.html')
    # Verify published result, not just a successful write.
    import re
    page=(w/'dashboard.html').read_text()
    data=json.loads(re.search(r'<script type="application/json" id="data">(.*?)</script>',page,re.S).group(1))
    shown=find(data,task_id);review=shown['review_view']
    from task_resumption import renewed
    from chat_activity import load,running_links
    pending=bool(running_links(task,w)) and not renewed(task,load(w))
    if (shown['status']!='review' and not pending) or (not review['ready'] and not pending) or review['version']!=expected or review.get('acceptance'):
        raise ValueError('Delivery changed or publication is incomplete; inspect the Task before retrying')
    return {'task_id':task_id,'status':'In Progress' if pending else 'In Review','submitted':True,'delivery_version':expected,'files':[f['name'] for f in payloads],'ready_for_human_acceptance':not pending,'accepted':False}


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--workspace',type=Path,required=True);p.add_argument('--task',required=True)
    p.add_argument('--file',type=Path,action='append',required=True);p.add_argument('--summary',required=True);p.add_argument('--actor',default='Responsible Agent')
    a=p.parse_args()
    print(json.dumps(deliver(a.workspace,a.task,a.file,a.summary,a.actor),ensure_ascii=False))
