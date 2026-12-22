(()=>{
 const $=s=>document.querySelector(s),make=(tag,cls,copy)=>{const e=document.createElement(tag);e.className=cls;if(copy)e.textContent=copy;return e}
 // Keep the original controls and event handlers, including the optional Schedule link.
 const header=$('main>header'),nav=$('main>nav'),pg=$('#progress-page'),root=$('#tasks'),filter=$('#filter')
 header.classList.add('studioHeader')
 header.querySelector('.header-actions').before(nav)
 const byline=make('div','byline')
 byline.append($('#owner'),$('#updated'))
 nav.before(byline)
 const title=make('div','pageTitle'),toggle=make('button','layoutToggle','Split view')
 title.append(make('h2','','Tasks'),toggle)
 pg.prepend(title)
 const list=make('div','taskList'),panel=make('div','taskPanel'),layout=make('div','taskLayout')
 root.before(layout);list.append(root);layout.append(list,panel)
 let split=false,active=null,y=0,top=0,savedFocus=null
 const wide=matchMedia('(min-width:1100px)')
 function mode(){
  pg.classList.toggle('splitMode',split&&wide.matches)
  toggle.textContent=split&&wide.matches?'Single column':'Split view'
  toggle.setAttribute('aria-pressed',split&&wide.matches?'true':'false')
 }
 toggle.onclick=()=>{split=!split;mode();if(active&&split)active.scrollIntoView({block:'nearest'})}
 wide.onchange=mode
 function close(restore=true){
  if(!active)return
  const box=panel.querySelector('.first-detail'),btn=active.querySelector('.first-expand')
  if(box){box.querySelector('.paneTabs')?.remove();for(const c of box.querySelectorAll('[data-previous-hidden]')){c.hidden=c.dataset.previousHidden==='true';delete c.dataset.previousHidden}box.hidden=true;active.append(box)}
  btn.textContent='Expand ↓';btn.setAttribute('aria-expanded','false')
  active.classList.remove('chosen');active=null;panel.replaceChildren();pg.classList.remove('reading')
  if(restore){(savedFocus?.isConnected?savedFocus:$('#search')).focus({preventScroll:true});scrollTo(0,y);list.scrollTop=top}
 }
 function open(a,focus,restore){
  if(a===active){close();return}
  if(active)close(false);else y=scrollY
  top=list.scrollTop;savedFocus=focus
  const box=a.querySelector('.first-detail'),btn=a.querySelector('.first-expand'),name=a.querySelector('.first-name')
  if(box.hidden)btn.click();active=a
  const back=make('button','backToList','← Back to tasks')
  back.onclick=()=>close()
  const heading=make('h2','taskTitle',name.textContent),meta=make('div','paneMeta')
  meta.append(back,a.querySelector('.pill').cloneNode(true),make('small','',a.dataset.taskId))
  panel.append(meta,heading,box);a.classList.add('chosen');pg.classList.add('reading')
  const history=box.querySelector(':scope > .chat-history'),first=box.querySelector(':scope > p')
  if(history&&first){
   const tabs=make('div','paneTabs'),result=make('button','','Results'),chat=make('button','','Linked Chats')
   const choose=show=>{
    for(const child of box.children){
     if(child===first||child===tabs||child.classList.contains('task-actions'))continue
     if(!child.dataset.previousHidden)child.dataset.previousHidden=String(child.hidden)
     child.hidden=child===history?!show:show||child.dataset.previousHidden==='true'
    }
    result.setAttribute('aria-pressed',String(!show));chat.setAttribute('aria-pressed',String(show))
    if(show)history.open=true
   }
   tabs.append(result,chat);first.after(tabs);result.onclick=()=>choose(false);chat.onclick=()=>choose(true);choose(false)
  }
  if(restore){
   if(restore.chat)panel.querySelector('.paneTabs button:last-child')?.click()
   list.scrollTop=top=restore.list
   panel.scrollTop=restore.panel
   y=restore.y
   if(restore.focused&&!pg.hidden)back.focus({preventScroll:true})
   return
  }
  panel.scrollTop=0;back.focus({preventScroll:true})
  if(!split||!wide.matches)scrollTo(0,0);else layout.scrollIntoView({block:'nearest'})
 }

 // Only restore a selection on snapshot refresh. Filtering and deep links
 // intentionally create a new task list and should not reopen an old task.
 let pending=null
 root.addEventListener('before-snapshot-render',()=>{
  if(!active)return
  pending={id:active.dataset.taskId,y,list:list.scrollTop,panel:panel.scrollTop,
   focused:panel.contains(document.activeElement),
   chat:panel.querySelector('.paneTabs button:last-child')?.getAttribute('aria-pressed')==='true'}
 })
 function wire(){
  if(active&&!active.isConnected)close(false)
  for(const row of root.querySelectorAll('.first-row:not([data-ready])')){
   row.dataset.ready='1'
   const a=row.closest('article'),name=row.querySelector('.first-name'),next=row.querySelector('.first-next'),info=name.parentNode
   info.insertBefore(next,info.querySelector('.first-meta'))
   name.tabIndex=0;name.setAttribute('role','button')
   row.onclick=e=>{if(!e.target.closest('button,a,summary,input')&&!getSelection().toString())open(a,name)}
   name.onkeydown=e=>{if(['Enter',' '].includes(e.key)){e.preventDefault();open(a,name)}}
   const b=row.querySelector('.first-expand')
   b.addEventListener('click',e=>{if(a===active){e.stopImmediatePropagation();close()}},true)
  }
  if(pending&&root.querySelector('.first-row,.empty')){
   const restore=pending
   pending=null
   const target=[...root.querySelectorAll('article[data-task-id]')].find(a=>a.dataset.taskId===restore.id)
   if(target?.querySelector('.first-detail'))open(target,target.querySelector('.first-name'),restore)
   else if(restore.focused&&!pg.hidden)$('#search').focus({preventScroll:true})
  }
  for(const card of document.querySelectorAll('#stats .stat')){
   card.tabIndex=0;card.setAttribute('role','button')
   card.setAttribute('aria-pressed',String(filter.value===card.dataset.status))
   card.onclick=()=>{close(false);filter.value=filter.value===card.dataset.status?'all':card.dataset.status;filter.dispatchEvent(new Event('change',{bubbles:true}))}
   card.onkeydown=e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();card.click()}}
  }
 }
 new MutationObserver(wire).observe(root,{childList:true,subtree:true})
 filter.addEventListener('change',wire)
 document.addEventListener('keydown',e=>{if(active&&!pg.hidden&&!e.defaultPrevented&&!$('dialog[open]')&&!e.target.closest?.('input,textarea,select,[contenteditable]')&&(e.key==='Escape'||e.altKey&&e.key==='ArrowLeft')){e.preventDefault();close()}})
 nav.addEventListener('click',e=>{if(e.target.closest('#progress-link'))close()})
 wire();mode()
})()
