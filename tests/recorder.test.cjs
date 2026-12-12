const test=require('node:test'), assert=require('node:assert/strict'), fs=require('node:fs'), vm=require('node:vm');
const root='browser-extension/';
const src=f=>fs.readFileSync(root+f,'utf8');
const model=require('../browser-extension/recorder-model');
const vid='7710971806751952163';
test('direct Douyin video only; skips unrelated, notes, and unsafe URLs',()=>{
 assert.equal(model.workId('https://www.douyin.com/video/'+vid+'?foo=1'),vid);
 for(const raw of ['https://www.douyin.com/note/'+vid,'https://www.douyin.com.evil.test/video/'+vid,'https://u:p@www.douyin.com/video/'+vid,'file:///video/'+vid])assert.equal(model.workId(raw),null);
 assert.equal(model.classify('ended',{valid:true,seeked:false}),'full');
 for(const reason of ['navigation','seek','manual','closed','protected'])assert.equal(model.classify(reason,{valid:true,seeked:false}),'partial');
 assert.equal(model.classify('ended',{valid:false,seeked:false}),'partial');
});
test('worker requires extension popup; records and saves only the authorized current tab',async()=>{
 let message, update, removed, tabUrl='https://www.douyin.com/video/'+vid;
 const files=[], audio=[], data={};
 const ext='chrome-extension://collect/';
 const hook=set=>({addListener:set});
 const ctx=vm.createContext({URL,crypto:require('node:crypto').webcrypto});
 ctx.chrome={
  runtime:{id:'collect',getURL:p=>ext+p,onMessage:hook(f=>message=f),getContexts:async()=>[],
   sendMessage:async m=>{audio.push(m);return {ok:true};}},
  tabs:{get:async()=>({url:tabUrl,active:true}),sendMessage:async()=>({ok:true}),
   onUpdated:hook(f=>update=f),onRemoved:hook(f=>removed=f)},
  scripting:{executeScript:async x=>x.func?[{result:true}]:[{frameId:0}]},
  storage:{session:{get:async k=>typeof k==='string'?{[k]:data[k]}:data,
    set:async v=>Object.assign(data,v),remove:async k=>{delete data[k];}}},
  offscreen:{createDocument:async()=>{}},
  tabCapture:{getMediaStreamId:async({targetTabId})=>{assert.equal(targetTabId,7);return 'stream';}},
  downloads:{download:async x=>{files.push(x);return 1;}}
 };
 ctx.importScripts=p=>vm.runInContext(src(p),ctx);
 vm.runInContext(src('recorder-worker.js'),ctx);
 const send=(props,s)=>new Promise(resolve=>{
   const pending=message({target:'collect-recorder',...props},s,resolve);if(!pending)resolve(null);
 });
 const popup={id:'collect',url:ext+'popup.html'};
 const off={id:'collect',url:ext+'recorder-offscreen.html'};
 assert.equal(await send({type:'begin',tabId:7},{id:'collect',url:tabUrl,tab:{id:7}}),null);
 assert.equal(audio.length,0);
 const rec=await send({type:'begin',tabId:7},popup);
 assert.equal(rec.ok,true);assert.equal(audio[0].streamId,'stream');
 const token=rec.recording.token;
 const bad=await send({type:'player-stop',reason:'ended',token,detail:{valid:true,seeked:false}},{id:'collect',url:tabUrl,tab:{id:8}});
 assert.equal(bad.ok,false);
 await send({type:'player-stop',reason:'ended',token,detail:{valid:true,seeked:false}},{id:'collect',url:tabUrl,tab:{id:7}});
 assert.equal(audio.at(-1).coverage,'full');
 await send({type:'audio-finished',token,url:'blob:'+ext+'abc',coverage:'full'},off);
 assert.equal(files[0].filename,'Collect/collect-douyin-'+vid+'-full.webm');
 const reopened=await send({type:'status'},popup);assert.equal(reopened.recording,null);
 assert.equal(reopened.last.ok,true);
 tabUrl='https://example.com/video/'+vid;
 assert.equal((await send({type:'begin',tabId:7},popup)).ok,false);
});
