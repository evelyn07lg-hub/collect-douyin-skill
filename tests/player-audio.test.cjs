const {readFileSync}=require('node:fs');
const {resolve}=require('node:path');
const {test}=require('node:test');
const assert=require('node:assert/strict');
const {runInNewContext}=require('node:vm');
const source=readFileSync(resolve(__dirname,'../src/douyin_viral_collector/player_audio.py'),'utf8');
const code=name=>source.split(name+'=r"""')[1].split('"""')[0];
const expected='/video/7635544720931917102';
const src='blob:https://www.douyin.com/local-test';
function fixture({initialTrack=false,protect=false,deny=false,change=false}={}){
 const location={pathname:expected,href:'https://www.douyin.com'+expected};
 const track={readyState:'live',muted:false,stop(){this.stopped=true}};
 const later=[];
 let calls=0,paused=0,captured=0;
 const eventTarget=new EventTarget();
 const v=Object.assign(eventTarget,{
  isConnected:true,currentSrc:src,currentTime:0,duration:1.2,readyState:1,videoWidth:300,videoHeight:500,loop:true,playbackRate:1.5,
  seekable:{length:1},getBoundingClientRect:()=>({left:0,top:0,right:300,bottom:500,width:300,height:500}),closest:()=>true,
  mediaKeys:protect?{}:null,pause(){paused++},
  captureStream(){captured++;return{getAudioTracks:()=>initialTrack||calls?[track]:[],getTracks:()=>[track]}},
  play(){calls++;if(deny)return Promise.reject(new Error('blocked'));
   if(initialTrack||calls>1){
    later.push(setTimeout(()=>{this.currentTime=.4;if(change)location.pathname='/video/other'},220));
    later.push(setTimeout(()=>{this.currentTime=1.2;this.ended=true;this.dispatchEvent(new Event('ended'))},450));
   }
   return Promise.resolve();
  }
 });
 class Recorder{
  static isTypeSupported(){return true}
  constructor(){this.state='inactive'}
  start(){this.state='recording'}
  stop(){this.state='inactive';this.ondataavailable({data:new Blob(['local fixture'])});this.onstop()}
 }
 class Stream{constructor(tracks){this.tracks=tracks}}
 const ctx={location,performance,setTimeout,clearTimeout,setInterval,clearInterval,Blob,btoa,Uint8Array,
  MediaStream:Stream,MediaRecorder:Recorder,innerWidth:1280,innerHeight:720,
  document:{querySelectorAll:()=>[v]},getComputedStyle:()=>({visibility:'visible'})};
 return {v,ctx,track,get calls(){return calls},get captured(){return captured},get paused(){return paused},
  cleanup:()=>later.forEach(clearTimeout)};
}
test('late metadata is not mistaken for an unplayable video',()=>{
 const f=fixture();const ready=runInNewContext(code('PLAYER_READY'),f.ctx);
 f.v.readyState=0; f.v.duration=NaN;
 assert.equal(ready({expected}),false);
 f.v.readyState=1; f.v.duration=1.2;
 assert.equal(ready({expected}).code,'ready');
});
test('same page can start recording when track appears only after normal play',async()=>{
 const f=fixture(),capture=runInNewContext(code('CAPTURE_AUDIO'),f.ctx);
 try{
  const result=await capture(f.v,{expected,src,duration:1.2});
  assert.equal(result.code,'complete');assert.equal(f.calls,2);assert.equal(f.captured,1);
  assert.equal(f.track.stopped,true);assert.equal(f.ctx.location.pathname,expected);
  assert.ok(f.paused>=3);assert.equal(f.v.loop,true);assert.equal(f.v.playbackRate,1.5);
 }finally{f.cleanup()}
});
test('protected media stops before capture and normal autoplay denial is reported',async()=>{
 for(const [settings,want] of [[{protect:true},'protected_media'],[{deny:true},'playback_needs_action']]){
  const f=fixture(settings),capture=runInNewContext(code('CAPTURE_AUDIO'),f.ctx);
  try{
   assert.equal((await capture(f.v,{expected,src,duration:1.2})).code,want);
   if(settings.protect)assert.equal(f.captured,0);
  }finally{f.cleanup()}
 }
});
test('navigation to another work rejects partial audio and does not pause the new work',async()=>{
 const f=fixture({initialTrack:true,change:true}),capture=runInNewContext(code('CAPTURE_AUDIO'),f.ctx);
 try{
  assert.equal((await capture(f.v,{expected,src,duration:1.2})).code,'work_changed');
  assert.equal(f.track.stopped,true);assert.equal(f.paused,1);
 }finally{f.cleanup()}
});
