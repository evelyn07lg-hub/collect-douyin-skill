"""Cross-platform evidence, monitoring, research and local media transcription."""
import argparse,json,os,sys
from datetime import date
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'src'))
from douyin_viral_collector import creator_intelligence as ci

def review_body(post):
    body=post.get('transcript') if post.get('transcript_reviewed') else None
    if not body and post.get('media_type') in ('image','text'):body=post.get('caption')
    return body if isinstance(body,str) and body.strip() else None


def qualified_posts(posts, minimum, strict, start=None, end=None):
    if minimum < 0:raise ValueError('min-likes must be >= 0')
    if start and end and start > end:raise ValueError('Invalid publication date range')
    included, unresolved, unknown_dates=[],[],[]
    for post in sorted(posts,key=lambda p:str(p.get('published_at') or '')):
        if start or end:
            try:published=date.fromisoformat(str(post.get('published_at'))[:10])
            except ValueError:unknown_dates.append(post['url']);continue
            if (start and published < start) or (end and published > end):continue
        likes=post['likes']
        if likes is None:
            from douyin_viral_collector.likes_display import shown_meets
            meets = shown_meets(post.get('likes_display'), minimum) if not strict and post.get('identity','').startswith('douyin:') else None
            if meets is None:unresolved.append(post['url'])
            elif meets:included.append(post)
            continue
        if (likes > minimum if strict else likes >= minimum):included.append(post)
    return included,unresolved,unknown_dates


