"""Record only the verified ordinary browser video's own audio stream."""
import base64,json,hashlib
from pathlib import Path
from urllib.parse import urlsplit

def reusable_recording(work,root):
 import av
 expected=Path(root)/'player-recordings'/(hashlib.sha256((work['account_id']+str(work['id'])).encode()).hexdigest()+'.webm')
 meta=expected.with_suffix('.json')
 if not expected.is_file() or not meta.is_file():return None
 try:
  data=json.loads(meta.read_text(encoding='utf-8'))
  duration=float(data['duration'])
  if data.get('account_id')!=work['account_id'] or str(data.get('work_id'))!=str(work['id']) or not data.get('complete') or data.get('source')!='verified_visible_player_audio_recording':return None
  if urlsplit(data.get('url','')).path.rstrip('/')!='/video/'+str(work['id']) or data.get('elapsed',0)<duration*.97:return None
  with av.open(str(expected)) as container:
   if not container.streams.audio:return None
   actual=container.duration/av.time_base
   if abs(actual-duration)>max(2,duration*.01):return None
   container.seek(int(max(0,duration-3)*av.time_base))
   if not list(container.decode(audio=0)):return None
  return dict(data,path=str(expected),reused_verified_recording=True)
 except (OSError,ValueError,KeyError,TypeError):return None


class PlayerAudioError(ValueError):
 def __init__(self, code):
  self.code=code
  super().__init__(code)

PLAYER_READY=r"""({expected})=>{
 if(location.pathname.replace(/\/$/,'')!==expected) return {code:'work_changed'};
 const videos=[...document.querySelectorAll('video')].filter(v=>{
  const b=v.getBoundingClientRect(),css=getComputedStyle(v);
  return css.visibility==='visible'&&b.width>=150&&b.height>=150&&
    Math.max(0,Math.min(innerWidth,b.right)-Math.max(0,b.left))*
    Math.max(0,Math.min(innerHeight,b.bottom)-Math.max(0,b.top))>=b.width*b.height*.5;
 });
 const scoped=videos.filter(v=>v.closest('[data-e2e="video-detail"]'));
 const candidates=scoped.length?scoped:videos;
 if(candidates.length!==1)return false;
 const v=candidates[0];
 if(v.mediaKeys)return {code:'protected_media'};
 if(v.error)return {code:'player_load_error'};
 if(v.readyState<1||!Number.isFinite(v.duration)||!v.videoWidth||!v.videoHeight)return false;
 return {code:'ready',index:[...document.querySelectorAll('video')].indexOf(v),duration:v.duration,src:v.currentSrc};
}"""

def wait_for_player(page, work, timeout=22000):
 from playwright.sync_api import TimeoutError as PlaywrightTimeout
 expected='/video/'+str(work['id'])
 if not work.get('detail_verified') or urlsplit(page.url).path.rstrip('/')!=expected:
  raise PlayerAudioError('work_changed')
 try:
  handle=page.wait_for_function(PLAYER_READY,arg={'expected':expected},timeout=timeout,polling=250)
 except PlaywrightTimeout:
  raise PlayerAudioError('player_not_ready') from None
 try: info=handle.json_value()
 finally: handle.dispose()
 if info['code']!='ready':raise PlayerAudioError(info['code'])
 return page.locator('video').nth(info['index']),info

