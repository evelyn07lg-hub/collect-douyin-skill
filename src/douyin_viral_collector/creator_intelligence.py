"""Evidence based monitoring and creator research across visible social platforms."""
import json,re,hashlib,statistics
from pathlib import Path
from datetime import date, datetime, time, timedelta, timezone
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

def post_identity(url):
    """Canonicalize only known direct post routes, never infer opaque share IDs."""
    platform = platform_of(url)
    path = urlparse(url).path.rstrip('/')
    if platform == 'douyin':
        match = re.fullmatch(r'/((?:video|note))/(\d+)', path)
        if match:
            return f'douyin:{match[1]}:{match[2]}'
    if platform == 'xiaohongshu':
        match = re.fullmatch(r'/(?:explore|discovery/item)/([a-fA-F0-9]{24})', path)
        if match:
            return f'xiaohongshu:post:{match[1].lower()}'
    return identity(url)

def exact_count(value):
    if isinstance(value,bool):return None
    if isinstance(value,int) and value>=0:return value
    if isinstance(value,str) and re.fullmatch(r'\d{1,12}',value.strip()):return int(value.strip())
    return None

def _time(value):
    try:
        parsed = datetime.fromisoformat(str(value).replace('Z', '+00:00'))
        if parsed.utcoffset() is not None:
            return parsed.astimezone(timezone.utc).isoformat()
    except (ValueError, TypeError):
        pass
    raise ValueError('observed_at must be an ISO timestamp with timezone')

def _published(value):
    """Return the earliest possible publication time, or None for unknown time."""
    try:
        string = str(value)
        if re.fullmatch(r'\d{4}-\d{2}-\d{2}', string):
            return datetime.combine(date.fromisoformat(string), time.min,
                                    timezone(timedelta(hours=14)))
        return datetime.fromisoformat(_time(value))
    except ValueError:
        return None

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
        key=post_identity(post_url)
        if key in seen:continue
        seen.add(key)
        likes=exact_count(raw.get('likes'))
        if likes is None and raw.get('likes') is not None and not isinstance(raw.get('likes'),str):raise ValueError('likes must be integer or displayed string')
        post={k:raw.get(k) for k in ('title','caption','transcript','published_at','media_type','comments','favorites','shares','media_file','evidence') if raw.get(k) is not None}
        post.update(url=post_url,identity=key,likes=likes,likes_display=str(raw.get('likes')) if raw.get('likes') is not None else None,transcript_reviewed=raw.get('transcript_reviewed') is True)
        posts.append(post)
    return {'profile':{'url':url,'identity':identity(url),'platform':platform,'name':profile['name'].strip(),'followers':exact_count(profile.get('followers')),'followers_display':str(profile.get('followers')) if profile.get('followers') is not None else None,'bio':str(profile.get('bio',''))},'observed_at':_time(payload.get('observed_at')),'source_url':source,'coverage':payload.get('coverage','partial'),'posts':posts}

def snapshots(workspace,profile_url):
    folder=Path(workspace)/'creator-monitor'/hashlib.sha256(identity(profile_url).encode()).hexdigest()[:20]
    def ordering(file):
        seconds, _, fraction = file.stem.split('_', 1)[0].partition('.')
        return seconds, fraction.ljust(6, '0')
    return folder, sorted(folder.glob('*.json'), key=ordering) if folder.is_dir() else []

def ingest(workspace,payload):
    doc=normalize(payload);folder,_=snapshots(workspace,doc['profile']['url']);folder.mkdir(parents=True,exist_ok=True)
    stamp=doc['observed_at'].replace(':','-').replace('+','_');path=folder/(stamp+'.json')
    if path.exists():raise ValueError('This observation already exists; use a new observed_at for a new scan')
    tmp=path.with_suffix('.tmp');tmp.write_text(json.dumps(doc,ensure_ascii=False,indent=2),encoding='utf8');tmp.replace(path)
    return {'saved':str(path),'platform':doc['profile']['platform'],'posts':len(doc['posts']),'exact_likes':sum(p['likes'] is not None for p in doc['posts']),'coverage':doc['coverage']}

