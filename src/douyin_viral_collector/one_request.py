"""One local batch: verified homepage -> threshold -> authorized source -> Word."""
import argparse
from contextlib import contextmanager
import json
from pathlib import Path
import re
from urllib.parse import urlsplit
from uuid import uuid4

from .browser import BrowserBlocked, BrowserCollector, PUBLIC_PREFIX
from .browser_choice import launch_browser
from .likes_display import displayed_value, shown_meets
from .media import media_paths, model_is_ready
from .playback_transcript import export_word, stage, work_id
from .service import Service
from .storage import lock

ROOT=Path(__file__).resolve().parents[2]
PROFILE=re.compile(r'/user/([A-Za-z0-9_-]{3,180})/?')
THRESHOLD=re.compile(r'([0-9]+(?:\.[0-9]+)?\s*[万亿]?)\s*赞\s*(?:及?以上|起)')

def profile_id(value):
    try:
        u=urlsplit(value)
        m=PROFILE.fullmatch(u.path)
        return m[1] if m and u.scheme=='https' and u.netloc in ('www.douyin.com','douyin.com') and m[1]!='self' else None
    except ValueError:
        return None

def request_target(request, profile, minimum, base, creator=None):
    if minimum is None:
        terms=THRESHOLD.findall(request or '')
        if len(terms)!=1:
            raise ValueError('请给一个明确门槛，例如「3万赞以上」；明确比较精确数字时使用普通核验入口。')
        value=displayed_value(terms[0].replace(' ',''))
        if value is None or value!=int(value):
            raise ValueError('点赞门槛必须能换算为整数。')
        minimum=int(value)
    if isinstance(minimum,bool) or not 0<=minimum<=2**53-1:
        raise ValueError('点赞门槛超出范围。')
    profiles=base.get('public_profiles',[])
    if profile:
        selected=profile_id(profile)
        if not selected:
            raise ValueError('请使用已核对的抖音网页版主页链接。')
    else:
        urls={i for u in re.findall(r'https://(?:www\.)?douyin\.com/user/[A-Za-z0-9_-]+',request or '') if (i:=profile_id(u))}
        if len(urls)>1:
            raise ValueError('一次只处理一个主页。')
        if urls: selected=urls.pop()
        elif creator:
            from .creator_search import create_query
            name,_=create_query(creator)
            return None,minimum,name
        else:
            names={p['sec_uid'] for p in profiles if p.get('name_verified') and p.get('name') and p['name'] in (request or '')}
            if len(names)!=1:
                raise ValueError('未唯一确认博主。请用 --creator 传入准确昵称，或用 --profile 传入主页。')
            selected=names.pop()
    prior=next((p for p in profiles if p.get('sec_uid')==selected and p.get('name_verified')),None)
    return selected, minimum, (prior or {}).get('name')

def picked(cards,minimum):
    yes=[];unknown=0
    for c in cards:
        eligible=shown_meets(c.get('likes_display'),minimum)
        if eligible:yes.append(c)
        elif eligible is None:unknown+=1
    return sorted(yes,key=lambda c:displayed_value(c.get('likes_display')),reverse=True),unknown

@contextmanager
def open_local_browser(config, browser_root):
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        try: context=launch_browser(p,config,browser_root)
        except Exception as exc: raise BrowserBlocked('browser_unavailable: 无法以安全模式启动浏览器。请检查 Chrome/Edge 和 Collect 浏览器窗口，不要关闭沙盒。') from exc
        try: yield context
        finally: context.close()

def verify_home(collector,page,uid,known_name):
    url='https://www.douyin.com/user/'+uid
    collector.open(page,url)
    heading=page.locator('h1').first
    from playwright.sync_api import TimeoutError as PlaywrightTimeout
    try:
        heading.wait_for(state='visible',timeout=13000)
    except PlaywrightTimeout:
        collector.guard(page)  # Prefer an explicit login or platform error over a generic timeout.
        raise BrowserBlocked('browser_action_required: profile_not_loaded') from None
    collector.guard(page)
    name=heading.inner_text().strip()
    if not name or page.title()!=name+'的抖音 - 抖音':
        raise BrowserBlocked('profile_unverified: 未将页面核对为指定博主。')
    if known_name and known_name!=name:
        raise BrowserBlocked('profile_identity_changed: 主页昵称变更，需重新核对。')
    return {'sec_uid':uid,'name':name,'name_verified':True,'url':url}

def work_row(card):
    return {'id':card['id'],'url':card['url'],'title':card.get('description') or '未核实标题',
            'likes_display':card.get('likes_display'),'status':'processing_incomplete',
            'basis':'本条处理未完成，没有可交付的逐字稿。'}

