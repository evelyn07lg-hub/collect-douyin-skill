(() => {
  if(globalThis.collectAudioGuard)return;
  globalThis.collectAudioGuard=true;
  chrome.runtime.onMessage.addListener((m,s,reply)=>{
    if(s.id!==chrome.runtime.id||m?.type!=='collect-audio-arm')return;
    const current=()=>location.origin==='https://www.douyin.com'&&location.pathname.replace(/\/$/,'')==='/video/'+m.id;
    const candidates=[...document.querySelectorAll('video')].filter(v=>v.getBoundingClientRect().width>0&&v.getBoundingClientRect().height>0&&Number.isFinite(v.duration)&&v.duration>0);
    const v=candidates.length===1?candidates[0]:null;
    if(!current()||!v||!v.paused||v.currentTime>=0.15||v.muted||v.volume===0||v.playbackRate!==1||v.mediaKeys){reply({ok:false});return;}
    globalThis.collectAudioGuardAbort?.();
    const src=v.currentSrc, duration=v.duration, ctrl=new AbortController();
    let began=false, stopped=false;
    const stop=(reason)=>{
      if(stopped)return;stopped=true;clearInterval(timer);ctrl.abort();
      chrome.runtime.sendMessage({target:'collect-recorder',type:'player-stop',token:m.token,reason,
        detail:{valid:began&&current()&&v.currentSrc===src&&v.currentTime>=duration-.35,seeked:reason==='seek'}}).catch(()=>{});
    };
    const on=(ev,f)=>v.addEventListener(ev,f,{capture:true,signal:ctrl.signal});
    on('playing',()=>{began=true;});
    on('ended',()=>stop('ended'));
    on('seeking',()=>stop('seek'));
    on('ratechange',()=>stop('rate'));
    on('volumechange',()=>{if(v.muted||v.volume===0)stop('muted');});
    on('emptied',()=>stop('switched'));
    on('encrypted',()=>stop('protected'));
    const timer=setInterval(()=>{if(!current()||!v.isConnected||v.currentSrc!==src||[...document.querySelectorAll('video,audio')].some(a=>a!==v&&!a.paused&&!a.muted&&a.volume>0))stop('switched');},200);
    const watchdog=setTimeout(()=>stop('timeout'),15*60*1000);
    globalThis.collectAudioGuardAbort=()=>{stopped=true;clearInterval(timer);clearTimeout(watchdog);ctrl.abort();};
    reply({ok:true});
  });
})();
