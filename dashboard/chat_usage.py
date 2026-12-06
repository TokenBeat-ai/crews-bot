"""One reconciliation projection shared by Task detail and Statistics.

Saved observations are not automatically Task ownership or non-overlap evidence.
No file reads, native calls, price lookup or transcript discovery here.
"""
from datetime import datetime, timezone
from task_chats import links, key

MAX=2**53-1

def reconcile(tasks,saved,claude,at=None, archived=None):
    at=at or datetime.now(timezone.utc)
    sources={};result={}
    for task in tasks:
        tid=task['id']; result[tid]={'sources':[],'confirmed_chats':0,'readable_chats':0,'total_tokens':None,'included_tokens':None}
        task_links=links(task)
        # Retain measured historical Task associations even after the navigation Chat changes.
        for provider,store in [('codex',saved),('claude_code',claude)]:
            for cid,record in store.get('chats',{}).items():
                if tid in record.get('task_ids',[]) and record.get('snapshot'):
                    historical=dict(provider=provider,host='local',kind='chat',id=cid,purpose='Previously recorded Task usage',context='unknown')
                    if not any(key(link)==key(historical) for link in task_links):task_links.append(historical)
        for link in task_links:
            k=key(link);provider=link['provider'];record=None;reason=None
            if link['kind']=='chat':result[tid]['confirmed_chats']+=1
            if provider=='codex' and link['host']=='local' and link['kind']=='chat':
                record=saved.get('chats',{}).get(link['id'])
                if record and tid not in record.get('task_ids',[]):reason='association_missing'
            elif provider=='claude_code' and link['host']=='local' and link['kind']=='chat':
                record=claude.get('chats',{}).get(link['id'])
                if not record and len([l for l in task_links if l['provider']=='claude_code' and l['kind']=='chat'])==1:
                    legacy=claude.get('tasks',{}).get(tid)
                    if legacy:
                        record=dict(legacy,task_ids=[tid])
                        if record.get('snapshot'):record['snapshot']=dict(record['snapshot'],source_id='claude-session:'+link['id'])
                if record and tid not in record.get('task_ids',[]):reason='association_missing'
            else:reason='unsupported_source'
            snapshot=record.get('snapshot') if record else None
            # source_id identifies the measured source, independently of relationship identity.
            source_id=provider+'|'+link['host']+'|'+str((snapshot or {}).get('source_id') or link['kind']+'|'+link['id'])
            s=sources.setdefault(source_id,{'id':source_id,'links':[],'task_ids':[],'snapshot':snapshot,'reasons':[], 'included':False})
            if s['snapshot']!=snapshot:s['reasons'].append('conflicting_source_observations')
            if tid not in s['task_ids']:s['task_ids'].append(tid)
            s['links'].append({'task_id':tid,'key':k,'identity':link['id'],'purpose':link['purpose']})
            if source_id not in result[tid]['sources']:result[tid]['sources'].append(source_id)
            if snapshot:result[tid]['readable_chats']+=1
            reasons=s['reasons']
            if reason:reasons.append(reason)
            if not snapshot:reasons.append('missing_usage' if not reason else reason)
            if record and record.get('error'):reasons.append('update_failed')
            if record and any(owner!=tid for owner in record.get('task_ids',[])):reasons.append('shared_source_association')
            if snapshot:
                try:
                    stamp=datetime.fromisoformat(snapshot['captured_at'].replace('Z','+00:00'))
                    if stamp.tzinfo is None or (at-stamp).total_seconds()>86400 or stamp>at:reasons.append('stale_observation')
                except (ValueError,KeyError,TypeError):reasons.append('unknown_observation_time')
                value=snapshot.get('usage',{}).get('total_tokens')
                if type(value) is not int or not 0<=value<=MAX:reasons.append('missing_tokens')
                if set(snapshot.get('warnings',[])) & {'discontinuity','incomplete_tail','missing_components'}:reasons.append('incomplete_observation')
            evidence=link.get('usage',{})
            if evidence.get('attribution')!='exclusive':reasons.append('ownership_unproven')
            if evidence.get('independent') is not True:reasons.append('overlap_unproven')
            if link.get('context')=='fork':reasons.append('inherited_history')
    for s in sources.values():
        link_keys={l['key'] for l in s['links']}
        for old in archived or []:
            if any(key(l) in link_keys for l in links(old)):
                s['reasons'].append('shared_with_archived_task')
        if len(s['task_ids'])>1:s['reasons'].append('shared_across_tasks')
        s['reasons']=sorted(set(s['reasons']))
        blockers={'missing_usage','missing_tokens','unsupported_source','conflicting_source_observations','inherited_history'}
        s['included']=bool(s['snapshot']) and not (set(s['reasons']) & blockers)
        # Completeness describes missing/currently unreadable usage, not attribution warnings.
        s['partial']=not s['included'] or 'update_failed' in s['reasons'] or 'incomplete_tail' in (s['snapshot'] or {}).get('warnings',[])
    for tid,r in result.items():
        rows=[sources[k] for k in r['sources']];included=[s['snapshot']['usage']['total_tokens'] for s in rows if s['included']]
        if included:r['included_tokens']=sum(included)
        if included:r['total_tokens']=sum(included)
        r['partial']=any(s['partial'] for s in rows)
        if (r['included_tokens'] or 0)>MAX:r['total_tokens']=r['included_tokens']=None
        r['excluded']=[s['id'] for s in rows if not s['included']]
    included=[s['snapshot']['usage']['total_tokens'] for s in sources.values() if s['included']]
    subtotal=sum(included) if included else None
    if subtotal is not None and subtotal>MAX:subtotal=None
    return {'tasks':result,'sources':list(sources.values()),'included_tokens':subtotal,
            'total_tokens':subtotal,'partial':any(s['partial'] for s in sources.values()),
            'notice':'Totals sum available observed usage; missing values are not zero. Repeated sources count once globally. Shared sources can appear under multiple Tasks; their Task totals should not be added together. Warnings and missing data are shown separately. API estimates are not account bills.'}
