'use strict';
let active=null;
function clean(s){clearTimeout(s.timer);s.stream.getTracks().forEach(t=>t.stop());s.ctx?.close().catch(()=>{});}
function stop(s,coverage,discard=false){
  if(s.stopping)return;s.stopping=true;s.coverage=coverage;s.discard=discard;
  if(s.rec.state!=='inactive')s.rec.stop();
}
async function start(m){
  if(active)throw Error('已有录音。');
  const stream=await navigator.mediaDevices.getUserMedia({audio:{mandatory:{chromeMediaSource:'tab',chromeMediaSourceId:m.streamId}},video:false});
  const s={token:m.token,stream,chunks:[],coverage:'partial',startedAt:performance.now()};
  try {
    s.ctx=new AudioContext();
    s.ctx.createMediaStreamSource(stream).connect(s.ctx.destination); await s.ctx.resume();
    s.rec=new MediaRecorder(stream,{mimeType:'audio/webm;codecs=opus'});
    s.rec.ondataavailable=e=>{if(e.data?.size)s.chunks.push(e.data);};
    s.rec.onerror=()=>{s.chunks=[];stop(s,'partial');};
    s.rec.onstop=async()=>{
      clean(s);active=null;
      if(s.discard)return;
      const blob=new Blob(s.chunks,{type:'audio/webm'});
      const url=blob.size&&performance.now()-s.startedAt>500?URL.createObjectURL(blob):null;
      try{await chrome.runtime.sendMessage({target:'collect-recorder',type:'audio-finished',token:s.token,url,coverage:s.coverage});}
      finally{if(url)setTimeout(()=>URL.revokeObjectURL(url),120000);}
    };
    stream.getAudioTracks().forEach(t=>t.addEventListener('ended',()=>stop(s,'partial'),{once:true}));
    s.timer=setTimeout(()=>stop(s,'partial'),15*60*1000);
    s.rec.start(1000);active=s;
  }catch(e){clean(s);throw e;}
}
chrome.runtime.onMessage.addListener((m,s,reply)=>{
  if(s.id!==chrome.runtime.id||s.tab||m?.target!=='collect-audio')return false;
  if(m.type==='start'){start(m).then(()=>reply({ok:true}),()=>reply({ok:false,error:'浏览器未授权当前标签页的原声录制。'}));return true;}
  if(m.token===active?.token&&['stop','cancel'].includes(m.type)){stop(active,m.coverage,m.type==='cancel');reply({ok:true});}
  return false;
});