AUDIO_DIAGNOSTICS = {
    'player_not_ready':'视频播放器没在等待时间内加载完成；没有刷新重试。',
    'player_load_error':'抖音播放器无法加载这条视频。',
    'work_changed':'播放器切到了其他作品，已停止读取。',
    'protected_media':'平台限制取音，未录制。',
    'audio_capture_unavailable':'浏览器播放器没有提供可读取的音轨。',
    'playback_needs_action':'浏览器要求手动启动播放，本轮未录制。',
    'playback_not_started':'视频未能开始播放。',
    'playback_stalled':'视频播放中断，未保存不完整原声。',
    'no_audio_track':'视频已打开，但播放器没有提供音轨。',
    'audio_decoder_missing':'缺少本地音频解码组件，尚未读取原声。',
    'silent_audio':'读取到的音轨是静音，未作为逐字稿来源。',
    'recording_duration_mismatch':'音频长度与视频不符，未作为逐字稿来源。',
    'duration_out_of_budget':'视频长度超出本次自动读取范围。',
}

def read_sources(service, browser_root, uid, minimum, known_name, authorized, model_ready, max_scrolls, max_works, official_cli=None):
    collector=BrowserCollector(service)
    result={'works':[],'profile':None,'coverage':None,'blocked':None,'pending_likes':0,'matched':0}
    try:
        with lock(browser_root/'collect.lock'), open_local_browser(service.config,browser_root) as context:
            page=context.new_page()
            try:
                if uid is None:
                    from .creator_search import resolve_verified
                    resolution=resolve_verified(collector,page,known_name)
                    result['creator_resolution']=resolution
                    if resolution['status']!='resolved':
                        result['blocked']=resolution.get('blocked') or resolution['status']
                        return result
                    profile=resolution['profile']
                    uid=profile['sec_uid']
                else:
                    profile=verify_home(collector,page,uid,known_name)
                result['profile']=profile
                service.config['public_profiles']=[profile]
                result['coverage']=collector.scan_profile(page,profile,True,max_scrolls,already_open=True)
            finally:
                page.close()
            cards=[json.loads(r['payload']) for r in service.store.rows(
                'SELECT payload FROM browser_candidates WHERE account_id=?',(PUBLIC_PREFIX+uid,))]
            matches, result['pending_likes']=picked(cards,minimum)
            result['matched']=len(matches)
            for i,c in enumerate(matches):
                row=work_row(c)
                result['works'].append(row)
                if not work_id(c.get('url')):
                    row.update(status='not_video',basis='图文没有视频口播；未把图文正文当逐字稿。');continue
                if i>=max_works:
                    row.update(status='batch_limit',basis='超出本次安全批量上限，尚未打开。');continue
                if result['blocked']:
                    row.update(status='access_blocked',basis='平台访问中断，未继续打开。');continue
                if not authorized:
                    row.update(status='authorization_needed',basis='筛选已完成；转录须有权使用原视频。');continue
                if official_cli:
                    from .official_text import get
                    body,problem=get(official_cli,c['id'],{c['id']})
                    if body:
                        row.update(status='official_text',body=body,basis='抖音官方文本，未和原声逐句核对。')
                        continue
                    row['official_note']=problem
                if not model_ready:
                    row.update(status='model_missing',basis='本机语音转写模型未准备好，尚未录音。');continue
                detail=context.new_page()
                try:
                    actual=collector.detail(detail,c)
                    detail_result=shown_meets(actual.get('likes_display'),minimum)
                    if detail_result is False:
                        row.update(status='below_threshold_now',basis='详情页当前显示点赞低于门槛，本轮未转录。')
                        continue
                    if detail_result is None:
                        row.update(status='likes_unverified',basis='详情页未显示可判断的点赞数，本轮未转录。')
                        continue
                    paths=media_paths(actual,service.root)
                    if len(paths)==1:
                        row.update(status='source_ready',basis='已取得可用原声。',_path=paths[0],_actual=actual)
                    else:
                        code=actual.get('capture_issue') or actual.get('media_source_status',{}).get('reason')
                        row.update(status='source_unavailable',reason=code,basis=AUDIO_DIAGNOSTICS.get(
                            code,'没有得到可核验的完整原声。'))
                except BrowserBlocked as exc:
                    result['blocked']=str(exc)[:180];row.update(status='access_blocked',basis='平台访问中断，已停止本轮。')
                except Exception as exc:
                    row.update(status='source_unavailable',basis='本条原声或详情未完成核验。',reason=type(exc).__name__)
                finally:
                    detail.close()
    except (BrowserBlocked,ImportError,TimeoutError) as exc:
        result['blocked']=str(exc)[:180]
    except Exception as exc:
        result['blocked']='browser_check_incomplete: '+type(exc).__name__
    return result