def monitor(workspace, profile_url, minimum=500, strict=False):
    if minimum < 0:
        raise ValueError('min-likes must be >= 0')
    _, files = snapshots(workspace, profile_url)
    if not files:
        raise ValueError('No observations for this profile; ingest a visible scan first')
    current = json.loads(files[-1].read_text(encoding='utf8'))
    previous_at = None
    seen = set()
    prior_exact = {}
    ever_qualified = set()

    def qualifies(count):
        return count is not None and (count > minimum if strict else count >= minimum)

    # A partial scan or an abbreviated count never erases earlier verified history.
    for file in files[:-1]:
        prior = json.loads(file.read_text(encoding='utf8'))
        previous_at = prior['observed_at']
        for post in prior['posts']:
            key = post_identity(post['url'])
            seen.add(key)
            if post['likes'] is not None:
                prior_exact[key] = post['likes']
                if qualifies(post['likes']):
                    ever_qualified.add(key)

    events, unresolved, baseline = [], [], 0
    emitted = set()
    for post in current['posts']:
        key = post_identity(post['url'])
        if key in emitted:
            continue
        emitted.add(key)
        likes = post['likes']
        if likes is None:
            unresolved.append({'url': post['url'], 'display': post['likes_display']})
            continue
        if not qualifies(likes):
            continue
        if previous_at is None:
            baseline += 1
            continue
        if key in ever_qualified:
            continue
        published = _published(post.get('published_at'))
        prev_time = datetime.fromisoformat(previous_at)
        now = datetime.fromisoformat(current['observed_at'])
        if key in prior_exact:
            kind = 'crossed_threshold'
        elif key in seen:
            kind = 'newly_verified'
        elif published is not None and prev_time < published <= now:
            kind = 'new_post'
        else:
            kind = 'backfill_or_unknown_date'
        event_key = [identity(profile_url), key, minimum, strict, current['observed_at']]
        event_id = hashlib.sha256(json.dumps(event_key).encode()).hexdigest()[:24]
        events.append({'url': post['url'], 'likes': likes, 'event': kind,
                       'event_id': event_id, 'new_post': kind == 'new_post',
                       'previous_exact_likes': prior_exact.get(key),
                       'title': post.get('title'), 'published_at': post.get('published_at')})
    return {'profile': current['profile'], 'observed_at': current['observed_at'],
            'comparison': '>' if strict else '>=', 'minimum': minimum,
            'baseline': previous_at is None, 'baseline_qualified': baseline,
            'newly_qualified': events, 'unresolved_likes': unresolved,
            'current_posts': len(emitted), 'previous_snapshot': previous_at,
            'coverage': current['coverage'],
            'complete': current['coverage'] == 'complete' and not unresolved}

def analyze(workspace,profile_url):
    _,files=snapshots(workspace,profile_url)
    if not files:raise ValueError('No observations for this profile')
    doc=json.loads(files[-1].read_text(encoding='utf8'));posts=doc['posts'];counts=[p['likes'] for p in posts if p['likes'] is not None]
    media={kind:sum(p.get('media_type')==kind for p in posts) for kind in ('video','image','text')}
    examples=sorted(posts,key=lambda p:p['likes'] if p['likes'] is not None else -1,reverse=True)[:12]
    return {'profile':doc['profile'],'observed_at':doc['observed_at'],'posts_observed':len(posts),'likes_exact_count':len(counts),'median_likes':statistics.median(counts) if counts else None,'media_mix':media,'evidence':[{'url':p['url'],'title':p.get('title'),'caption':p.get('caption','')[:500],'transcript':p.get('transcript','')[:700],'likes':p['likes']} for p in examples],'coverage':doc['coverage'],'classification':'assistant_review_required'}

