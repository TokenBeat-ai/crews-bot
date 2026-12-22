// In-memory fixtures only. Never send dashboard actions to a server or host.
(() => {
  const task = 'T20260415-01', chat = '00000000-0000-4000-8000-000000000001';
  const at = Date.parse('2026-04-15T08:00:00Z');
  const rows = [{id:'captions',name:'Caption check',kind:'cron',status:'ACTIVE',
    rrule:'FREQ=DAILY;INTERVAL=1',chat,via:[task],runs:[],last_run_at:at,next_run_at:at+86400000}];
  const schedule = {day:'2026-04-15', error:'', rows,
    chats:{[chat]:{name:'Exhibition captions',tasks:[task]}},
    items:[{title:'Review the exhibition captions',source:'Cron',key:'credits',schedule:'captions',chat,at,done:false}]};
  const skills = {pending:[],folders:[{agent:'Codex',path:'/demo/skills',available:true}],
    items:[{name:'caption-check',description:'Check photo credits and dates.',
      locations:[{agent:'Codex',path:'/demo/skills/caption-check/SKILL.md'}]}]};
  const folders = {agents:{codex:'Codex',claude_code:'Claude Code',grok_bot:'Grok Bot'},
    folders:[{id:'field',name:'Exhibit',root:'/demo/exhibit',agents:['codex'],available:true}]};
  window.fetch = async (path, options={}) => {
    const body=JSON.parse(options.body || '{}');
    const reply=(value,status=200)=>new Response(JSON.stringify(value),{status});
    if(path==='/snapshot')return reply(JSON.parse(document.getElementById('data').textContent));
    if(path==='/snapshot-status')return reply({revision:'coast-1'});
    if(path==='/refresh')return reply({ok:true});
    if(path==='/schedules' && body.op==='view')return reply(schedule);
    if(path==='/skills' && body.action==='catalog')return reply(skills);
    if(path==='/materials' && body.action==='folder-matrix')return reply(folders);
    if(path==='/agents')return reply([{status:'Unknown',model:null,plan:null}]);
    return reply({error:'Offline review. No change was applied.'},403);
  };
  document.addEventListener('click',event=>{
    const link=event.target.closest('a[href]');
    if(link && !link.getAttribute('href').startsWith('#'))event.preventDefault();
  },true);
})();
document.addEventListener('click', event => {
  const link=event.target.closest('a[href^="/artifact?"]');
  if (!link) return;
  event.preventDefault();
  const dialog=document.createElement('dialog');
  const heading=document.createElement('h2'), p=document.createElement('p'), close=document.createElement('button');
  heading.textContent=link.textContent;
  p.textContent=link.textContent.includes('v1')?'01 · Low tide / Credit pending':'01 · Low tide / Alex Reed, April 2026';
  close.textContent='Close';
  close.onclick=()=>dialog.close();
  dialog.onclose=()=>dialog.remove();
  dialog.append(heading,p,close);
  document.body.append(dialog);
  dialog.showModal();
},true);
