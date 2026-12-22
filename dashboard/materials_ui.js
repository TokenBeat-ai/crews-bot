(()=>{
 const el=(tag,text)=>{const n=document.createElement(tag);if(text!==undefined)n.textContent=text;return n},q=id=>document.getElementById(id);
 const page=el('section');page.id='materials-page';page.hidden=true;
 (document.querySelector('main>footer')||document.querySelector('main')).before(page);
 const nav=el('a','Folders');nav.id='materials-link';nav.href='#materials';q('resource-tabs').append(nav);
 let actionToken='__ACTION_TOKEN__'; async function api(body,retry=true){const r=await fetch('/materials',{method:'POST',headers:{'Content-Type':'application/json','X-Dashboard-Token':actionToken},body:JSON.stringify(body)}),v=await r.json();if(r.status===403&&v.code==='stale_action_token'&&v.action_applied===false&&retry){const session=await fetch('/action-session',{headers:{'X-Crews-Session':'refresh'}}).then(r=>r.json());actionToken=session.token;return api(body,false)}if(!r.ok)throw Error(v.error||'Could not complete this action');return v}
 page.innerHTML=`
 <style>
 #materials-page{max-width:900px;margin:auto;padding:22px 4px}
 #materials-page .pf-line{display:flex;gap:10px;align-items:center;flex-wrap:wrap;justify-content:space-between}
 #materials-page p,#materials-page small{color:#67645e;line-height:1.6;overflow-wrap:anywhere}
 #materials-page .pf-box{border:1px solid var(--line);border-radius:14px;padding:18px;margin:14px 0;background:#fff}
 #materials-page button{padding:8px 14px;border-radius:9px;cursor:pointer;border:1px solid #dedbd5;background:white;color:#433f38;font-size:14px}
 #materials-page button.primary{background:#302f2b;color:white;border-color:#302f2b}
 #materials-page .pf-switch{display:inline-flex;align-items:center;gap:8px;cursor:pointer;font-size:13px;font-weight:600;line-height:1.3;min-height:40px;min-width:68px}
 #materials-page .pf-switch input{appearance:none;-webkit-appearance:none;flex:none;width:38px;min-width:38px;height:22px;min-height:22px!important;padding:0;margin:0;cursor:pointer;background:#77818a!important;border:0;border-radius:20px;position:relative;box-shadow:none}
 #materials-page .pf-switch input:before{content:"";position:absolute;left:3px;top:3px;background:white;width:16px;height:16px;border-radius:50%;box-shadow:0 1px 2px #0003}
 #materials-page .pf-switch input:checked{background:#167355!important}
 #materials-page .pf-switch input:checked:before{left:19px}
 #materials-page .pf-switch input:focus-visible{outline:3px solid #3087c6;outline-offset:3px}
 #materials-page .pf-switch:has(:disabled){cursor:default}
 #materials-page .pf-switch:has(:disabled) input{opacity:1}
 #materials-page .pf-switch:has(:disabled) input:checked{background:#477662!important}
 #materials-page .pf-locked{display:inline-flex;align-items:center;gap:7px;min-height:40px;min-width:68px;color:#287658;font-weight:600;font-size:13px;justify-content:center}
 #materials-page td.pf-na{color:#78838e;font-size:12px;font-weight:400}
 #materials-page .pf-locked svg{width:15px;height:15px}
 #materials-page section{padding:0;margin:0;border:0;box-shadow:none;background:transparent}
 @media(max-width:500px){#materials-page .pf-switch{gap:4px;min-width:0;flex-direction:column;justify-content:center}#materials-page .pf-locked{min-width:0;flex-direction:column}}
 #materials-page .pf-switch input:disabled{cursor:default}
 #materials-page input[type=text]{box-sizing:border-box;width:100%;margin-top:10px;padding:10px}
 #materials-page summary{cursor:pointer}
 #materials-page h2,#materials-page h3{margin:0}
 #materials-page #pf-rows{overflow:auto;border:1px solid var(--line);border-radius:12px;margin:10px 0 16px}
 #materials-page table{width:100%;border-collapse:collapse;font-size:14px;color:var(--ink)}
 #materials-page th,#materials-page td{padding:13px 8px;text-align:center;border-bottom:1px solid var(--line);min-width:80px}
 #materials-page th{background:var(--paper);font-size:13px}
 #materials-page td:first-child,#materials-page th:first-child{text-align:left;padding-left:14px;min-width:155px;width:52%}
 #materials-page td small{display:block;font-size:12px;color:inherit;opacity:.72}
 #materials-page #pf-rows table,#materials-page #pf-mac table{table-layout:fixed}
 #materials-page #pf-mac{border:1px solid var(--line);border-radius:12px;overflow:hidden;margin:12px 0 30px}
 #materials-page #pf-mac :is(td,th):first-child{width:43%;min-width:0}
 #materials-page #pf-mac :is(td,th){min-width:0;overflow-wrap:anywhere}
 #materials-page button.pf-path{display:block;text-align:left;min-height:0;padding:0;margin-top:3px;font:inherit;font-size:12px;line-height:1.5;overflow-wrap:anywhere;border:none!important;color:inherit;background:transparent!important;box-shadow:none!important;opacity:.75;text-decoration:underline;text-underline-offset:3px;text-decoration-color:#939993}
 #materials-page button.pf-path:hover{opacity:1}
 #materials-page #pf-rows :is(td,th):first-child{width:43%;min-width:0}
 #materials-page #pf-rows :is(td,th){min-width:0;overflow-wrap:anywhere}
 #materials-page .pf-box{background:var(--paper)}
 #materials-page tr:last-child td{border-bottom:0}
 #materials-page .pf-status,#materials-page .pf-info{font:inherit;cursor:pointer;color:inherit;display:inline-flex;align-items:center;gap:6px;border:0!important;padding:4px 2px;min-height:28px;background:transparent!important;box-shadow:none!important;line-height:1.35}
 #materials-page .pf-status:after{content:'⌄';opacity:.6}
 #materials-page .pf-status:hover,#materials-page .pf-info:hover{text-decoration:underline}
 #materials-page .pf-info{font-size:15px;vertical-align:middle;margin-left:4px}
 #materials-page .pf-dot:before{content:"";display:inline-block;border-radius:50%;width:8px;height:8px;flex:none;background:#279160}
 #materials-page .pf-muted{opacity:.74}
 #materials-page .pf-ref{display:flex;justify-content:space-between;align-items:center;gap:12px}
 #materials-page #pf-pop{position:fixed;inset:auto;margin:0;max-width:calc(100vw - 24px);width:330px;max-height:80vh;overflow:auto;border:1px solid var(--line);padding:18px;background:var(--paper);color:var(--ink);box-shadow:0 12px 36px #0002;border-radius:14px;font-size:14px;overflow-wrap:anywhere}
 #materials-page #pf-pop p{margin:8px 0}
 #materials-page #pf-pop strong{display:block}
 @media(max-width:580px){#materials-page :is(#pf-rows,#pf-mac) :is(td,th):first-child{width:34%}#materials-page .pf-status{font-size:12px;gap:3px}#materials-page .pf-dot:before{display:none}}
 #materials-page [hidden]{display:none!important}
 #materials-page #pf-msg:empty{display:none}
 @media(max-width:580px){#materials-page td,#materials-page th{min-width:54px;padding:9px 3px;font-size:12px}#materials-page td:first-child,#materials-page th:first-child{min-width:110px;padding-left:8px}}
 #materials-page dialog{border:1px solid var(--line);border-radius:16px;padding:22px;max-width:min(90vw,460px);background:var(--paper);color:var(--ink)}
 #materials-page dialog::backdrop{background:#1117}
 #materials-page #pf-target{font-family:monospace}
 #materials-page th small{display:block;font-weight:400}
 #materials-page #pf-msg{color:var(--ink)}
 </style>
 <section aria-labelledby="pf-mac-title">
 <h2 id="pf-mac-title">This Mac</h2>
 <div id="pf-mac"></div>
 </section>
 <section aria-labelledby="pf-folder-title">
 <div class="pf-line"><h2 id="pf-folder-title">Folders</h2><button class="primary" id="pf-add">+ Add folder</button></div>
 <div id="pf-pop" popover="auto"></div>
 <dialog id="pf-confirm"><h3 id="pf-question"></h3><p id="pf-target"></p><p id="pf-impact"></p>
 <form method="dialog"><button value="cancel" autofocus>Cancel</button> <button value="apply" class="primary" id="pf-apply">Apply</button></form></dialog>
 <form class="pf-box" id="pf-edit" hidden><strong id="pf-title"></strong>
 <button type="button" id="pf-pick">Browse…</button>
 <input type="text" required placeholder="/Users/…/projects" aria-label="Local folder path" id="pf-path">
 <div class="pf-line"><div><button class="primary">Add</button> <button type="button" id="pf-close">Cancel</button></div></div></form>
 <p role="status" id="pf-msg"></p>
 <div id="pf-rows"></div>
 </section>
 `;
 let names={},device={},readChecked=null,saving=false,native={},rows=[];
 const form=q('pf-edit'),path=q('pf-path'),msg=q('pf-msg');
 function addFolder(){
   form.hidden=false;msg.textContent='';
   q('pf-title').textContent='Choose a local folder. Adding it does not grant access.';
   path.value='';path.focus();
 }
 const labels={codex:'Allow writing',claude_code:'Add to workspace'};
 function toggle(td,checked,label,disabled){
   const control=el('label'),box=el('input');
   control.className='pf-switch';box.type='checkbox';box.setAttribute('role','switch');
   box.checked=checked;box.disabled=disabled;box.setAttribute('aria-label',label);
   control.append(box,el('span',checked?'On':'Off'));td.append(control);
   return box;
 }
 function nativeCell(td,row,key){
   if(row.default_owner===key){
     const fixed=el('span');fixed.className='pf-locked';
     fixed.setAttribute('role','switch');fixed.setAttribute('aria-checked','true');fixed.setAttribute('aria-disabled','true');
     fixed.setAttribute('aria-label',names[key]+' · Default folder · Locked');
     fixed.title='Default folder for '+names[key]+'. This setting is locked.';
     fixed.innerHTML='<svg aria-hidden="true" viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="1.9"><rect x="4" y="9" width="12" height="9" rx="2"/><path d="M6 9V6a4 4 0 0 1 8 0v3"/></svg>On';
     td.append(fixed);return;
   }
   const setting=native[key],status=row.native?.[key];
   if(!setting||setting.error){td.append(el('small','Unavailable'));return}
   const box=toggle(td,!!status,row.name+' · '+names[key]+' · '+labels[key],
      !setting.enabled||status==='existing'||(!status&&!row.available));
   box.onchange=()=>{
     q('pf-pop').hidePopover();
     const checked=box.checked;box.checked=!checked;
     const modal=q('pf-confirm');modal.returnValue='cancel';
     q('pf-question').textContent=(checked?'Add to ':'Remove from ')+names[key]+'?';
     q('pf-target').textContent=row.root;
     q('pf-impact').textContent=checked?
       (key==='codex'?'This changes your Codex settings on this Mac. New workspace-write sessions can write to this folder. It will not appear in the sidebar.':'This adds a working directory to Claude Code on this Mac. New sessions can use it outside Crews Bot. Editing depends on Claude Code permissions.'):
       'This removes only the app setting created here. Other access may remain. Files stay in place.';
     q('pf-apply').textContent=checked?'Apply to app':'Remove setting';
     modal.onclose=()=>{if(modal.returnValue==='apply')update('folder-native',{agent:key,path:row.root,checked,confirmed:true,revision:setting.revision})};
     modal.showModal();
   };
   box.parentElement.title=status==='existing'?'Existing app setting, protected':labels[key]+' · '+names[key];
 }
 function popButton(text,aria,fill,kind='pf-status'){
   const button=el('button',text);button.type='button';button.className=kind;
   button.setAttribute('aria-label',aria);button.setAttribute('aria-haspopup','dialog');
   button.onclick=()=>{
     const pop=q('pf-pop');pop.hidePopover();pop.replaceChildren();fill(pop);pop.showPopover();
     const b=button.getBoundingClientRect();
     pop.style.left=Math.max(12,Math.min(innerWidth-pop.offsetWidth-12,b.left+b.width/2-pop.offsetWidth/2))+'px';
     pop.style.top=Math.max(12,Math.min(innerHeight-pop.offsetHeight-12,b.bottom+pop.offsetHeight+12<=innerHeight?b.bottom+6:b.top-pop.offsetHeight-6))+'px';
   };
   return button;
 }
 function rowInfo(pop,row){
   pop.append(el('strong',row.name),el('p',row.root));
   if(row.default_owner)pop.append(el('p',names[row.default_owner]+' uses this location by default. The lock does not grant extra write access.'));
   if(row.owners?.codex==='Saved project')pop.append(el('p','Saved in Codex. The switch controls extra write access only.'));
   pop.append(el('p','Codex controls writing in workspace-write mode. Claude Code controls additional working directories. Grok Bot uses the Mac setting.'),
     el('strong','Use in Crews Bot tasks'),
     el('p','These switches only control task references. App permissions stay unchanged.'));
   for(const [key,name] of Object.entries(names)){
     const ref=el('div');ref.className='pf-ref';ref.append(el('span',name));
     const box=toggle(ref,row.agents.includes(key),row.name+' · '+name+' · Task references',!row.available);
     box.onchange=()=>{
       const agents=Object.keys(names).filter(k=>k===key?box.checked:row.agents.includes(k));
       pop.hidePopover();
       update(agents.length?'folder-save':'folder-remove',{id:row.id,version:row.version,path:row.root,agents});
     };
     pop.append(ref);
   }
   if(row.id){
     const remove=el('button',row.agents.length?'Clear task references':'Remove from list');
     remove.onclick=()=>{pop.hidePopover();update('folder-remove',{id:row.id,version:row.version})};
     pop.append(remove);
   }
 }
 function appCell(row,key){
   const td=el('td');nativeCell(td,row,key);return td;
 }
 function draw(){
   q('pf-pop').hidePopover();
   const table=el('table'),head=el('tr');
   for(const label of ['Folder','Codex','Claude Code','Grok Bot']){
     const th=el('th',label);
     th.title=({'Codex':'Extra write access in workspace-write mode','Claude Code':'Additional working directory','Grok Bot':'Uses the Mac setting above'})[label]||'Open a path in Finder';
     head.append(th);
   }
   table.append(head);
   const access=el('table'),mac=el('tr'),titles=el('tr');
   for(const title of ['Access','Codex','Claude Code','Grok Bot'])titles.append(el('th',title));
   const macLabel=el('td');macLabel.append(el('strong','Local file access'));mac.append(macLabel);
   for(const key of ['codex','claude_code','grok_bot']){
     const cell=el('td'),grok=key==='grok_bot',date=grok?device.checked:readChecked;
     const value=grok?({always:'On',ask:'Ask',never:'Off'})[device.mode]||'Unknown':date?'On':'Unknown';
     cell.append(popButton(value,names[key]+' · This Mac · '+value,pop=>{
       pop.append(el('strong',names[key]+' · Local file access'));
       if(grok){
         pop.append(el('p','Device setting applies to this Mac. macOS permissions still apply. Cloud files are separate.'),
           el('p','Grok Bot → Settings → Permissions → This computer → Open files and run tasks here.'));
         if(date)pop.append(el('p',({always:'Always allow',ask:'Ask each time',never:'Never'})[device.mode]));
       }else{
         pop.append(el('p',date?'This app read a local test file. Other folders and write access still depend on session permissions.':'Local access has not been verified on this Mac.'));
       }
       if(date)pop.append(el('p','Last checked '+new Date(date).toLocaleString()+'. This is not a live permission monitor.'));
     },'pf-status '+(value==='On'?'pf-dot':'')));
     mac.append(cell);
   }
   access.append(titles,mac);q('pf-mac').replaceChildren(access);
   for(const row of rows){
       const label=names[row.default_owner]||({'products':'Products','projects':'Projects'})[row.name]||row.name;
       const line=el('tr'),info=el('td');
       const link=el('button',row.root);link.className='pf-path';link.title='Open in Finder';
       link.onclick=async()=>{try{await api({action:'folder-open',path:row.root});msg.textContent=''}catch(e){msg.textContent=e.message}};
       info.append(el('strong',label),popButton('ⓘ',label+' folder details',pop=>rowInfo(pop,row),'pf-info'),link);
       line.append(info,appCell(row,'codex'),appCell(row,'claude_code'));
       const deviceOnly=el('td','N/A');deviceOnly.className='pf-na';deviceOnly.title='Grok Bot uses the Mac setting for all folders.';deviceOnly.setAttribute('aria-label','Not applicable. Uses the Mac setting.');line.append(deviceOnly);
       table.append(line);
   }
   q('pf-rows').replaceChildren(table);
 }
 async function update(action,data){
   if(saving)return;
   saving=true;page.inert=true;
   try{
     if(action!=='folder-list'){
       await api({action,...(data||{path:path.value})});
     }
     const value=await api({action:'folder-matrix'});
     names=value.agents;rows=value.folders;device=value.grok_device||{};readChecked=value.local_read_checked;native=value.native||{};
     if(action==='folder-list-add')form.hidden=true;
     draw();
     msg.textContent=action==='folder-list'?'':action==='folder-list-add'?'Folder added. Use the switches to configure it.':action==='folder-native'?
       names[data.agent]+(data.checked?' · Setting added and verified.':' · Setting removed and verified.')+' Start a new session to use the change.':action==='folder-save'?'Saved in Crews Bot. App permissions are unchanged.':'Assignment removed. Files are unchanged.';
   }catch(e){msg.textContent=e.message;draw()}
   finally{saving=false;page.inert=false}
 }
 window.refreshProjectFolders=()=>page.hidden?undefined:update('folder-list');
 q('pf-pick').onclick=async()=>{
   try{const result=await api({action:'folder-pick'});if(result.path)path.value=result.path}
   catch(e){msg.textContent=e.message}
 };
 q('pf-add').onclick=addFolder;
 q('pf-close').onclick=()=>{form.hidden=true;msg.textContent=''};
 form.onsubmit=e=>{e.preventDefault();update('folder-list-add')};
 function route(){
   const active=location.hash.split('?')[0]==='#materials';page.hidden=!active;
   nav.setAttribute('aria-current',active?'page':'false');
   if(active){for(const id of ['progress','workflow','create','run','usage'])q(id+'-page').hidden=true;update('folder-list')}
 }
 window.addEventListener('focus',()=>{if(!page.hidden&&form.hidden&&!saving&&!q('pf-confirm').open&&!q('pf-pop').matches(':popover-open'))update('folder-list')});
 window.addEventListener('hashchange',route);route();
})();