def rank_peers(target_platform,candidates,recent_days=None):
    if not isinstance(candidates,list):raise ValueError('candidate list required')
    if recent_days is not None and recent_days < 1:
        raise ValueError('recent-days must be >= 1')
    ranked=[]
    candidate_keys=set()
    for item in candidates:
        doc=normalize(item);profile=doc['profile']
        if profile['platform']!=target_platform:raise ValueError('Candidates must be on target platform')
        # Never let duplicate candidate profiles inflate the comparable pool.
        parsed = urlparse(profile['url'])
        key = (target_platform, parsed.hostname.lower().removeprefix('www.').removeprefix('m.'),
               parsed.path.rstrip('/'))
        if key in candidate_keys:
            raise ValueError('Duplicate candidate profile; keep one observation per account')
        candidate_keys.add(key)
        likes=[]
        observed=datetime.fromisoformat(doc['observed_at'])
        for post in doc['posts']:
            if post['likes'] is None:
                continue
            if recent_days is not None:
                # Date-only inputs have unknown local time; exclude uncertain boundaries.
                published = _published(post.get('published_at'))
                if published is None or not observed - timedelta(days=recent_days) <= published <= observed:
                    continue
            likes.append(post['likes'])
        ranked.append({'profile':profile,'sample_size':len(likes),'median_likes':statistics.median(likes) if likes else None,'source_url':doc['source_url'],'coverage':doc['coverage'],'head_verified':False})
    ranked.sort(key=lambda x:(x['profile']['followers'] or -1,x['median_likes'] or -1),reverse=True)
    comparable=[x for x in ranked if x['profile']['followers'] is not None and x['sample_size']>=3]
    if len(comparable)>=5:
        fan_threshold=sorted(x['profile']['followers'] for x in comparable)[int(len(comparable)*.75)]
        like_threshold=sorted(x['median_likes'] for x in comparable)[int(len(comparable)*.75)]
        for x in comparable:x['head_verified']=x['profile']['followers']>=fan_threshold and x['median_likes']>=like_threshold
    return {'platform':target_platform,'candidates':ranked,'comparison_pool':len(comparable),'ranking_scope':'observed_candidates_only','head_label_available':len(comparable)>=5,'recent_days':recent_days}


def editorial_brief(workspace, profile_url, minimum=500, strict=False):
    """Produce a compact evidence pack, not a claim about what caused engagement."""
    result = monitor(workspace, profile_url, minimum, strict)
    _, files = snapshots(workspace, profile_url)
    current = json.loads(files[-1].read_text(encoding='utf8'))
    posts = {}
    for post in current['posts']:
        posts.setdefault(post_identity(post['url']), post)
    picks = sorted(result['newly_qualified'], key=lambda p: p['likes'], reverse=True)[:3]
    if result['baseline']:
        eligible = (p for p in posts.values() if p['likes'] is not None and
                    (p['likes'] > minimum if strict else p['likes'] >= minimum))
        picks = [dict(p, event='baseline_sample') for p in
                 sorted(eligible, key=lambda p: p['likes'], reverse=True)[:3]]
    for pick in picks:
        post = posts[post_identity(pick['url'])]
        body = (post.get('transcript') if post['transcript_reviewed'] else
                post.get('caption') if post.get('media_type') in ('image', 'text') else None)
        pick['body_excerpt'] = (body or '')[:320]
        pick['media_type'] = post.get('media_type')
        pick['editorial_evidence'] = 'body_available' if body else 'metadata_only'
        if 'transcript' in pick:
            del pick['transcript']
        for field in ('caption', 'media_file', 'evidence', 'transcript_reviewed'):
            pick.pop(field, None)
    return {'profile': result['profile'], 'observed_at': result['observed_at'],
            'coverage': result['coverage'], 'baseline': result['baseline'],
            'comparison': result['comparison'], 'minimum': minimum,
            'pending_likes': len(result['unresolved_likes']),
            'review_count': len(picks), 'review_picks': picks,
            'editorial_task': '从有内容证据的样本提炼 0–2 个下周可验证的选题。每个附原作品链接、自己的素材、开头和验证指标。证据不足就少给或不给，不推断涨赞原因。'}
