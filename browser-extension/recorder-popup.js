'use strict';
(async()=>{
 const root=document.getElementById('recorder'), note=document.getElementById('record-note'), go=document.getElementById('record-go'),
  permission=document.getElementById('record-consent'), stop=document.getElementById('record-stop');
 const [tab]=await chrome.tabs.query({active:true,currentWindow:true}), model=globalThis.collectRecorderModel, id=model.workId(tab?.url);
 if(!id)return;
 root.hidden=false;document.getElementById('open').hidden=true;
 document.getElementById('hint').textContent='转录当前抖音视频。音频只保存在本机。';
 const request=(type)=>chrome.runtime.sendMessage({target:'collect-recorder',type,tabId:tab.id});
 function show(r){
  const rec=r.recording, same=rec?.tabId===tab.id;
  go.hidden=!!rec;stop.hidden=!same;permission.disabled=!!rec;
  note.textContent=same?'正在录音：现在点抖音播放，从头播完。中途停止的录音会标为不完整。':rec?'另一个标签页正在录音。':r.last?.id===id?(r.last.ok?'音频已交给浏览器保存，查看下载中的 Collect 文件夹。':'这次未保存到原声，请看浏览器下载状态。'):'先关闭连播，打开声音、设为 1 倍速，回到开头暂停。';
 }
 let r=await request('status');if(r?.ok)show(r);
 permission.onchange=()=>{go.disabled=!permission.checked;};
 go.onclick=async()=>{go.disabled=true;try{const v=await request('begin');if(!v?.ok)throw Error(v?.error);show(v);}catch(e){note.textContent=e.message||'未能开始录音。';go.disabled=false;}};
 stop.onclick=async()=>{stop.disabled=true;try{const v=await request('stop');note.textContent=v?.ok?'正在保存不完整录音。':v?.error||'未能保存。';}finally{stop.disabled=false;}};
})().catch(()=>{});