CAPTURE_AUDIO=r"""async(v,info)=>{
 const fail=code=>({code});
 const {expected,src,duration}=info;
 const same=()=>location.pathname.replace(/\/$/,'')===expected&&v.isConnected&&v.currentSrc===src;
 if(!same())return fail('work_changed');
 if(v.mediaKeys)return fail('protected_media');
 if(typeof v.captureStream!=='function'||typeof MediaRecorder==='undefined')return fail('audio_capture_unavailable');
 const initialLoop=v.loop, initialRate=v.playbackRate;
 let protectedMedia=false,stream,recorder;
 const encrypted=()=>{protectedMedia=true};
 const fault=()=>protectedMedia||v.mediaKeys?'protected_media':!same()?'work_changed':v.error?'player_load_error':null;
 const wait=ms=>new Promise(r=>setTimeout(r,ms));
 v.addEventListener('encrypted',encrypted);
 const rewind=async()=>{
  v.pause();
  if(v.currentTime>.035||v.ended){v.currentTime=0}
  const until=performance.now()+7000;
  while((v.seeking||v.currentTime>.035)&&!fault()&&performance.now()<until)await wait(100);
  return !v.seeking&&v.currentTime<=.035;
 };
 const startPlayback=async()=>{
  const until=performance.now()+9000;
  let answer;
  try{v.play().then(()=>{answer='playing'},()=>{answer='playback_needs_action'})}
  catch(e){return 'playback_needs_action'}
  while(!answer&&!fault()&&performance.now()<until)await wait(100);
  return fault()||answer||'playback_not_started';
 };
 try{
  if(!await rewind())return fail(fault()||'seek_incomplete');
  v.playbackRate=1;v.loop=false;
  stream=v.captureStream();
  if(!stream.getAudioTracks().length){
   // Some ordinary players expose their audio track only after playback starts.
   const started=await startPlayback();
   if(started!=='playing')return fail(started);
   const until=performance.now()+4000;
   while(!stream.getAudioTracks().length&&!fault()&&performance.now()<until)await wait(100);
   v.pause();
   if(fault())return fail(fault());
   if(!stream.getAudioTracks().length)return fail('no_audio_track');
   if(!await rewind())return fail(fault()||'seek_incomplete');
  }
  if(fault())return fail(fault());
  const tracks=stream.getAudioTracks();
  if(tracks.length!==1||tracks[0].readyState!=='live')return fail('no_audio_track');
  const audio=new MediaStream(tracks), chunks=[];
  const mimeType='audio/webm;codecs=opus';
  if(!MediaRecorder.isTypeSupported(mimeType))return fail('audio_capture_unavailable');
  recorder=new MediaRecorder(audio,{mimeType});
  return await new Promise(resolve=>{
   const started=performance.now(), startUrl=location.href;
   let failure=null, finished=false, last=0, lastMove=started, unmuted=false, stopping=false;
   const cleanup=()=>{clearInterval(timer);v.removeEventListener('ended',ended,true);};
   const stop=code=>{
    if(stopping)return;
    stopping=true;failure=code;
    if(recorder.state!=='inactive')recorder.stop();
    else{cleanup();resolve(fail(code||'recording_failed'))}
   };
   const ended=()=>{finished=v.currentTime>=duration-.15;last=Math.max(last,v.currentTime);stop(fault()||(!finished?'recording_incomplete':null))};
   const timer=setInterval(()=>{
    const issue=fault(),now=performance.now(),pos=v.currentTime;
    if(issue){stop(issue);return}
    if(pos>last+.02){last=pos;lastMove=now}
    if(!tracks[0].muted&&pos>.1)unmuted=true;
    if(v.ended){ended();return}
    if(now-lastMove>18000){stop('playback_stalled');return}
    if(now-started>(duration*2+30)*1000)stop('recording_incomplete');
   },150);
   recorder.ondataavailable=e=>{if(e.data.size)chunks.push(e.data)};
   recorder.onerror=()=>stop('recording_failed');
   recorder.onstop=async()=>{
    cleanup();
    try{
     if(failure||!finished||!unmuted||!chunks.length){resolve(fail(failure||'recording_incomplete'));return}
     const blob=new Blob(chunks,{type:'audio/webm'}), bytes=new Uint8Array(await blob.arrayBuffer()), pieces=[];
     for(let i=0;i<bytes.length;i+=32768)pieces.push(String.fromCharCode(...bytes.subarray(i,i+32768)));
     resolve({code:'complete',complete:true,duration,elapsed:(performance.now()-started)/1000,url:startUrl,observed_through:last,base64:btoa(pieces.join(''))});
    }catch(e){resolve(fail('recording_failed'))}
   };
   v.addEventListener('ended',ended,{once:true,capture:true});
   try{recorder.start(500);}
   catch(e){stop('recording_failed');return}
   startPlayback().then(code=>{if(code!=='playing')stop(code)});
  });
 }catch(e){return fail(fault()||'audio_capture_unavailable')}
 finally{
  v.removeEventListener('encrypted',encrypted);
  if(same()){v.pause();v.loop=initialLoop;v.playbackRate=initialRate;}
  if(stream)stream.getTracks().forEach(t=>t.stop());
 }
}"""

def record_visible_audio(page,work,root,player=None):
 import av
 cached=reusable_recording(work,root)
 if cached:return cached
 v,info=player or wait_for_player(page,work)
 duration=info['duration']
 if not 1<duration<=600:raise PlayerAudioError('duration_out_of_budget')
 from .progress import progress
 progress(f'正在读取完整音轨：约 {round(duration)} 秒，不刷新页面')
 result=v.evaluate(CAPTURE_AUDIO,dict(info,expected='/video/'+str(work['id'])))
 if result['code']!='complete':raise PlayerAudioError(result['code'])
 data=base64.b64decode(result.pop('base64'),validate=True)
 folder=Path(root)/'player-recordings';folder.mkdir(exist_ok=True)
 path=folder/(hashlib.sha256((work['account_id']+str(work['id'])).encode()).hexdigest()+'.webm')
 pending=path.with_suffix('.partial.webm')
 try:
  pending.write_bytes(data)
  with av.open(str(pending)) as c:
   frames=list(c.decode(audio=0))
   if not frames:raise PlayerAudioError('no_audio_frames')
   first=min(f.time or 0 for f in frames);last=max((f.time or 0)+f.samples/f.sample_rate for f in frames);actual=last-first
   if abs(actual-duration)>max(1.25,duration*.015) or result['elapsed']<duration*.97:
    raise PlayerAudioError('recording_duration_mismatch')
   if not any((abs(f.to_ndarray())>1e-5).any() for f in frames):raise PlayerAudioError('silent_audio')
  from .media import ffmpeg_executable
  import subprocess
  if path.exists():raise PlayerAudioError('recording_file_exists')
  subprocess.run([ffmpeg_executable(),'-nostdin','-v','error','-n','-i',str(pending),'-map','0:a:0','-c:a','copy',str(path)],check=True,capture_output=True)
  result.update(source='verified_visible_player_audio_recording',account_id=work['account_id'],work_id=work['id'],path=str(path),decoded_seconds=actual,remuxed_without_reencoding=True)
  path.with_suffix('.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
  return result
 finally:pending.unlink(missing_ok=True)
