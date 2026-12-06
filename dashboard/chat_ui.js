// Task history and accounting use the same server-side source decisions.
function openChatRelationships(id){
 el('search').value=id;el('filter').value='all';el('type').value='all';render();location.hash='#progress';switchPage();
 requestAnimationFrame(()=>{const a=[...el('tasks').querySelectorAll('article[data-task-id]')].find(a=>a.dataset.taskId===id);if(!a)return;const toggle=a.querySelector('.first-expand');if(toggle&&toggle.getAttribute('aria-expanded')!=='true')toggle.click();a.querySelectorAll('details').forEach(d=>{if(d.classList.contains('chat-history')||d.contains(a.querySelector('.chat-history')))d.open=true});a.scrollIntoView({block:'nearest'})});
}
function chatHistory(parent,t,editable=true){
 const v=t.chat_view;if(!v)return;
 const primary=v.links.find(l=>l.primary);
 const box=text('details','','chat-history');box.append(text('summary',v.confirmed_count+' linked Chats'+(v.unresolved_count?' · '+v.unresolved_count+' unresolved locator(s)':'')+' · Primary: '+(primary?.display_name||'Not set')));
 box.append(text('p','The primary Chat is the default conversation opened for this Task. Task progress and Chat activity are tracked separately.','muted'));
 const feedback=text('p','','chat-feedback');feedback.setAttribute('role','status');box.append(feedback);
 let chatNumber=0,locatorNumber=0;
 for(const l of v.links){const row=text('section','','chat-link');const heading=text('h4',(l.kind==='chat'?'Chat '+(++chatNumber):'Locator '+(++locatorNumber))+' · '+l.display_name);if(l.primary)heading.append(text('span','Primary Chat','chat-primary'));row.append(heading,text('p',(l.role==='execution'?'Execution Chat':'Reference Chat')+' · Activity: '+({running:'Running',idle:'Idle',unknown:'Unknown'}[l.activity]||'Unknown')));
 const record=text('details','');record.append(text('summary','Relationship details'),text('p',l.provider+' · '+l.host+' · '+(l.kind==='chat'?'Chat ':'Bot locator ')+l.id),text('p','Activity observed: '+(l.activity_observation?.observed_at||'Unavailable')),text('p','Activity source: '+(l.activity_observation?.source||'Unavailable')),text('p','Context: '+l.context),text('p','Purpose: '+l.purpose),text('p','Association evidence: '+l.evidence));
 if(l.origin)record.append(text('p','Created from: '+l.origin));if(l.predecessor)record.append(text('p','Predecessor: '+l.predecessor));
 for(const output of l.outputs||[])record.append(text('p','Output reference: '+output));row.append(record);
 const actions=text('div','','chat-actions');
 if(l.provider==='codex'&&l.host==='local'&&l.kind==='chat'){const a=text('a','Open Chat');a.href='codex://threads/'+l.id;actions.append(a)}
 if(editable&&!l.primary){const b=text('button','Set as primary Chat');b.type='button';b.onclick=async()=>{await mutate('/chat-link',{target_task:t.id,operation:'primary',key:l.key,revision:data.tasks_revision});const updated=tasks.find(x=>x.id===t.id);if(updated?.chat_view?.primary===l.key){const message='Primary Chat changed to '+l.display_name+'. No message was sent.';el('sync-status').textContent=message;sessionStorage.setItem('dashboard-feedback',message);openChatRelationships(t.id);requestAnimationFrame(()=>{const a=[...el('tasks').querySelectorAll('article[data-task-id]')].find(a=>a.dataset.taskId===t.id);if(a?.querySelector('.chat-feedback'))a.querySelector('.chat-feedback').textContent=message})}};actions.append(b)}
 row.append(actions);box.append(row)}
 if(!editable){const manage=text('a','Manage Chat relationships in Tasks');manage.href='#progress';manage.onclick=e=>{e.preventDefault();openChatRelationships(t.id)};box.append(manage);parent.append(box);return;}
 box.append(text('p','Changing the primary Chat only changes the default opening link. Replies still go to the bound execution Chat; history and usage stay unchanged.','muted'));
 if(t.reply_view?.unavailable_reason)box.append(text('p','Replies are currently unavailable: '+t.reply_view.unavailable_reason));
 const form=text('details','');form.append(text('summary','Link an existing Chat'));
 const fields={};for(const [name,label,options] of [['provider','Provider',['codex','claude_code','grok_bot']],['kind','Identity type',['chat','bot_locator']],['role','Use',['reference','execution']],['context','Context provenance',['unknown','fresh','fork','handoff']]]){const lab=text('label',label+' '),select=text('select','');for(const option of options){const o=text('option',option);o.value=option;select.append(o)}fields[name]=select;lab.append(select);form.append(lab)}
 for(const [name,label,initial] of [['name','Chat name (if unavailable from provider)',''],['host','Host / account namespace','local'],['id','Verified conversation ID or Bot locator',''],['purpose','Purpose',''],['evidence','Association evidence (required)',''],['origin','Originating Chat / turn (optional)',''],['predecessor','Predecessor (optional)','']]){const labelEl=text('label',label+' '),input=text('input','');input.value=initial;input.setAttribute('aria-label',label);fields[name]=input;labelEl.append(input);form.append(labelEl)}
 const save=text('button','Save relationship');save.type='button';save.onclick=()=>{const link=Object.fromEntries(Object.entries(fields).map(([k,e])=>[k,e.value]));return mutate('/chat-link',{target_task:t.id,operation:'link',link,revision:data.tasks_revision})};form.append(save,text('p','Linking does not authorize usage collection or share execution control. Ask the coordinator to record verified usage ownership and overlap evidence.'));box.append(form);parent.append(box);
}
function sourceObservation(s){
 const box=text('details','','usage-source');box.append(text('summary',(s.included?'Included':'Excluded from totals')+' · '+s.links.map(l=>l.purpose).filter((v,i,a)=>a.indexOf(v)===i).join(' / ')));
 box.append(text('p','Source: '+s.id),text('p','Observed tokens: '+usageNumber(s.snapshot?.usage?.total_tokens)),text('p','Captured: '+(s.snapshot?.captured_at||'Unknown')));
 const u=s.snapshot?.usage;if(u){for(const [label,k] of [['Input','input_tokens'],['Cached input','cached_input_tokens'],['Output','output_tokens']])box.append(text('p',label+': '+usageNumber(u[k])))}
 box.append(text('p','Task references: '+s.task_ids.join(', ')),text('p',s.reasons.length?s.reasons.map(x=>x.replaceAll('_',' ')).join('; '):'Observed source counted once.'));
 if(s.snapshot?.scope)box.append(text('p',s.snapshot.scope));
 if(typeof estimateFor==='function'){const e=estimateFor(s.snapshot);box.append(text('p','Observed API cost estimate: '+(e.parts?'≈ '+money(e.total)+' USD (not a bill)':e.reason||'Unavailable')))}
 return box;
}
function renderChatUsage(){
 const m=data.chat_usage,root=el('usage-cards');root.replaceChildren();el('usage-status').textContent=m.notice;
 const metricKey=el('usage-sort').value;const score=t=>{const ss=m.sources.filter(s=>s.included&&m.tasks[t.id].sources.includes(s.id));if(!ss.length)return -1;const values=ss.map(s=>usageValue(s.snapshot,metricKey));return values.some(v=>v===null||v===undefined)?-1:values.reduce((a,b)=>a+b,0)};
 const ordered=[...tasks].sort((a,b)=>score(b)-score(a));
 for(const t of ordered){const r=m.tasks[t.id],a=text('article','','usage-card tm010-usage');a.dataset.taskId=t.id;
 const head=text('div','','row');head.append(text('span',t.id,'id'),text('span',r.total_tokens===null?'No observed usage':r.partial?'Partial observations':'Observed usage','pill'));a.append(head,text('h3',t.title));
 const total=text('div','','usage-total');total.append(text('b',usageNumber(r.total_tokens)+(r.partial&&r.total_tokens!==null?' (partial)':'')),text('span',' tokens'));a.append(total,text('p','Included sources subtotal: '+usageNumber(r.included_tokens)),text('p',r.readable_chats+' / '+r.confirmed_chats+' confirmed Chats have readable observations. This is not Token completeness.'));
 const sourceRows=m.sources.filter(s=>r.sources.includes(s.id));for(const s of sourceRows)a.append(sourceObservation(s));if(!sourceRows.length)a.append(text('p','No verified Chat source linked.'));
 const included=sourceRows.filter(s=>s.included),estimates=typeof estimateFor==='function'?included.map(s=>estimateFor(s.snapshot)):[];const priced=estimates.filter(e=>e.parts),known=priced.length>0;
 const models=[...new Set(sourceRows.flatMap(s=>s.snapshot?.models||[]))];const cost=text('div','','cost-block');
 for(const [label,value] of [['Model used',models.join(' · ')||'Not recorded'],['Estimated token cost · standard API rates',known?'≈ '+money(priced.reduce((n,e)=>n+e.total,0))+' USD'+(r.partial||priced.length<sourceRows.length?' (partial)':''):'Not available']]){const line=text('div','','model-line');line.append(text('span',label),text('strong',value));cost.append(line)}a.append(cost);

 chatHistory(a,t,false);a.append(text('div','','task-actions'));root.append(a)}
 if(!tasks.length)root.append(text('p','No tasks to display.'));
}
function reconciledStatistics(taskList,groupBy){
 const m=data.chat_usage,groups=new Map();let tokenTotal=0,costTotal=0,tokenSources=0,costSources=0;
 const group=(name,id)=>{if(!groups.has(id))groups.set(id,{name,tasks:0,tokens:0,cost:0,missingTokens:0,missingCost:0});return groups.get(id)};
 for(const src of m.sources){const ts=taskList.filter(t=>src.task_ids.includes(t.id));if(!ts.length)continue;
 const shared=src.task_ids.length>1,name=!src.included?'Unavailable':shared?'Shared across Tasks':groupBy==='type'?(ts[0].work_type||'Uncategorized'):(ts[0].title||ts[0].id);
 const g=group(name,!src.included?'excluded':shared?'shared':groupBy==='type'?name:ts[0].id);g.tasks++;
 if(!src.included){g.missingTokens++;g.missingCost++;continue;}
 g.tokens+=src.snapshot.usage.total_tokens;tokenTotal+=src.snapshot.usage.total_tokens;tokenSources++;
 const estimate=estimateFor(src.snapshot);if(estimate.parts){g.cost+=estimate.total;costTotal+=estimate.total;costSources++;}else g.missingCost++;
 }
 for(const t of taskList.filter(t=>!m.tasks[t.id]?.sources.length)){const g=group(t.title||t.id,t.id);g.tasks++;g.missingTokens++;g.missingCost++;}
 return {groups:[...groups.values()],tokenTotal,costTotal,tokenSources,costSources,sourceCount:m.sources.length,missingTasks:taskList.filter(t=>m.tasks[t.id]?.total_tokens===null).length,taskCount:taskList.length};
}
