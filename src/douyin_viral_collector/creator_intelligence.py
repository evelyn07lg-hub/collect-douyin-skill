"""Evidence based monitoring and creator research across visible social platforms."""
import json,re,hashlib,statistics
from pathlib import Path
from datetime import datetime,timezone
from urllib.parse import urlparse

HOSTS={'douyin.com':'douyin','xiaohongshu.com':'xiaohongshu','xhslink.com':'xiaohongshu','kuaishou.com':'kuaishou','bilibili.com':'bilibili','weibo.com':'weibo','tiktok.com':'tiktok','youtube.com':'youtube','youtu.be':'youtube'}

def platform_of(url):
    parsed=urlparse(str(url))
    if parsed.scheme!='https' or not parsed.hostname:raise ValueError('Use a complete HTTPS profile or post URL')
    host=parsed.hostname.lower().removeprefix('www.').removeprefix('m.')
    return next((name for domain,name in HOSTS.items() if host==domain or host.endswith('.'+domain)),host)

def identity(url):
    parsed=urlparse(url)
    return platform_of(url)+':'+parsed.hostname.lower()+parsed.path.rstrip('/')

def exact_count(value):
    if isinstance(value,bool):return None
    if isinstance(value,int) and value>=0:return value
    if isinstance(value,str) and re.fullmatch(r'\d{1,12}',value.strip()):return int(value.strip())
    return None

def _time(value):
    try:return datetime.fromisoformat(str(value).replace('Z','+00:00')).astimezone(timezone.utc).isoformat()
    except (ValueError,TypeError):raise ValueError('observed_at must be an ISO timestamp with timezone') from None

def normalize(payload):
    if not isinstance(payload,dict) or not isinstance(payload.get('profile'),dict):raise ValueError('profile object required')
    profile=payload['profile'];url=profile.get('url');platform=platform_of(url)
    if profile.get('platform') and profile['platform']!=platform:raise ValueError('profile platform and URL disagree')
    if not profile.get('name','').strip():raise ValueError('visible profile name required')
    if not isinstance(payload.get('posts'),list):raise ValueError('posts list required')
    source=payload.get('source_url') or url
    if platform_of(source)!=platform:raise ValueError('source evidence must be on same platform')
    posts=[];seen=set()
    for raw in payload['posts']:
        if not isinstance(raw,dict):raise ValueError('post must be an object')
        post_url=raw.get('url');post_platform=platform_of(post_url)
        if post_platform!=platform:raise ValueError('post platform differs from target profile')
        key=identity(post_url)
        if key in seen:continue
        seen.add(key)
        likes=exact_count(raw.get('likes'))
        if likes is None and raw.get('likes') is not None and not isinstance(raw.get('likes'),str):raise ValueError('likes must be integer or displayed string')
        post={k:raw.get(k) for k in ('title','caption','transcript','published_at','media_type','comments','favorites','shares','media_file','evidence') if raw.get(k) is not None}
        post.update(url=post_url,identity=key,likes=likes,likes_display=str(raw.get('likes')) if raw.get('likes') is not None else None,transcript_reviewed=bool(raw.get('transcript_reviewed',False)))
        posts.append(post)
    return {'profile':{'url':url,'identity':identity(url),'platform':platform,'name':profile['name'].strip(),'followers':exact_count(profile.get('followers')),'followers_display':str(profile.get('followers')) if profile.get('followers') is not None else None,'bio':str(profile.get('bio',''))},'observed_at':_time(payload.get('observed_at')),'source_url':source,'coverage':payload.get('coverage','partial'),'posts':posts}

def snapshots(workspace,profile_url):
    folder=Path(workspace)/'creator-monitor'/hashlib.sha256(identity(profile_url).encode()).hexdigest()[:20]
    return folder,sorted(folder.glob('*.json')) if folder.is_dir() else []

