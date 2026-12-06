const {app,BrowserWindow,dialog,session,Menu}=require('electron');
const path=require('node:path');
const fs=require('node:fs');
const {SharedService}=require('./shared-service.cjs');
const {Service,existingDashboard}=require('./service.cjs');
let service,window,quitting=false;
if(process.env.CREWS_DESKTOP_WORKSPACE)app.setPath('userData',path.resolve(process.env.CREWS_DESKTOP_WORKSPACE+'-desktop-profile'));
if(!app.requestSingleInstanceLock()){app.quit()}else{
 app.on('second-instance',()=>{if(window){window.restore();window.focus()}});
 app.whenReady().then(async()=>{
  let root=app.isPackaged?process.resourcesPath:path.resolve(__dirname,'..');
  const configPath=path.join(app.getPath('appData'),'crews-bot-desktop','connection.json');
  const config=!process.env.CREWS_DESKTOP_WORKSPACE&&!process.env.CREWS_DESKTOP_DASHBOARD_URL&&fs.existsSync(configPath)?JSON.parse(fs.readFileSync(configPath,'utf8')):{};
  if(config.installationRoot){const installed=JSON.parse(fs.readFileSync(path.join(config.installationRoot,'installation.json'),'utf8'));root=installed.current;if(path.dirname(path.resolve(root))!==path.join(path.resolve(config.installationRoot),'releases'))throw Error('Invalid installed release location')}
  const shared=!!config.workspace||process.env.CREWS_DESKTOP_SHARED==='1';
  const workspace=process.env.CREWS_DESKTOP_WORKSPACE||config.workspace||path.join(app.getPath('userData'),'workspace');
  const attached=process.env.CREWS_DESKTOP_DASHBOARD_URL;
  if(!attached)service=new (shared?SharedService:Service)({root,workspace,port:Number(process.env.CREWS_DESKTOP_PORT||config.port||18788),python:process.env.CREWS_PYTHON||config.python||'python3',runtime:process.env.CREWS_DESKTOP_RUNTIME||'codex'});
  if(config.codexDirectory)process.env.PATH=config.codexDirectory+path.delimiter+(process.env.PATH||'');
  const url=attached?existingDashboard(attached):await service.start(),origin=new URL(url).origin;
  let chatAvailable=!attached;
  if(attached){try{const r=await fetch(origin+'/runtime-info');chatAvailable=r.ok&&(await r.json()).chat===true}catch{}}
  session.defaultSession.setPermissionRequestHandler((_wc,_permission,callback)=>callback(false));
  session.defaultSession.setPermissionCheckHandler(()=>false);
  window=new BrowserWindow({width:1280,height:900,minWidth:760,minHeight:600,title:'Crews Bot — Local Candidate',webPreferences:{nodeIntegration:false,contextIsolation:true,sandbox:true,webSecurity:true}});
  window.webContents.setWindowOpenHandler(({url:target})=>{const link=new URL(target);if(link.origin===origin&&link.pathname==='/artifact')window.webContents.downloadURL(link.href);return {action:'deny'}});
  window.webContents.on('will-navigate',(event,target)=>{if(new URL(target).origin!==origin)event.preventDefault()});
  window.webContents.on('will-attach-webview',event=>event.preventDefault());
  if(service?.child&&!shared)service.child.on('exit',()=>{if(!quitting)dialog.showErrorBox('Local service stopped','Saved tasks remain on disk. Quit and reopen to reconnect. Running native tasks may continue; do not resend uncertain work.')});
  Menu.setApplicationMenu(Menu.buildFromTemplate([{role:'appMenu'},{label:'Workspace',submenu:[{label:'Dashboard',click:()=>window.loadURL(url)},{label:'Codex conversation',enabled:chatAvailable,click:()=>window.loadURL(origin+'/conversation')}]},{role:'editMenu'},{role:'viewMenu'},{role:'windowMenu'}]));
  await window.loadURL(url);
 }).catch(async error=>{dialog.showErrorBox('Crews Bot could not start',error.message);if(service)await service.stop();app.quit()});
 app.on('window-all-closed',()=>app.quit());
 process.on('SIGTERM',()=>app.quit());
 process.on('SIGINT',()=>app.quit());
 app.on('before-quit',event=>{if(quitting)return;event.preventDefault();quitting=true;Promise.resolve(service?.stop()).finally(()=>app.quit())});
}
