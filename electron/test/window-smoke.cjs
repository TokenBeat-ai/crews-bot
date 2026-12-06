// Run with Electron, not node --test. Uses an explicitly isolated workspace.
const {app,BrowserWindow}=require('electron');const fs=require('node:fs/promises');const path=require('node:path');
if(!process.env.CREWS_DESKTOP_WORKSPACE)throw Error('Isolated workspace required');
require('../main.cjs');
const timer=setTimeout(()=>{console.error('window smoke timeout');app.exit(1)},30000);
app.whenReady().then(async()=>{
 let win;while(!(win=BrowserWindow.getAllWindows()[0]))await new Promise(r=>setTimeout(r,100));
 if(win.webContents.isLoading())await new Promise(r=>win.webContents.once('did-finish-load',r));
 try{
  await win.loadURL(new URL('/conversation',win.webContents.getURL()).href);
  await win.webContents.executeJavaScript("document.querySelector('#independent-workspace').open=true");
  const result=await win.webContents.executeJavaScript(`({entry:!!document.querySelector('#workspace-form'),node:typeof require,disabled:document.querySelector('#workspace-form button').disabled,body:document.body.innerText.slice(0,350)})`);
  if(!result.entry||result.node!=='undefined'||!result.disabled)throw Error(JSON.stringify(result));
  await fs.writeFile(path.join(process.env.CREWS_DESKTOP_WORKSPACE,'window.png'),(await win.webContents.capturePage()).toPNG());
  console.log(JSON.stringify({result:'window-smoke-passed',...result}));clearTimeout(timer);app.quit();
 }catch(error){console.error(error);clearTimeout(timer);app.exit(1)}
});
