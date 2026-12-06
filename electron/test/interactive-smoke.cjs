// Real Electron UI + shared HTTP service + local mock subprocess. No model calls.
const {app,BrowserWindow}=require('electron');const fs=require('node:fs/promises');const path=require('node:path');
if(process.env.CREWS_DESKTOP_RUNTIME!=='mock'||!process.env.CREWS_DESKTOP_WORKSPACE)throw Error('Explicit isolated mock workspace required');
require('../main.cjs');
const timeout=setTimeout(()=>{console.error('interactive UI timeout');app.exit(1)},90000);
app.whenReady().then(async()=>{
 let win;while(!(win=BrowserWindow.getAllWindows()[0]))await new Promise(r=>setTimeout(r,50));
 if(win.webContents.isLoading())await new Promise(r=>win.webContents.once('did-finish-load',r));
 const js=code=>win.webContents.executeJavaScript(code);
 async function until(code){const end=Date.now()+15000;while(Date.now()<end){const result=await js(code);if(result)return result;await new Promise(r=>setTimeout(r,80))}throw Error('Timed out: '+code)}
 async function screenshot(name){await js(name==='approval.png'?"document.querySelector('#live-approvals').scrollIntoView({block:'center'})":"document.querySelector('#live-chat').scrollIntoView({block:'start'})");await new Promise(r=>setTimeout(r,100));await fs.writeFile(path.join(process.env.CREWS_DESKTOP_WORKSPACE,name),(await win.webContents.capturePage()).toPNG())}
 try{
  await win.loadURL(new URL('/conversation',win.webContents.getURL()).href);
  await js("document.querySelector('#runtime-check').click()");await until("document.querySelector('#runtime-info').textContent.includes('Local mock')");
  await js(`(()=>{const f=document.querySelector('#workspace-form');f.elements.title.value='Interactive mock plan';f.elements.message.value='Prepare a short plan [approval]';f.elements.acceptance.value='A clear plan';f.elements.confirmed.checked=true;f.requestSubmit()})()`);
  await until("document.querySelector('#live-approvals button')&&!document.querySelector('#live-approvals button').disabled");
  const partial=await js("document.querySelector('#live-messages').innerText");if(!partial.includes('decision'))throw Error('Missing streamed pre-approval output');
  // Reload while waiting: restore the exact pending request without sending a turn.
  await win.reload();await new Promise(r=>win.webContents.once('did-finish-load',r));
  await until("document.querySelector('#live-approvals button')&&!document.querySelector('#live-approvals button').disabled");
  await screenshot('approval.png');await js("document.querySelector('#live-approvals button').click()");
  await until("document.querySelector('#live-status').textContent.includes('completed')&&!document.querySelector('#reply-form button').disabled");
  const answer=await js("document.querySelector('#live-messages').innerText");if(!answer.includes('Approved once. Mock plan:'))throw Error('Missing completed output or duplicate stream chunks');
  const first=JSON.parse(await fs.readFile(path.join(process.env.CREWS_DESKTOP_WORKSPACE,'tasks.json'),'utf8')).tasks[0].execution.attempts[0];
  const firstLive=JSON.parse(await fs.readFile(path.join(process.env.CREWS_DESKTOP_WORKSPACE,first.codex.live),'utf8'));
  if(await js("document.querySelector('#live-messages article:last-child pre').textContent")!==firstLive.messages.at(-1).text)throw Error('Stream reconnect duplicated or lost text');
  await js(`(()=>{const f=document.querySelector('#reply-form');f.elements.text.value='Revise the plan [slow]';f.requestSubmit()})()`);
  await until("document.querySelector('#live-status').textContent.includes('running')&&!document.querySelector('#cancel-turn').disabled");
  await js("document.querySelector('#cancel-turn').click()");
  await until("document.querySelector('#live-status').textContent.includes('cancelled')&&!document.querySelector('#reply-form button').disabled");
  await screenshot('cancelled.png');
  const cancelledAttempt=await js("document.querySelector('#live-chat').dataset.attemptId");
  await js(`(()=>{const f=document.querySelector('#reply-form');f.elements.text.value='Continue with the final short plan';f.requestSubmit()})()`);
  await until("document.querySelector('#live-status').textContent.includes('completed')&&!document.querySelector('#reply-form button').disabled");
  await until(`document.querySelector('#live-chat').dataset.attemptId!==${JSON.stringify(cancelledAttempt)}&&document.querySelector('#live-status').textContent.includes('completed')`);
  await new Promise(r=>setTimeout(r,1500));
  await screenshot('completed.png');
  await win.loadURL(new URL('/dashboard.html#progress',win.webContents.getURL()).href);
  await until("document.querySelector('#data')");
  await js(`(async()=>{const data=JSON.parse(document.querySelector('#data').textContent),t=data.tasks[0];const token=document.documentElement.innerHTML.match(/'X-Dashboard-Token':'([^']+)'/)[1];const response=await fetch('/review',{method:'POST',headers:{'Content-Type':'application/json','X-Dashboard-Token':token},body:JSON.stringify({task_id:t.id,basis:t.review_view.basis,action:'submit',note:'Whole test task ready'})});if(!response.ok)throw Error(await response.text())})()`);
  await win.reload();await new Promise(r=>win.webContents.once('did-finish-load',r));
  await until("[...document.querySelectorAll('#tasks button')].some(b=>b.textContent==='Mark as complete'&&!b.disabled)");
  await js("[...document.querySelectorAll('#tasks button')].find(b=>b.textContent==='Mark as complete'&&!b.disabled).click()");
  const end=Date.now()+5000;let task;while(Date.now()<end){task=JSON.parse(await fs.readFile(path.join(process.env.CREWS_DESKTOP_WORKSPACE,'tasks.json'),'utf8')).tasks[0];if(task.status==='done')break;await new Promise(r=>setTimeout(r,80))}
  if(task.status!=='done'||task.execution.attempts.length!==3)throw Error('Shared acceptance/version history failed');
  if(new Set(task.execution.attempts.map(a=>a.remote_session.id)).size!==1)throw Error('Continuation replaced native session');
  if(task.execution.attempts[1].artifacts.length)throw Error('Cancelled partial output became a final artifact');
  console.log(JSON.stringify({result:'interactive-ui-passed',streamedBeforeApproval:true,approval:'accepted once',cancel:'native interrupted',resume:'same session',attempts:3,accepted:true,modelCalls:0}));clearTimeout(timeout);app.quit();
 }catch(e){console.error(e);console.error(await js("document.body.innerText").catch(()=>''));clearTimeout(timeout);app.quit();process.exitCode=1}
});
