const openButton=document.getElementById('open');
const hint=document.getElementById('hint');
async function active(){
 const [tab]=await chrome.tabs.query({active:true,currentWindow:true});
 const url=new URL(tab?.url||'about:blank');
 if(url.origin!=='https://www.douyin.com'||!(/^\/user\/[\w-]+\/?$/.test(url.pathname)||/^\/search(?:\/|$)/.test(url.pathname)))return null;
 const stored=await chrome.storage.session.get('peer:tab:'+tab.id);
 return {tab,search:/^\/search(?:\/|$)/.test(url.pathname),session:stored['peer:tab:'+tab.id]||null};
}
active().then(state=>{
 if(state?.search){openButton.textContent='继续找同行';hint.textContent='打开浮窗，同时读取当前已显示的候选。';}
 else if(state?.session){openButton.textContent=state.session.view==='works'?'筛高赞作品':'查看这个候选';hint.textContent='保留刚才的参考博主和候选名单。';}
}).catch(()=>{});
openButton.addEventListener('click',async()=>{
 openButton.disabled=true;
 try {
  const state=await active();
  if(!state){hint.textContent='请打开电脑版抖音的博主主页或搜索结果页。';return;}
  const target={tabId:state.tab.id};
  await chrome.scripting.executeScript({target,func:(s)=>{globalThis.__collectLaunch=s;},args:[{session:state.session,resume:state.search||!!state.session}]});
  await chrome.scripting.executeScript({target,files:['model.js','peers-model.js','panel.js','works.js','peers.js']});
  window.close();
 } catch {hint.textContent='这次未能打开浮窗。请在抖音页面刷新后再点一次。';}
 finally {openButton.disabled=false;}
});
