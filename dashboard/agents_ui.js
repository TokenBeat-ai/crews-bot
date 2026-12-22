(()=>{
 const panel=document.getElementById('agents-page');
 panel.innerHTML=`<style>
 #agents-page .agent-table{position:relative;background:var(--surface);border:1px solid var(--line);border-radius:12px;margin-top:18px}
 #agents-page .agent-grid{display:grid;grid-template-columns:1.15fr 1fr 1.25fr 1fr;align-items:center;gap:14px;padding:14px 16px;border-bottom:1px solid var(--line);overflow-wrap:anywhere}
 #agents-page .agent-grid:first-child{font-size:13px;color:var(--muted);background:var(--paper);border-radius:12px 12px 0 0}
 #agents-page .agent-grid:last-child{border-bottom:0}
 #agents-page small{display:block;color:var(--muted);font-weight:400}
 #agent-status-label{cursor:help;text-decoration:underline dotted;text-underline-offset:4px;width:fit-content}
 #agent-status-guide{position:absolute;visibility:hidden;top:42px;left:23%;z-index:10;width:min(345px,72%);padding:14px;background:var(--surface);color:var(--ink);border:1px solid var(--line);border-radius:10px;box-shadow:0 6px 20px #0002;line-height:1.55}
 #agent-status-label:not(.dismissed):is(:hover,:focus)+#agent-status-guide,#agent-status-label:not(.dismissed)+#agent-status-guide:hover{visibility:visible}
 #agents-page [data-status=Connected]{color:var(--green);font-weight:600}
 @media(max-width:650px){
 #agents-page .agent-grid{grid-template-columns:1fr 1fr;gap:10px;padding:12px}
 #agents-page .agent-grid:first-child span:nth-last-child(-n+2){display:none}
 #agents-page .agent-grid span[data-label]::before{content:attr(data-label);display:block;color:var(--muted);font-size:11px}
 #agent-status-guide{left:auto;right:4px;width:min(345px,96%)}}
 </style><h2>Agents</h2>
 <div class="agent-table"><div class="agent-grid"><span>Agent</span>
 <span id="agent-status-label" tabindex="0" aria-describedby="agent-status-guide">Status</span>
 <span id="agent-status-guide" role="tooltip">Status shows account access, not task activity.<br>
 <b>Connected</b> — Account access confirmed.<br>
 <b>Not connected</b> — Setup or sign-in is missing.<br>
 <b>Unknown</b> — Account access could not be verified.<br>
 <b>Checking…</b> — Verification is in progress.</span>
 <span>Model</span><span>Plan</span></div></div>
 <p class="muted">A dash means no information was reported.</p>`;
 const table=panel.querySelector('.agent-table'),label=document.getElementById('agent-status-label');
 label.onfocus=label.onpointerenter=label.onclick=()=>label.classList.remove('dismissed');
 document.addEventListener('keydown',e=>{if(e.key==='Escape')label.classList.add('dismissed')});
 const add=(parent,tag,text)=>{const n=document.createElement(tag);n.textContent=text;parent.append(n);return n};
 const groups=[['codex','Codex'],['claude','Claude Code'],['grok','Grok Bot']];
 const cacheMs=30*60*1000;
 const rows=new Map();
 function createRow(title){
   const line=add(table,'div','');line.className='agent-grid';
   const name=add(line,'strong',title),status=add(line,'span','Checking…');
   const model=add(line,'span','—'),plan=add(line,'span','—');
   model.dataset.label='Model';plan.dataset.label='Plan';
   return {name,status,model,plan};
 }
 async function load(group,title,force=false){
   if(!rows.has(group))rows.set(group,createRow(title));
   const row=rows.get(group), now=Date.now();
   if(row.loading || (!force && row.expiresAt>now && row.expiresAt-now<=cacheMs))return;
   row.loading=true;
   row.expiresAt=0;
   const {name,status,model,plan}=row;
   try{
     const res=await fetch('/agents',{method:'POST',headers:{'Content-Type':'application/json','X-Dashboard-Token':'__ACTION_TOKEN__'},body:JSON.stringify({group})});
     if(!res.ok)throw Error();
     const [x]=await res.json();
     status.dataset.status=status.textContent=x.status;
     name.textContent=title;
     if(x.version)add(name,'small',x.version);
     model.textContent=x.model||'—';
     if(x.model&&x.source)add(model,'small',x.source);
     plan.textContent=x.plan||'—';
     row.expiresAt=Date.now()+cacheMs;
   }catch{
     status.dataset.status=status.textContent='Unknown';
     name.textContent=title;
     model.textContent=plan.textContent='—';
   }finally{row.loading=false}
 }
 // The Dashboard button refreshes all agents even from another tab.
 window.refreshAgentStatus=()=>Promise.all(groups.map(([key,title])=>load(key,title,true)));
 function route(){
   if(location.hash.split('?')[0]!=='#agents')return;
   for(const [key,title] of groups)load(key,title);
 }
 window.addEventListener('hashchange',route);route();
})();
