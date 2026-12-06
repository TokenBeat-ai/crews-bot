(()=>{
 const panel=document.createElement('section');panel.id='independent-workspace';
 panel.innerHTML=`<header class="chat-header"><h1>Chat</h1><button type="button" id="new-conversation">New chat</button></header>
 <select id="live-task" aria-label="Conversation"><option value="">New chat</option></select>
 <details class="account"><summary id="account-label">Checking account…</summary><p id="runtime-info" role="status"></p><button type="button" id="runtime-check">Check account and model</button></details>
 <p id="live-status" role="status">Start a conversation below.</p><p id="stream-status" class="muted" role="status"></p>
 <section id="live-chat"><div id="live-messages" role="log" aria-label="Conversation messages" aria-live="polite"></div><div id="live-approvals" aria-label="Requested approvals"></div></section>
 <p id="workspace-feedback" role="status"></p><button type="button" id="reconnect-service" hidden>Reconnect local service</button>
 <form id="workspace-form"><label class="composer-label" for="chat-message">Message</label><textarea id="chat-message" name="message" required maxlength="6000" rows="3" placeholder="Message Codex…"></textarea>
 <label id="subscription-confirmation"><input type="checkbox" name="confirmed"><span id="usage-confirmation">Use the shown ChatGPT account and subscription allowance.</span></label>
 <div class="composer-actions"><button type="button" id="cancel-turn" disabled>Stop</button><button type="submit" disabled>Send</button></div>
 <button type="button" id="reconcile-submission" hidden>Reconcile saved submission</button><button type="button" id="reply-rebase" hidden>I reviewed the latest version — send against it</button></form>`;
 const main=document.querySelector('main')||document.body;
 const board=document.createElement('section');board.id='dashboard-pane';board.innerHTML='<header><strong>Dashboard</strong><a href="/dashboard.html">Open full page</a></header><iframe title="Dashboard" src="/dashboard.html"></iframe>';
 main.replaceChildren(panel,board);
 const style=document.createElement('style');style.textContent=`
 html,body{margin:0;height:100%;overflow:hidden}body>main{display:grid;grid-template-columns:minmax(340px,38%) minmax(0,1fr);max-width:none;width:100%;height:100dvh;margin:0;padding:0;box-sizing:border-box;gap:0}
 #independent-workspace{display:flex;flex-direction:column;min-width:0;min-height:0;padding:18px;box-sizing:border-box;border-right:1px solid var(--line);font-size:14px;line-height:1.45}
 #independent-workspace .chat-header,#dashboard-pane>header{display:flex;align-items:center;justify-content:space-between;gap:12px}
 #independent-workspace h1{margin:0;border:0;padding:0;font-size:22px}#independent-workspace header{margin-bottom:12px}
 #independent-workspace select,#independent-workspace textarea{width:100%;box-sizing:border-box}
 #independent-workspace select{min-width:0}#independent-workspace .account{margin:10px 0;font-size:12px}#independent-workspace summary{cursor:pointer}
 #independent-workspace p{margin:5px 0}#live-status,#stream-status{font-size:12px;color:var(--muted)}
 #live-chat{flex:1;min-height:80px;overflow:auto;margin:10px 0}#live-messages pre,#live-approvals pre{white-space:pre-wrap;overflow-wrap:anywhere;font:inherit}
 #live-messages article{padding:12px;margin:8px 0;border-radius:10px;background:var(--surface)}#live-messages article[data-role=user]{border:1px solid var(--line)}
 #live-approvals article{padding:12px;border:1px solid var(--control);border-radius:8px;margin:12px 0}#live-approvals button{margin-right:8px}
 #workspace-form{flex-shrink:0;border-top:1px solid var(--line);padding-top:12px}#workspace-form textarea{min-height:84px;max-height:180px;resize:vertical;margin:0}
 #workspace-form .composer-label{display:block;margin:0 0 5px}#subscription-confirmation{display:flex;align-items:center;gap:6px;margin:8px 0;font-size:12px}#subscription-confirmation[hidden]{display:none}
 #workspace-form input[type=checkbox]{width:16px;height:16px;min-height:16px;flex-shrink:0;margin:0}#workspace-form .composer-actions{display:flex;justify-content:flex-end;gap:8px;margin-top:8px}
 #workspace-feedback{font-size:12px;max-height:64px;overflow:auto}#dashboard-pane{display:flex;flex-direction:column;min-width:0;min-height:0}#dashboard-pane>header{padding:14px 18px;border-bottom:1px solid var(--line);font-size:14px}#dashboard-pane iframe{width:100%;flex:1;min-height:0;border:0;background:var(--bg)}
 @media(max-width:700px){body>main{grid-template-columns:minmax(300px,45%) minmax(350px,1fr);overflow-x:auto}}
 `;document.head.append(style);
 const q=id=>panel.querySelector('#'+id),form=q('workspace-form'),send=form.querySelector('button[type=submit]'),info=q('runtime-info'),feedback=q('workspace-feedback');
 const storage='crews-unified-chat:'+location.origin;
 let route=null,busy=false,current=null,sessions=[],selected=sessionStorage.getItem(storage+'-selected')||'',stream=null,streamKey=null,history=[],refreshing=false;
 let requestId=crypto.randomUUID(),pending=null,replyPending=null,awaitingAttempt=null;
 try{pending=JSON.parse(sessionStorage.getItem(storage+'-pending')||'null');if(pending)requestId=pending.request_id;replyPending=JSON.parse(sessionStorage.getItem(storage+'-reply-pending')||'null');if(replyPending)selected=replyPending.task_id}catch{}
 const draftKey=()=>storage+'-draft-'+(selected||'new');
 const saveDraft=()=>sessionStorage.setItem(draftKey(),form.elements.message.value);
 form.elements.message.value=sessionStorage.getItem(draftKey())||'';form.elements.message.oninput=saveDraft;
 async function api(path,body){const r=await fetch(path,{method:'POST',headers:{'Content-Type':'application/json','X-Dashboard-Token':'__ACTION_TOKEN__'},body:JSON.stringify(body)});const v=await r.json();if(!r.ok){const error=Error(v.error||'Service unavailable');error.status=r.status;error.reserved=v.reserved;throw error}return v}
 function canReply(){return current?.attempt_id!==awaitingAttempt&&current?.can_reply&&['completed','cancelled'].includes(current.status)}
 function composer(){send.disabled=busy||!!pending||(selected?!canReply():!route?.ready);q('cancel-turn').disabled=busy||!current?.turn_id||!['running','approval'].includes(current?.status);q('subscription-confirmation').hidden=!!selected;form.elements.confirmed.required=!selected;q('new-conversation').disabled=busy||!!pending||!!replyPending;q('live-task').disabled=busy||!!pending||!!replyPending;q('reconcile-submission').hidden=!pending;q('reconcile-submission').disabled=busy;}
 q('reconnect-service').onclick=()=>location.reload();
 q('runtime-check').onclick=async()=>{if(busy)return;busy=true;composer();info.textContent='Checking local runtime…';try{route=await api('/workspace-status',{});q('account-label').textContent=route.ready?`${route.account_label} · ${route.model}`:'Account unavailable';info.textContent=route.ready?`${route.billing}. ${route.detail}`:route.detail;q('usage-confirmation').textContent=route.mode==='mock'?'Local test — no model calls or charges.':'Use the shown ChatGPT account and subscription allowance.';}catch(e){route=null;info.textContent=e.message;q('account-label').textContent='Account unavailable'}finally{busy=false;composer()}};
 function selectConversation(id){saveDraft();selected=id;sessionStorage.setItem(storage+'-selected',id);current=null;history=[];stream?.abort();streamKey=null;q('live-messages').replaceChildren();q('live-approvals').replaceChildren();q('live-approvals').dataset.key='';q('stream-status').textContent='';q('live-status').textContent=id?'Loading conversation…':'Start a conversation below.';feedback.textContent='';q('reply-rebase').hidden=true;form.elements.message.value=sessionStorage.getItem(draftKey())||'';q('live-task').value=id;composer();refreshSessions();form.elements.message.focus()}
 q('new-conversation').onclick=()=>selectConversation('');q('live-task').onchange=()=>selectConversation(q('live-task').value);
 async function dispatch(){if(busy||!pending)return;busy=true;sessionStorage.setItem(storage+'-pending',JSON.stringify(pending));composer();try{const r=await api('/workspace-submit',pending);sessionStorage.removeItem(draftKey());pending=null;sessionStorage.removeItem(storage+'-pending');selected=r.task_id;sessionStorage.setItem(storage+'-selected',selected);form.elements.message.value='';requestId=crypto.randomUUID();feedback.textContent='Message sent.';await refreshSessions()}catch(e){if(e.reserved===false){pending=null;sessionStorage.removeItem(storage+'-pending');feedback.textContent='Not sent: '+e.message}else feedback.textContent='Send not confirmed: '+e.message+'. Reconcile uses the same message ID.'}finally{busy=false;composer()}}
 q('reconcile-submission').onclick=dispatch;
 q('reply-rebase').onclick=()=>{replyPending=null;sessionStorage.removeItem(storage+'-reply-pending');q('reply-rebase').hidden=true;feedback.textContent='Reviewed latest version. You can send your message again.';composer()};
 form.onsubmit=async e=>{e.preventDefault();if(busy||pending||!form.elements.message.value.trim())return;
  if(!selected){if(!route?.ready||!form.elements.confirmed.checked)return;pending={request_id:requestId,title:form.elements.message.value.trim().slice(0,100),message:form.elements.message.value,acceptance:'Respond to the request in this conversation.',identity:route.identity,confirmed:true};await dispatch();return}
  if(!canReply())return;busy=true;composer();if(!replyPending)replyPending={task_id:selected,reply_id:crypto.randomUUID(),basis_revision:current.basis_revision,text:form.elements.message.value};sessionStorage.setItem(storage+'-reply-pending',JSON.stringify(replyPending));
  try{const previousAttempt=current.attempt_id;const receipt=await api('/reply',replyPending);awaitingAttempt=previousAttempt;replyPending=null;sessionStorage.removeItem(storage+'-reply-pending');sessionStorage.removeItem(draftKey());form.elements.message.value='';feedback.textContent='Message '+receipt.status+'. Continuing this conversation.';await refreshSessions()}
  catch(e){feedback.textContent='Send not confirmed: '+e.message+'. Retry uses the same message ID.';q('reply-rebase').hidden=e.status!==409}
  finally{busy=false;composer()}
 };
 function node(tag,value){const n=document.createElement(tag);if(value!==undefined)n.textContent=value;return n}
 function renderMessages(){const box=q('live-messages'),scroller=q('live-chat'),bottom=scroller.scrollHeight-scroller.scrollTop-scroller.clientHeight<70;const items=[...history,...(current?.messages||[]).map(m=>({...m,key:current.attempt_id+':'+m.id}))];const wanted=new Set(items.map(m=>m.key));for(const n of [...box.children])if(!wanted.has(n.dataset.key))n.remove();for(const m of items){let n=[...box.children].find(n=>n.dataset.key===m.key);if(!n){n=node('article');n.dataset.key=m.key;n.dataset.role=m.role;n.append(node('strong',m.role==='user'?'You':'Codex'),node('pre'));box.append(n)}const pre=n.querySelector('pre');if(pre.textContent!==m.text)pre.textContent=m.text}if(bottom)scroller.scrollTop=scroller.scrollHeight;}
 function renderLive(){if(!current)return;q('live-chat').dataset.attemptId=current.attempt_id;q('live-status').textContent=current.status+' — '+current.detail;composer();renderMessages();const approvals=q('live-approvals'),key=JSON.stringify(current.approvals||[]);if(approvals.dataset.key===key)return;approvals.dataset.key=key;approvals.replaceChildren();for(const a of current.approvals||[]){const card=node('article');card.append(node('strong','Requested '+a.kind+' action'));for(const [key,value] of Object.entries(a.preview))card.append(node('p',key),node('pre',typeof value==='string'?value:JSON.stringify(value,null,2)));const yes=node('button','Approve once'),no=node('button','Deny');yes.type=no.type='button';yes.disabled=!a.can_accept||a.state!=='pending';no.disabled=a.state!=='pending';yes.onclick=()=>control('accept',a.id,[yes,no]);no.onclick=()=>control('decline',a.id,[yes,no]);card.append(yes,no);approvals.append(card)}}
 async function control(action,approval_id,buttons=[]){const target={task_id:current.task_id,attempt_id:current.attempt_id,turn_id:current.turn_id,control_id:crypto.randomUUID(),action};if(approval_id)target.approval_id=approval_id;for(const b of buttons)b.disabled=true;try{await api('/workspace-control',target);feedback.textContent=action==='cancel'?'Cancellation requested; waiting for confirmation.':'Decision sent for this request only.';await refreshSessions()}catch(e){feedback.textContent='Control not confirmed: '+e.message;await refreshSessions()}}
 q('cancel-turn').onclick=()=>control('cancel',null,[q('cancel-turn')]);
 function beginStream(){
  const key=current.task_id+':'+current.attempt_id;
  if(streamKey===key)return;
  stream?.abort();stream=new AbortController();streamKey=key;const signal=stream.signal,task=current.task_id,attempt=current.attempt_id;
  (async()=>{
   let after=0;
   while(!signal.aborted){
    try{
     const r=await fetch('/workspace-stream',{method:'POST',signal,headers:{'Content-Type':'application/json','X-Dashboard-Token':'__ACTION_TOKEN__'},body:JSON.stringify({task_id:task,attempt_id:attempt,after})});
     if(!r.ok)throw Error('Stream unavailable');q('stream-status').textContent='Live output connected';
     const reader=r.body.getReader(),decoder=new TextDecoder();let buffer='';
     while(!signal.aborted){const {value,done}=await reader.read();if(done)break;buffer+=decoder.decode(value,{stream:true});let pos;
      while((pos=buffer.indexOf('\n\n'))>=0){const block=buffer.slice(0,pos);buffer=buffer.slice(pos+2);if(!block.startsWith('data: '))continue;const event=JSON.parse(block.slice(6));if(!current||current.attempt_id!==attempt)continue;
       if(event.type==='snapshot'){after=Math.max(after,event.snapshot.seq);if(current.seq>event.snapshot.seq)continue;current={...current,...event.snapshot};renderLive();continue}
       if(event.seq<=after)continue;after=event.seq;if(event.seq<=current.seq)continue;current.seq=event.seq;
       if(event.type==='delta'){let message=current.messages.find(m=>m.id===event.item_id);if(!message){message={id:event.item_id,role:'assistant',text:''};current.messages.push(message)}message.text+=event.text;renderMessages()}
       if(['approval_requested','approval_resolved','approval_answered','cancel_requested','settled'].includes(event.type))refreshSessions();
      }
     }
     if(['completed','cancelled','failed','unknown'].includes(current?.status))break;
    }catch(e){if(signal.aborted)break;q('stream-status').textContent='Live connection interrupted; reconnecting to saved output. No task is resent.'}
    await new Promise(r=>setTimeout(r,500));
   }
  })();
 }

 async function refreshSessions(){if(refreshing)return;refreshing=true;const requested=selected;try{const result=await api('/workspace-sessions',{});q('reconnect-service').hidden=true;sessions=result.sessions;const select=q('live-task'),options=JSON.stringify(sessions.map(s=>[s.task_id,s.title]));if(select.dataset.options!==options){const empty=node('option','New chat');empty.value='';select.replaceChildren(empty,...sessions.map(s=>{const option=node('option',s.title);option.value=s.task_id;return option}));select.dataset.options=options}select.value=selected;if(!selected||selected!==requested)return;const next=sessions.find(s=>s.task_id===selected);if(!next){q('live-status').textContent='Conversation unavailable. Select another chat.';return}if(current?.attempt_id===next.attempt_id&&current.seq>next.seq){for(const field of ['messages','seq','status','turn_id','approvals','detail'])next[field]=current[field]}current=next;if(awaitingAttempt&&next.attempt_id!==awaitingAttempt)awaitingAttempt=null;history=next.history||[];renderLive();beginStream()}catch(e){q('reconnect-service').hidden=false;q('stream-status').textContent='Disconnected. Saved text is retained; no work is resent.'}finally{refreshing=false;composer()}}
 composer();q('runtime-check').click();form.elements.message.focus();refreshSessions();const timer=setInterval(refreshSessions,1000);window.addEventListener('beforeunload',()=>{clearInterval(timer);stream?.abort()});
})();
