(()=>{
 const by=id=>document.getElementById(id);
 const panel=by('author-page');
 panel.innerHTML=`<style>
 #author-page .skill-tools{display:flex;gap:10px;flex-wrap:wrap;margin:16px 0}
 #skill-query{flex:1;min-width:170px}
 #author-page summary{cursor:pointer;overflow-wrap:anywhere}
 #skill-items .skill-row{display:grid;grid-template-columns:minmax(0,1fr) auto;gap:16px;align-items:center;border-bottom:1px solid var(--line);padding:14px 0;overflow-wrap:anywhere}
 #skill-items .skill-row>details{min-width:0;border:0;margin:0;padding:0}
 #skill-items .skill-row>button{position:static;align-self:center;margin:0;transform:none;white-space:nowrap;min-width:96px;line-height:20px;padding:6px 12px}
 #skill-items summary small{display:inline-block;vertical-align:baseline;margin-left:8px}
 #skill-items summary span{display:block;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;margin:3px 0 0 18px}
 #skill-items details[open] summary span{display:none}
 #skill-roots{overflow-wrap:anywhere;margin-bottom:24px}
 :is(#skill-paths,#skill-candidates)>div{display:grid;grid-template-columns:155px minmax(0,1fr) auto;gap:6px 12px;padding:10px 0;border-bottom:1px solid #8884;align-items:baseline}
 :is(#skill-paths,#skill-candidates) code{white-space:normal;font-size:13px}
 @media(max-width:650px){:is(#skill-paths,#skill-candidates)>div{grid-template-columns:1fr auto}:is(#skill-paths,#skill-candidates) code{grid-column:1/-1;grid-row:2}}
 #skill-pages{display:flex;align-items:center;gap:10px;flex-wrap:wrap}
 #author-page .skill-heading{position:relative}
 #skill-help{cursor:help}
 #skill-guide{position:absolute;top:100%;left:0;z-index:20;box-sizing:border-box;width:min(360px,100%);padding:14px 16px;background:var(--surface);color:var(--ink);border:1px solid var(--line);border-radius:10px;box-shadow:0 6px 20px #0002;font:400 14px/1.5 system-ui;letter-spacing:normal;text-transform:none;visibility:hidden}
 .skill-heading:not(.dismissed) #skill-help:is(:hover,:focus)+#skill-guide,.skill-heading:not(.dismissed) #skill-guide:hover{visibility:visible}
 #skill-count{margin-right:auto}
 </style><h2>Skill folders</h2><div id="skill-roots"><div id="skill-paths"></div></div>
 <div id="skill-pending" hidden><strong>Detected folders</strong><p class="muted">Include a folder to list its existing skills here. This does not install any skills.</p><div id="skill-candidates"></div></div>
 <h2 class="skill-heading"><span id="skill-help" tabindex="0" aria-describedby="skill-guide">Skills</span>
 <span role="tooltip" id="skill-guide">A skill is a reusable set of instructions. In Coordinator, describe your task or name a skill. You can ask one agent to use another agent’s skill.<br><br>Review the suggested skill and agent before you confirm. The agent receives the instructions, but may need additional tools or files.</span></h2>
 <div class="skill-tools"><select id="skill-agent" aria-label="Skill source"><option>All sources</option><option>Codex</option><option>Claude Code</option><option>Agent Skills (.agents)</option><option>Grok Bot</option></select>
 <select id="skill-folder" aria-label="Filter by folder"></select>
 <input type="search" id="skill-query" placeholder="Search name or description" aria-label="Search skills"><button id="skill-scan">Refresh</button></div>

 <p class="muted" id="skill-note"></p>
 <div id="skill-pages"><span id="skill-count" role="status"></span><button id="skill-prev">Previous</button><button id="skill-next">Next</button></div><div id="skill-items"></div>`;
 const add=(parent,tag,value)=>{const el=document.createElement(tag);el.textContent=value;parent.append(el);return el};
 let data,page=0;
 const size=10,source=()=>by('skill-agent').value.replace('Agent Skills (.agents)','Shared');
 const folders=()=>data.folders.filter(f=>source()==='All sources'||f.agent===source());
 function setup(){
   if(!data)return;
   const sel=by('skill-folder'),old=sel.value;
   sel.replaceChildren(new Option('All folders',''));
   for(const f of folders().filter(f=>!f.path.endsWith('/.system')))sel.add(new Option(f.path,f.path));
   if([...sel.options].some(o=>o.value===old))sel.value=old;
   sel.hidden=sel.options.length<=2;
   page=0;render();
 }
 function render(){
   if(!data)return;
   const agent=source(),remote=agent==='Grok Bot',folder=by('skill-folder').value;
   const roots=by('skill-paths'),items=by('skill-items');
   roots.replaceChildren();items.replaceChildren();
   by('skill-query').hidden=remote;
   by('skill-note').textContent=remote?'Grok Bot can use skills from other folders. This connection does not report its own skill directory.':agent==='Shared'?'Codex reads this folder across projects. Other agents may use different folders.':agent==='Codex'?'Personal and built-in skills are grouped under Codex.':'Ask Coordinator by skill name. No path needed.';
   for(const f of data.folders.filter(f=>!f.path.endsWith('/.system'))){
     if(f.agent==='Shared')continue;
     const row=add(roots,'div','');
     add(row,'strong',f.agent);
     add(row,'code',f.path);
     add(row,'span',f.available?data.items.filter(x=>x.locations.some(l=>l.agent===f.agent)).length+' skills':'Not found');
   }
   const pending=by('skill-candidates');
   pending.replaceChildren();
   by('skill-pending').hidden=!data.pending.length;
   for(const f of data.pending){
     const row=add(pending,'div','');
     add(row,'strong',f.agent==='Shared'?'Agent Skills (.agents)':f.agent);
     add(row,'code',f.path);
     const button=add(row,'button','Include folder');
     button.onclick=()=>scan(f.id);
   }
   const remoteRow=add(roots,'div','');
   add(remoteRow,'strong','Grok Bot');add(remoteRow,'code','Skill directory not reported');add(remoteRow,'span','—');
   const user=data.folders.find(f=>f.agent==='Shared');
   if(user){
     const local=data.items.filter(x=>x.locations.some(l=>l.agent==='Shared'));
     const row=add(roots,'div','');
     add(row,'strong','Agent Skills (.agents)');add(row,'code',user.path);add(row,'span',local.length+(local.length===1?' skill':' skills'));

   }
   const q=by('skill-query').value.toLowerCase().trim().split(/\s+/);
   const matches=data.items.filter(x=>x.locations.some(l=>(agent==='All sources'||l.agent===agent)&&(!folder||l.path.startsWith(folder+'/')))&&q.every(word=>(x.name+' '+x.description).toLowerCase().includes(word)));
   const start=page*size;
   by('skill-count').textContent=remote?'Inventory unavailable':matches.length?(start+1)+'–'+Math.min(start+size,matches.length)+' of '+matches.length+' skills':'No matches';
   by('skill-prev').disabled=!page;by('skill-next').disabled=start+size>=matches.length;
   by('skill-prev').hidden=by('skill-next').hidden=matches.length<=size;
   for(const x of matches.slice(start,start+size)){
     const row=add(items,'div','');row.className='skill-row';
     const detail=add(row,'details',''),summary=add(detail,'summary','');
     const location=x.locations.find(l=>folder?l.path.startsWith(folder+'/'):l.agent===agent)||x.locations[0];
     const agents=[...new Set(x.locations.map(l=>l.agent==='Shared'?'Agent Skills (.agents)':l.agent))];
     add(summary,'strong',x.name);
     add(summary,'small',agents.join(' / ')).className='muted';
     add(summary,'span',x.description).className='muted';
     add(detail,'p',x.description);
     if(data.items.some(y=>y!==x&&y.name===x.name))add(detail,'div','Same name, different file');
     const path=add(detail,'code',location.path);
     const copy=add(row,'button','Copy path');
     copy.title=location.path;
     copy.onclick=async()=>{
       try{
         await navigator.clipboard.writeText(location.path);
         copy.textContent='Copied';
         setTimeout(()=>{copy.textContent='Copy path'},1800);
       }catch{
         detail.open=true;
         const range=document.createRange();range.selectNodeContents(path);
         const selection=window.getSelection();selection.removeAllRanges();selection.addRange(range);
         copy.textContent='Press ⌘C';
       }
     };
   }
 }
 async function scan(id){
   by('skill-count').textContent='Reading local skill directories…';
   try{const r=await fetch('/skills',{method:'POST',headers:{'Content-Type':'application/json','X-Dashboard-Token':'__ACTION_TOKEN__'},body:JSON.stringify(id?{action:'approve_folder',id}:{action:'catalog'})});if(!r.ok)throw Error();data=await r.json();setup()}
   catch{by('skill-count').textContent='Could not read skill directories. Refresh to retry.'}
 }
 const help=by('skill-help'),heading=help.parentElement;
 help.onfocus=help.onpointerenter=()=>heading.classList.remove('dismissed');
 help.onclick=()=>{heading.classList.remove('dismissed');help.focus()};
 document.addEventListener('keydown',e=>{if(e.key==='Escape')heading.classList.add('dismissed')});
 by('skill-prev').onclick=()=>{page--;render()};by('skill-next').onclick=()=>{page++;render()};
 by('skill-query').oninput=by('skill-folder').onchange=()=>{page=0;render()};
 by('skill-agent').onchange=()=>{by('skill-folder').value='';setup()};by('skill-scan').onclick=()=>scan();
 function route(){if(location.hash==='#skills'&&!data)scan()}
 window.addEventListener('hashchange',route);route();
})();
