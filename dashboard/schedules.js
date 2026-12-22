// Only loaded by the local server when explicitly enabled.
(()=>{
 const link=text('a','Schedule'), page=text('section','');
 link.id='schedules-link'; link.href='#schedule'; page.id='schedules-page';
 el('usage-link').before(link); el('usage-page').before(page);
 document.head.append(text('style',`
 #schedules-page article{display:block;background:var(--surface);border:1px solid var(--line);border-radius:14px;margin:14px 0;padding:20px}
 #schedules-page .controls{display:flex;flex-wrap:wrap;gap:10px;align-items:center;margin:12px 0}
 #schedules-page select,#schedules-page input{max-width:100%;padding:7px;border-radius:7px}
 #schedules-page label{display:block;margin:10px 0}
 #schedules-page summary{cursor:pointer}
 #schedules-page a{color:var(--accent);overflow-wrap:anywhere}
 #schedules-page input[type=checkbox]{width:18px;height:18px;vertical-align:middle;accent-color:var(--accent)}
 #schedules-page .brief-item{border-top:1px solid var(--line);padding-top:12px;margin-top:16px}
 `));
 if(window.schedulePreview){
   el('owner').textContent='Local preview · Tasks are read-only. Schedule changes stay in this preview.';
 }
 const byId=id=>tasks.find(t=>t.id===id);
 const label=id=>id+' · '+(byId(id)?.title||'Unavailable');
 const controls=(...nodes)=>{const x=text('div','','controls');x.append(...nodes);return x};
 function button(title,fn,cls=''){const b=text('button',title,cls);b.type='button';b.onclick=fn;return b}
 function select(options,value){
   const x=text('select','');
   for(const [k,v] of options)x.add(new Option(v,k,false,k===value));
   return x;
 }
 function field(name,input){const l=text('label',name+' ');l.append(input);return l}
 function chat(id,name){const a=text('a',name);a.href='codex://threads/'+id;return a}
 const local=t=>t?new Date(t).toLocaleString():'Not recorded';
 const related=r=>[...new Set([...r.via,r.direct].filter(Boolean))];
 let model,busy=false;
 const notice=text('p','','notice');notice.setAttribute('role','status');
 async function load(op='view',extra={}){
   if(busy)return;
   busy=true;
   try{
     const res=await fetch('/schedules',{method:'POST',headers:{'X-Dashboard-Token':'__ACTION_TOKEN__','Content-Type':'application/json'},body:JSON.stringify({op,...extra})});
     const result=await res.json();
     if(!res.ok)throw Error(result.error);
     model=result;draw();badges();
   }catch(e){notice.hidden=false;notice.textContent=e.message;page.prepend(notice)}
   finally{busy=false}
 }
 function badges(){
   for(const a of el('tasks').querySelectorAll('[data-task-id]')){
     a.querySelector('.schedule-count')?.remove();
     const rows=model.rows.filter(r=>related(r).includes(a.dataset.taskId));
     if(!rows.length)continue;
     const d=text('details','','schedule-count');d.append(text('summary','Schedules · '+rows.length));
     for(const r of rows){
       const x=text('a',r.name+' · '+r.status);x.href='#schedule?focus='+encodeURIComponent(r.id);
       d.append(text('p',''));d.lastChild.append(x);
     }
     a.append(d);
   }
 }
 new MutationObserver(()=>{if(model)badges()}).observe(el('tasks'),{childList:true});
 function openTask(id){
   el('filter').value=el('type').value='all';el('search').value='';render();
   location.hash='#progress';switchPage();
   const a=[...el('tasks').querySelectorAll('[data-task-id]')].find(x=>x.dataset.taskId===id);
   if(a){const d=a.querySelector('details');if(d)d.open=true;a.scrollIntoView({block:'center'})}
 }
 let all=false;
 function today(){
   const complete=model.items.filter(x=>x.done).length;
   page.append(text('h2',new Date(model.day+'T12:00:00').toLocaleDateString('en-US',{weekday:'long',month:'long',day:'numeric',year:'numeric'})));
   if(!model.items.length){
     if(!model.error)page.append(text('p','Nothing scheduled for today.','muted'));
     return;
   }
   const box=text('article','');
   page.append(box);
   box.append(text('h3',model.items.length?'My to-do list · '+complete+' of '+model.items.length+' done':'My to-do list'));

   for(const item of model.items){
     const row=text('div','','brief-item'), check=text('input','');
     check.type='checkbox';check.checked=item.done;
     check.onchange=()=>{check.checked=item.done;load('check',{day:model.day,key:item.key,done:!item.done})};
     const name=text('label','');name.append(check,document.createTextNode(' '+item.title));
     if(item.done)name.style.textDecoration='line-through';
     row.append(name);
     const actions=controls();
     if(item.at)actions.append(text('span',new Date(item.at).toLocaleTimeString([],{hour:'2-digit',minute:'2-digit'})+' · '+item.source));
     if(item.chat)actions.append(chat(item.chat,'Open chat ↗'));
     for(const id of item.tasks)actions.append(button('Open task '+id,()=>openTask(id)));
     row.append(actions);box.append(row);
   }
   box.append(text('small','Checking an item changes only today’s list. Tasks and future runs stay unchanged.','muted'));
 }
 function cadence(rule){
   const parts=Object.fromEntries((rule||'').replace(/^RRULE:/,'').split(';').map(s=>s.split('=')));
   if(!parts.FREQ)return 'Schedule unavailable';
   return [parts.INTERVAL>1?'Interval '+parts.INTERVAL:null,parts.FREQ,parts.BYDAY,parts.BYMONTHDAY?'Day '+parts.BYMONTHDAY:null,parts.BYHOUR?parts.BYHOUR.padStart(2,'0')+':'+(parts.BYMINUTE||'0').padStart(2,'0'):null].filter(Boolean).join(' · ');
 }
 function draw(){
   notice.textContent=model.error||'';
   const tabs=text('div','','usage-switch');
   tabs.setAttribute('role','tablist');tabs.setAttribute('aria-label','Schedule view');
   for(const [name,value] of [['Today',false],['All Schedules',true]]){
     const b=button(name,()=>{all=value;draw();page.querySelector('[aria-selected=true]').focus()});
     b.setAttribute('role','tab');b.setAttribute('aria-selected',String(all===value));
     b.tabIndex=all===value?0:-1;
     b.onkeydown=e=>{
       if(['ArrowLeft','ArrowRight','Home','End'].includes(e.key)){
         e.preventDefault();all=e.key==='Home'?false:e.key==='End'?true:!all;
         draw();page.querySelector('[aria-selected=true]').focus();
       }
     };
     tabs.append(b);
   }
   page.replaceChildren(tabs,notice);
   notice.hidden=!model.error;
   if(!all){today();return}
   if(!model.rows.length&&!model.error)page.append(text('p','No schedules found.','muted'));
   for(const r of model.rows){
       const a=text('article','');page.append(a);
       a.append(text('small',r.kind==='heartbeat'?'Heartbeat · Same chat':r.kind==='cron'?'Cron · New chat per run':'Unknown type'),
         text('h3',r.name+' · '+r.status),text('p',cadence(r.rrule)),
         text('p','Next run · '+(r.status==='ACTIVE'&&r.next_run_at?local(r.next_run_at):'Not scheduled')+'   /   Last run · '+local(r.last_run_at)));
       if(r.chat)a.append(chat(r.chat,'Open source chat ↗'));
       for(const id of related(r))a.append(controls(text('span',r.via.includes(id)?'Via chat':'Direct'),button(label(id),()=>openTask(id))));
       const x=select([['','No direct link'],...tasks.map(t=>[t.id,label(t.id)])],r.direct||'');
       const manage=text('details','');manage.append(text('summary',r.direct?'Change task link':'Link a task'),controls(field('Direct task link',x),button('Save link',()=>load('link',{schedule:r.id,task:x.value}))));a.append(manage);
       if(r.kind==='cron'||r.runs.length){
         const d=text('details','');d.append(text('summary','Recent runs · '+r.runs.length));
         for(const run of r.runs)d.append(controls(text('span',local(run.at)+' · '+run.status),run.id?chat(run.id,'Open run ↗'):text('span','No thread available')));
         a.append(d);
       }
       if(new URLSearchParams(location.hash.split('?')[1]).get('focus')===r.id)a.scrollIntoView({block:'center'});
   }
 }
 window.refreshSchedules=()=>load();
 function enter(){all=location.hash.includes('?focus=');load()}
 switchPage();enter();
 window.addEventListener('hashchange',()=>{if(!page.hidden)enter()});
 setInterval(async()=>{
   if(!page.hidden&&!busy&&!document.hidden&&!page.querySelector('details[open]')){
     try{
       const res=await fetch('/schedules',{method:'POST',headers:{'X-Dashboard-Token':'__ACTION_TOKEN__','Content-Type':'application/json'},body:JSON.stringify({op:'view'})});
       if(res.ok){
         const result=await res.json();
         if(!busy&&!page.querySelector('details[open]')&&JSON.stringify(result)!==JSON.stringify(model)){
           model=result;draw();badges();
         }
       }
     }catch{notice.textContent='Local service unavailable. Refresh the dashboard to retry.'}
   }
 },60000);
 window.addEventListener('focus',()=>{if(!page.hidden&&!page.querySelector('details[open]'))load()});
})();
