importScripts('recorder-worker.js');
// Only navigates one tab when the user clicks a link in Collect. No fetches or scheduled searches.
function checked(raw, kind) {
  try {
    const u=new URL(raw);
    return u.origin==='https://www.douyin.com' && !u.username && !u.password &&
      (kind==='search'? /^\/search(?:\/[^/]+)?\/?$/.test(u.pathname) : /^\/user\/[\w-]+\/?$/.test(u.pathname))
      ? u.origin + u.pathname : null;
  } catch {return null;}
}
chrome.runtime.onMessage.addListener((msg,sender,respond)=>{
  if(msg?.type!=='collect-open-peer-tab'||sender.id!==chrome.runtime.id||!sender.tab?.id||
    !(checked(sender.url,'profile')||checked(sender.url,'search')))return false;
  const seed=checked(msg.session?.seed?.url,'profile');
  const dest=['search','profile'].includes(msg.kind)&&checked(msg.url,msg.kind);
  if(!seed||!dest){respond({ok:false});return false;}
  const session={seed:{url:seed,name:String(msg.session.seed.name||'').slice(0,100),
    keywords:Array.isArray(msg.session.seed.keywords)?msg.session.seed.keywords.slice(0,6).map(w=>String(w).slice(0,60)):[]},
    keyword:String(msg.session.keyword||'').slice(0,60),view:msg.session.view==='works'?'works':'peers'};
  (async()=>{
    // Reserve a concrete tab ID before site navigation, so reopening another search cannot swap the reference.
    const tab=await chrome.tabs.create({url:'about:blank',openerTabId:sender.tab.id,active:true});
    try{
      await chrome.storage.session.set({['peer:tab:'+tab.id]:session});
      await chrome.tabs.update(tab.id,{url:dest});
      respond({ok:true});
    }catch{respond({ok:false});}
  })().catch(()=>respond({ok:false}));
  return true;
});
chrome.tabs.onRemoved.addListener(tabId=>{chrome.storage.session.remove('peer:tab:'+tabId).catch(()=>{});});