def main(argv=None):
    p=argparse.ArgumentParser();p.add_argument('--workspace',type=Path,required=True);sub=p.add_subparsers(dest='command',required=True)
    a=sub.add_parser('ingest');a.add_argument('--input',type=Path,required=True)
    a=sub.add_parser('monitor');a.add_argument('--profile',required=True);a.add_argument('--min-likes',type=int,default=500);a.add_argument('--strict',action='store_true')
    a=sub.add_parser('brief', help='编制基于最新快照的编辑选题证据包');a.add_argument('--profile',required=True);a.add_argument('--min-likes',type=int,default=500);a.add_argument('--strict',action='store_true')
    a=sub.add_parser('topic-map',help='在同平台样本中查找选题空位');a.add_argument('--input',type=Path,required=True);a.add_argument('--output',type=Path)
    a=sub.add_parser('analyze');a.add_argument('--profile',required=True)
    a=sub.add_parser('rank-peers');a.add_argument('--platform',required=True);a.add_argument('--input',type=Path,required=True);a.add_argument('--recent-days',type=int)
    for command in ('work-list','export-docx'):
        a=sub.add_parser(command, help='只读已导入作品' if command=='work-list' else '导出已核对正文')
        a.add_argument('--profile',required=True);a.add_argument('--min-likes',type=int,default=500)
        a.add_argument('--strict',action='store_true')
        a.add_argument('--from-date',type=date.fromisoformat);a.add_argument('--to-date',type=date.fromisoformat)
        if command=='export-docx':
            a.add_argument('--output',type=Path,required=True);a.add_argument('--format-json',type=Path)
            a.add_argument('--work-url',action='append',help='只导出指定作品；可重复')
    a=sub.add_parser('transcribe');a.add_argument('--media',type=Path,action='append',required=True);a.add_argument('--model',type=Path,required=True);a.add_argument('--kind',choices=['video','image'],default='video');a.add_argument('--vocabulary',action='append',default=[])
    args=p.parse_args(argv);workspace=args.workspace.expanduser().resolve();workspace.mkdir(parents=True,exist_ok=True)
    temp=workspace/'tmp';temp.mkdir(exist_ok=True);os.environ['TMP']=os.environ['TEMP']=str(temp)
    if args.command=='ingest':return ci.ingest(workspace,json.loads(args.input.read_text(encoding='utf-8-sig')))
    if args.command=='monitor':return ci.monitor(workspace,args.profile,args.min_likes,args.strict)
    if args.command=='brief':return ci.editorial_brief(workspace,args.profile,args.min_likes,args.strict)
    if args.command=='topic-map':
        from douyin_viral_collector.topic_map import build_topic_map,to_markdown
        payload=json.loads(args.input.read_text(encoding='utf-8-sig'))
        if not isinstance(payload,dict):raise ValueError('Expected a topic map object')
        if payload.get('profiles'):
            if not isinstance(payload['profiles'],list) or len(payload['profiles'])>20:
                raise ValueError('profiles must be a list of up to 20 account URLs')
            as_of=date.fromisoformat(str(payload.get('as_of')))
            rows=list(payload.get('observations',[]))
            for profile in payload['profiles']:
                _,files=ci.snapshots(workspace,profile)
                if not files:raise ValueError(f'No snapshots for {profile}; ingest a visible scan first')
                # Files are sorted chronologically. Keep the latest before as_of.
                for file in reversed(files):
                    record=json.loads(file.read_text(encoding='utf8'))
                    if date.fromisoformat(record['observed_at'][:10]) <= as_of:
                        rows.append(record)
                        break
            payload=dict(payload,observations=rows)
        result=build_topic_map(payload)
        if args.output:
            output=args.output.expanduser().resolve(); output.parent.mkdir(parents=True,exist_ok=True)
            with output.open('x',encoding='utf8') as target:target.write(to_markdown(result))
            result['path']=str(output)
        return result
    if args.command=='analyze':return ci.analyze(workspace,args.profile)
    if args.command=='rank-peers':return ci.rank_peers(args.platform,json.loads(args.input.read_text(encoding='utf-8-sig')),args.recent_days)
    if args.command in ('work-list','export-docx'):
        _,files=ci.snapshots(workspace,args.profile)
        if not files:raise ValueError('No observations for this profile')
        scan=json.loads(files[-1].read_text(encoding='utf8'))
        posts, unresolved_likes, unknown_dates = qualified_posts(
            scan['posts'], args.min_likes, args.strict, args.from_date, args.to_date)
        if args.command=='work-list':
            return {'profile':scan['profile'],'observed_at':scan['observed_at'],'coverage':scan['coverage'],
                    'eligible_count':len(posts),'unresolved_likes':unresolved_likes,
                    'unknown_dates':unknown_dates,'asr_started':False,
                    'works':[{'url':p['url'],'title':p.get('title'),'likes':p['likes'], 'likes_display':p.get('likes_display'),
                              'threshold_basis':'exact' if p['likes'] is not None else 'page_display',
                              'published_at':p.get('published_at'), 'status':'ready' if review_body(p) else 'pending_body',
                              'next_step':'可按作品链接选择导出。' if review_body(p) else '补这条的原片或核对正文，再重新导入记录。'}
                              for p in posts]}
        supplied = {ci.post_identity(url) for url in (args.work_url or [])}
        if supplied and not supplied <= {ci.post_identity(p['url']) for p in posts}:
            raise ValueError('Some selected URLs are not in the latest qualified list')
        if supplied:
            posts=[p for p in posts if ci.post_identity(p['url']) in supplied]
        from docx import Document
        from docx.shared import Pt
        style=json.loads(args.format_json.read_text(encoding='utf-8-sig')) if args.format_json else {}
        font=str(style.get('font','宋体'));heading_size=float(style.get('heading_pt',14));body_size=float(style.get('body_pt',10.5));gap=float(style.get('article_gap_pt',10))
        if not 6<=body_size<=30 or not 8<=heading_size<=40 or not 0<=gap<=80:raise ValueError('Invalid document format')
        doc=Document();heading=doc.add_paragraph(scan['profile']['name']);heading.paragraph_format.page_break_before=bool(style.get('account_page_break',True))
        for run in heading.runs:run.font.name=font;run.font.size=Pt(heading_size)
        count=0;pending=[]
        for post in posts:
            likes=post['likes'] if post['likes'] is not None else (post.get('likes_display') or '未显示') + '（页面显示）'
            body=review_body(post)
            if not body:pending.append(post['url']);continue
            lines=[f"{post.get('published_at','日期待核验')}，点赞{likes} 评论{post.get('comments','未显示')} 收藏{post.get('favorites','未显示')} 分享{post.get('shares','未显示')}",str(post.get('media_type','作品')),str(post.get('title','')).strip(),f"来源：{post['url']}",body.strip()]
            for line in lines:
                if not line:continue
                paragraph=doc.add_paragraph(line);paragraph.paragraph_format.space_after=Pt(gap if line==lines[-1] else 0)
                for run in paragraph.runs:run.font.name=font;run.font.size=Pt(body_size)
            count+=1
        output=args.output.expanduser().resolve();output.parent.mkdir(parents=True,exist_ok=True)
        with output.open('xb') as target:doc.save(target)
        return {'path':str(output),'included':count,'pending_review':pending,'unresolved_likes':unresolved_likes,'unknown_dates':unknown_dates,'coverage':scan['coverage'],'complete':scan['coverage']=='complete' and not (pending or unresolved_likes or unknown_dates)}
    if args.command=='transcribe':
        media=[p.expanduser().resolve() for p in args.media]
        if not all(p.is_file() for p in media):raise ValueError('Media file missing')
        from douyin_viral_collector.media import extract
        work={'type':args.kind,'media':[str(p) for p in media],'asr_vocabulary':args.vocabulary}
        result=extract(work,workspace/'creator-monitor',str(args.model.expanduser().resolve()))
        if result is None:raise ValueError('No media found')
        return {'status':'draft_requires_caption_and_human_review','result':result}

if __name__=='__main__':
    try:print(json.dumps({'ok':True,'result':main()},ensure_ascii=False))
    except (ValueError,OSError,RuntimeError) as exc:
        print(json.dumps({'ok':False,'error':str(exc)},ensure_ascii=False));raise SystemExit(2)