def ingest(workspace,payload):
    doc=normalize(payload);folder,_=snapshots(workspace,doc['profile']['url']);folder.mkdir(parents=True,exist_ok=True)
    stamp=doc['observed_at'].replace(':','-').replace('+','_');path=folder/(stamp+'.json')
    if path.exists():raise ValueError('This observation already exists; use a new observed_at for a new scan')
    tmp=path.with_suffix('.tmp');tmp.write_text(json.dumps(doc,ensure_ascii=False,indent=2),encoding='utf8');tmp.replace(path)
    return {'saved':str(path),'platform':doc['profile']['platform'],'posts':len(doc['posts']),'exact_likes':sum(p['likes'] is not None for p in doc['posts']),'coverage':doc['coverage']}

def monitor(workspace,profile_url,minimum=500,strict=False):
    _,files=snapshots(workspace,profile_url)
    if not files:raise ValueError('No observations for this profile; ingest a visible scan first')
    current=json.loads(files[-1].read_text(encoding='utf8'));previous=json.loads(files[-2].read_text(encoding='utf8')) if len(files)>1 else None
    old={p['identity']:p for p in previous['posts']} if previous else {};qualified=[];unresolved=[]
    for post in current['posts']:
        likes=post['likes'];prior=old.get(post['identity']);passed=likes is not None and (likes>minimum if strict else likes>=minimum)
        old_passed=prior and prior['likes'] is not None and (prior['likes']>minimum if strict else prior['likes']>=minimum)
        if likes is None:unresolved.append({'url':post['url'],'display':post['likes_display']})
        elif passed and not old_passed:qualified.append({'url':post['url'],'likes':likes,'new_post':prior is None,'title':post.get('title'),'published_at':post.get('published_at')})
    return {'profile':current['profile'],'observed_at':current['observed_at'],'comparison':'>' if strict else '>=','minimum':minimum,'newly_qualified':qualified,'unresolved_likes':unresolved,'current_posts':len(current['posts']),'previous_snapshot':previous['observed_at'] if previous else None,'coverage':current['coverage'],'complete':current['coverage']=='complete' and not unresolved}

def analyze(workspace,profile_url):
    _,files=snapshots(workspace,profile_url)
    if not files:raise ValueError('No observations for this profile')
    doc=json.loads(files[-1].read_text(encoding='utf8'));posts=doc['posts'];counts=[p['likes'] for p in posts if p['likes'] is not None]
    media={kind:sum(p.get('media_type')==kind for p in posts) for kind in ('video','image','text')}
    examples=sorted(posts,key=lambda p:p['likes'] if p['likes'] is not None else -1,reverse=True)[:12]
    return {'profile':doc['profile'],'observed_at':doc['observed_at'],'posts_observed':len(posts),'likes_exact_count':len(counts),'median_likes':statistics.median(counts) if counts else None,'media_mix':media,'evidence':[{'url':p['url'],'title':p.get('title'),'caption':p.get('caption','')[:500],'transcript':p.get('transcript','')[:700],'likes':p['likes']} for p in examples],'coverage':doc['coverage'],'classification':'assistant_review_required'}

def rank_peers(target_platform,candidates):
    if not isinstance(candidates,list):raise ValueError('candidate list required')
    ranked=[]
    for item in candidates:
        doc=normalize(item);profile=doc['profile']
        if profile['platform']!=target_platform:raise ValueError('Candidates must be on target platform')
        likes=[p['likes'] for p in doc['posts'] if p['likes'] is not None]
        ranked.append({'profile':profile,'sample_size':len(likes),'median_likes':statistics.median(likes) if likes else None,'source_url':doc['source_url'],'coverage':doc['coverage'],'head_verified':False})
    ranked.sort(key=lambda x:(x['profile']['followers'] or -1,x['median_likes'] or -1),reverse=True)
    comparable=[x for x in ranked if x['profile']['followers'] is not None and x['sample_size']>=3]
    if len(comparable)>=5:
        fan_threshold=sorted(x['profile']['followers'] for x in comparable)[int(len(comparable)*.75)]
        like_threshold=sorted(x['median_likes'] for x in comparable)[int(len(comparable)*.75)]
        for x in comparable:x['head_verified']=x['profile']['followers']>=fan_threshold and x['median_likes']>=like_threshold
    return {'platform':target_platform,'candidates':ranked,'comparison_pool':len(comparable),'ranking_scope':'observed_candidates_only','head_label_available':len(comparable)>=5}
