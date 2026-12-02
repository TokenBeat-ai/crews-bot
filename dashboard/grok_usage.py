"""Read an explicitly scoped official CSV. Never infer task attribution by time."""
import argparse
import csv
from datetime import datetime, timezone
import hashlib
import io
import json
import os
from pathlib import Path
import tempfile

FIELDS=['Input (w/ Cache Write)','Input (w/o Cache Write)','Cache Read','Output Tokens','Total Tokens']

def summarize(raw, user, day):
    if len(raw)>5_000_000: raise ValueError('export_too_large')
    rows=list(csv.DictReader(io.StringIO(raw.decode('utf-8-sig'))))
    totals={k:0 for k in FIELDS}; labels=set(); count=0; kinds=set();missing=0
    for row in rows:
        if row.get('User')!=user or not row.get('Date','').startswith(day+'T'):continue
        # A service alias identifies Grok billing, not the underlying model.
        if row.get('Model') not in {'grok-bot-default','grok-bot-automation'}:continue
        if all(row.get(k,'') in {'','-'} for k in FIELDS):missing+=1;continue
        values=[]
        for key in FIELDS:
            v=row.get(key,'')
            if not v.isdigit() or int(v)>2**53-1:raise ValueError('invalid_token_count')
            values.append(int(v))
        if sum(values[:4])!=values[4]:raise ValueError('inconsistent_token_total')
        for k,v in zip(FIELDS,values):totals[k]+=v
        labels.add(row['Model']);kinds.add(row['Kind']);count+=1
    if not count:raise ValueError('no_matching_grok_records')
    return {'schema':1,'scope':'account_day','date_utc':day,'captured_at':datetime.now(timezone.utc).isoformat(),
        'source':'Official Cursor Usage CSV','source_sha256':hashlib.sha256(raw).hexdigest(),
        'events':count,'missing_token_events':missing,'tokens':totals,'service_labels':sorted(labels),'billing_categories':sorted(kinds),
        'underlying_model':None,'task_attribution':None,'cost_usd':None,
        'cost_note':'No task cost inferred from included usage, missing prices or account spending.',
        'refresh_mode':'saved_export'}

def save(workspace,raw,user,day,revision=None):
    workspace=Path(workspace); target=workspace/'grok-usage.json'; result=summarize(raw,user,day)
    lock=workspace/'tasks.dashboard.lock'
    fd=os.open(lock,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600);os.close(fd)
    try:
        prior=target.read_bytes() if target.exists() else b''
        if revision is not None and hashlib.sha256(prior).hexdigest()!=revision:raise ValueError('revision_conflict')
        if prior:
            old=json.loads(prior)
            if old['date_utc']>day:raise ValueError('older_period')
            if old['source_sha256']==result['source_sha256']:return old
        with tempfile.NamedTemporaryFile(dir=workspace,delete=False) as f:
            f.write(json.dumps(result,ensure_ascii=False,indent=2).encode());f.flush();os.fsync(f.fileno());tmp=Path(f.name)
        os.replace(tmp,target)
        return result
    finally:lock.unlink(missing_ok=True)

def load(workspace):
    p=Path(workspace)/'grok-usage.json'
    if not p.exists():return None
    try:
        if p.is_symlink() or p.stat().st_size>20000:raise ValueError()
        d=json.loads(p.read_bytes())
        if d['schema']!=1 or d['scope']!='account_day' or set(d['tokens'])!=set(FIELDS):raise ValueError()
        if any(type(v)!=int or not 0<=v<=2**53-1 for v in d['tokens'].values()):raise ValueError()
        if sum(d['tokens'][k] for k in FIELDS[:4])!=d['tokens']['Total Tokens']:raise ValueError()
        return d
    except (ValueError,KeyError,TypeError,OSError):return {'error':'invalid_grok_usage_snapshot'}

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--workspace',required=True,type=Path);p.add_argument('--csv',required=True,type=Path)
    p.add_argument('--user',required=True);p.add_argument('--date',required=True);p.add_argument('--revision')
    a=p.parse_args();d=save(a.workspace,a.csv.read_bytes(),a.user,a.date,a.revision)
    print(json.dumps({'saved':True,'events':d['events'],'scope':d['scope']}))
