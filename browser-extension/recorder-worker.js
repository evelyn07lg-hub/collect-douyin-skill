'use strict';
importScripts('recorder-model.js');
const R=globalThis.collectRecorderModel;
const OFF='recorder-offscreen.html', POP=chrome.runtime.getURL('popup.html'), REC='collect:recording', LAST='collect:last-recording';
let starting=false;
async function state(){return (await chrome.storage.session.get(REC))[REC];}
async function offscreen(){
  const contexts=await chrome.runtime.getContexts({contextTypes:['OFFSCREEN_DOCUMENT'],documentUrls:[chrome.runtime.getURL(OFF)]});
  if(!contexts.length)await chrome.offscreen.createDocument({url:OFF,reasons:['USER_MEDIA','BLOBS'],justification:'Record audible playback of the selected Douyin video to a local file after the user presses Record.'});
}
async function begin(tabId){
  if(starting||await state())throw Error('已有一条录音，请先完成或停止。');
  starting=true;
  let rec;
  try{
    const tab=await chrome.tabs.get(tabId), id=R.workId(tab.url);
    if(!tab.active||!id)throw Error('请打开当前授权使用的抖音视频详情页。');
    const token=crypto.randomUUID();
    const [check]=await chrome.scripting.executeScript({target:{tabId},func:()=>{
      const videos=[...document.querySelectorAll('video')].filter(v=>v.getBoundingClientRect().width>0&&v.getBoundingClientRect().height>0&&Number.isFinite(v.duration)&&v.duration>0);
      const v=videos.length===1?videos[0]:null;
      return !!(v&&v.paused&&!v.ended&&v.currentTime<0.15&&!v.muted&&v.volume>0&&v.playbackRate===1&&v.duration<=900&&!v.mediaKeys&&
        ![...document.querySelectorAll('video,audio')].some(a=>a!==v&&!a.paused&&!a.muted&&a.volume>0));
    }});
    if(!check?.result)throw Error('请关连播、开声音、调回 1 倍速，把单条视频拖到开头并暂停。暂不支持受保护或超过 15 分钟的视频。');
    await offscreen();
    const streamId=await chrome.tabCapture.getMediaStreamId({targetTabId:tabId});
    rec={token,tabId,id};
    await chrome.storage.session.set({[REC]:rec,[LAST]:null});
    const result=await chrome.runtime.sendMessage({target:'collect-audio',type:'start',id,token,streamId});
    if(!result?.ok)throw Error(result?.error||'没能开始录音。');
    const [guard]=await chrome.scripting.executeScript({target:{tabId},files:['recorder-page.js']});
    if(guard?.frameId!==0)throw Error('未能监控播放器状态。');
    const armed=await chrome.tabs.sendMessage(tabId,{type:'collect-audio-arm',token,id});
    if(!armed?.ok)throw Error('播放器已变化，请回到原视频重试。');
    return {ok:true,recording:rec};
  }catch(err){
    if(rec){await chrome.runtime.sendMessage({target:'collect-audio',type:'cancel',token:rec.token}).catch(()=>{});await chrome.storage.session.remove(REC);}
    throw err;
  }finally{starting=false;}
}
async function stop(rec,reason,detail){
  if(!rec)return {ok:false,error:'当前没有录音。'};
  if(reason==='protected'){
    await chrome.runtime.sendMessage({target:'collect-audio',type:'cancel',token:rec.token}).catch(()=>{});
    await chrome.storage.session.remove(REC);
    await chrome.storage.session.set({[LAST]:{id:rec.id,ok:false}});
    return {ok:false,error:'受保护的播放内容不录制。'};
  }
  const result=await chrome.runtime.sendMessage({target:'collect-audio',type:'stop',token:rec.token,coverage:R.classify(reason,detail)});
  if(!result?.ok){await chrome.storage.session.remove(REC);return {ok:false,error:result?.error||'未取得原声。'};}
  return {ok:true};
}
chrome.runtime.onMessage.addListener((m,s,reply)=>{
  if(s.id!==chrome.runtime.id||m?.target!=='collect-recorder')return false;
  const popup=s.url===POP&&!s.tab, off=s.url===chrome.runtime.getURL(OFF)&&!s.tab;
  let task;
  if(popup&&m.type==='begin')task=begin(m.tabId);
  if(popup&&m.type==='status')task=(async()=>{const v=await chrome.storage.session.get([REC,LAST]);return {ok:true,recording:v[REC]||null,last:v[LAST]||null};})();
  if(popup&&m.type==='stop')task=state().then(r=>r?.tabId===m.tabId?stop(r,'manual'):({ok:false,error:'请回到开始录音的视频。'}));
  if(s.tab&&m.type==='player-stop')task=state().then(r=>{
    if(r?.token!==m.token||r.tabId!==s.tab.id||R.workId(s.url)!==r.id)return {ok:false};
    return stop(r,m.reason,m.detail);
  });
  if(off&&m.type==='audio-finished')task=(async()=>{
    const r=await state();if(!r||r.token!==m.token)return {ok:false};
    await chrome.storage.session.remove(REC);
    try{
      if(!m.url||!String(m.url).startsWith('blob:'+chrome.runtime.getURL('').slice(0,-1)+'/'))throw Error('未取得可保存的原声。');
      const coverage=m.coverage==='full'?'full':'partial';
      const filename='Collect/collect-douyin-'+r.id+'-'+coverage+'.webm';
      await chrome.downloads.download({url:m.url,filename,conflictAction:'uniquify'});
      await chrome.storage.session.set({[LAST]:{id:r.id,coverage,ok:true}});
      return {ok:true};
    }catch(err){await chrome.storage.session.set({[LAST]:{id:r.id,ok:false}});return {ok:false};}
  })();
  if(!task)return false;
  task.then(reply,err=>reply({ok:false,error:err?.message||'操作未完成。'}));return true;
});
chrome.tabs.onUpdated.addListener((id,change)=>{
  if(change.status!=='loading'&&!change.url)return;
  state().then(r=>{if(r?.tabId===id&&(change.status==='loading'||R.workId(change.url)!==r.id))return stop(r,'navigation');}).catch(()=>{});
});
chrome.tabs.onRemoved.addListener(id=>state().then(r=>{if(r?.tabId===id)return stop(r,'closed');}).catch(()=>{}));
