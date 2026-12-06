/* A rejected stale token is safe to refresh: the server guarantees no action ran.
   Never retry network errors, business conflicts, or ambiguous responses. */
(()=>{
 const original=window.fetch.bind(window);let token=null,refreshing=null;
 async function refresh(){
  if(!refreshing)refreshing=(async()=>{
   const response=await original('/action-session',{headers:{'X-Crews-Session':'refresh'},cache:'no-store'});
   if(!response.ok)throw Error('Service connection changed. Reload this page; your action was not applied.');
   const data=await response.json();if(typeof data.token!=='string'||!data.token)throw Error('Unable to renew page session. Reload this page.');
   token=data.token;return token;
  })().finally(()=>{refreshing=null});
  return refreshing;
 }
 window.fetch=async(input,options)=>{
  // Existing product calls use URLs and replayable JSON strings. Do not wrap
  // streams, Request objects, uploads, or calls to another origin.
  const url=typeof input==='string'?new URL(input,location.href):null;
  const headers=new Headers(options?.headers);
  if(!url||url.origin!==location.origin||options?.method?.toUpperCase()!=='POST'||!headers.has('X-Dashboard-Token')||typeof options.body!=='string')return original(input,options);
  if(token)headers.set('X-Dashboard-Token',token);
  const response=await original(input,{...options,headers});
  if(response.status!==403)return response;
  let rejected;try{rejected=await response.clone().json()}catch{return response}
  if(rejected.code!=='stale_action_token'||rejected.action_applied!==false)return response;
  headers.set('X-Dashboard-Token',await refresh());
  return original(input,{...options,headers});
 };
})();