def execute(workspace,output,request=None,profile=None,minimum=None,authorize_media=False,model=None,
            max_scrolls=12,max_works=20,official_cli=None,own_profile=False,creator=None,browser=None):
    if output.exists() or output.suffix.lower()!='.docx':
        raise ValueError('请给一个未使用的 .docx 输出位置。')
    if not 1<=max_works<=50 or not 0<=max_scrolls<=30:
        raise ValueError('单次最多打开 50 个作品和 30 轮主页滚动。')
    source=workspace/'config.json'
    base=json.loads((source if source.is_file() else ROOT/'config.example.json').read_text(encoding='utf-8-sig'))
    if browser:base['browser']=browser
    if bool(official_cli)!=bool(own_profile):
        raise ValueError('官方 CLI 仅处理本人已授权的主页，须显式指定。')
    root=(workspace/base.get('data_dir','data')).resolve()
    aliases=root/'transcript-known-profiles.json'
    if aliases.is_file():
        try:
            hints=json.loads(aliases.read_text(encoding='utf-8'))
            base['public_profiles']=[*base.get('public_profiles',[]),*(p for p in hints if p.get('name_verified'))]
        except (ValueError,TypeError,AttributeError):
            pass
    uid, minimum, name=request_target(request,profile,minimum,base,creator=creator)
    if official_cli and uid is None:
        raise ValueError('读取本人官方文本时请明确传入已授权主页，不按昵称猜测。')
    root.mkdir(parents=True,exist_ok=True)
    job=root/'transcript-batches'/uuid4().hex;job.mkdir(parents=True)
    runtime=base.copy()
    runtime.update(data_dir='data',mode='browser',public_profiles=[],accounts=[],minimum_likes=minimum,transcript_batch=True,
                   caption_only_work_ids=[],wps={'enabled':False},schedule={'enabled':False})
    runtime.pop('append_policy',None)
    runtime['media_sources']={'authorized_player_download':authorize_media,'browser_buffer_only':True,
                              'browser_capture_when_needed':authorize_media}
    runtime['proofreading']=dict(base.get('proofreading',{}),video_subtitles=dict(
        base.get('proofreading',{}).get('video_subtitles',{}),enabled=True))
    config=job/'config.json';config.write_text(json.dumps(runtime,ensure_ascii=False),encoding='utf-8')
    model=model or Path(base.get('model','models/faster-whisper-small'))
    if not model.is_absolute():
        model=(workspace/model if (workspace/model).is_dir() else ROOT/model)
    service=Service(config)
    try:
        result=read_sources(service,root,uid,minimum,name,authorize_media,model_is_ready(model),max_scrolls,max_works,official_cli)
        cache=root/'batch-transcript-cache';cache.mkdir(exist_ok=True)
        cues=job/'subtitles';cues.mkdir(exist_ok=True)
        for item in result['works']:
            path=item.pop('_path',None); actual=item.pop('_actual',None)
            if not path:continue
            try:
                from .subtitles import extract_subtitles
                sub=extract_subtitles(actual,service.root,runtime['proofreading']['video_subtitles'])
                if sub.get('status')=='extracted':
                    (cues/(item['id']+'.json')).write_text(json.dumps(sub,ensure_ascii=False),encoding='utf8')
            except Exception:
                pass  # Do not lose usable audio when there were no reliable picture subtitles.
            try:
                item.update(stage(cache,item,path,model,cues,runtime['proofreading'].get('asr_vocabulary',[])))
            except Exception as exc:
                item.update(status='recognition_failed',basis='原声已取得，但语音转写未完成。',reason=type(exc).__name__)
    finally: service.store.db.close()
    if result['profile']:
        updated={p['sec_uid']:p for p in base.get('public_profiles',[]) if p.get('name_verified')}
        updated[result['profile']['sec_uid']]=result['profile']
        temp=aliases.with_name('.'+uuid4().hex+'.tmp')
        temp.write_text(json.dumps(list(updated.values())[-30:],ensure_ascii=False),encoding='utf8');temp.replace(aliases)
    items=result['works']; drafts=sum(bool(x.get('body')) for x in items)
    coverage=result['coverage'] or {}
    result.update(minimum_likes=minimum,completed_drafts=drafts,output=None,
                  all_matches_transcribed=bool(items and coverage.get('historical_complete') and not result['blocked']
                                              and not result['pending_likes'] and drafts==len(items)))
    result['matching_status']=(
        'partial' if items and not coverage.get('historical_complete') else
        'verified_matches' if items else
        'unverified' if (result['blocked'] or not coverage.get('historical_complete') or result['pending_likes']) else
        'verified_no_matches'
    )
    evidence=job/'result.json'
    try:
        if items:
            export_word(items,output);result['output']=str(output)
    finally:
        evidence.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8')
    return {**{k:v for k,v in result.items() if k!='works'},
            'works':[{k:w.get(k) for k in ('title','url','likes_display','status','reason','basis')} for w in items],
            'evidence':str(evidence),'human_reviewed':False}

def main(workspace,args):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--request');p.add_argument('--profile');p.add_argument('--creator',help='只有昵称时搜索抖音用户');p.add_argument('--browser',choices=['edge','chrome','chromium']);p.add_argument('--min-likes',type=int,dest='minimum')
    p.add_argument('--authorize-media',action='store_true',help='用户确认有权转录这批素材时才开启')
    p.add_argument('--official-cli',type=Path);p.add_argument('--own-profile',action='store_true')
    p.add_argument('--model',type=Path);p.add_argument('--output',type=Path,required=True)
    p.add_argument('--max-scrolls',type=int,default=12);p.add_argument('--max-works',type=int,default=20)
    options=vars(p.parse_args(args));options['output']=options['output'].expanduser().resolve()
    return execute(workspace,**options)
