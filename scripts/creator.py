"""Cross-platform evidence, monitoring, research and local media transcription."""
import argparse,json,os,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'src'))
from douyin_viral_collector import creator_intelligence as ci

def main(argv=None):
    p=argparse.ArgumentParser();p.add_argument('--workspace',type=Path,required=True);sub=p.add_subparsers(dest='command',required=True)
    a=sub.add_parser('ingest');a.add_argument('--input',type=Path,required=True)
    a=sub.add_parser('monitor');a.add_argument('--profile',required=True);a.add_argument('--min-likes',type=int,default=500);a.add_argument('--strict',action='store_true')
    a=sub.add_parser('analyze');a.add_argument('--profile',required=True)
    a=sub.add_parser('rank-peers');a.add_argument('--platform',required=True);a.add_argument('--input',type=Path,required=True)
    a=sub.add_parser('export-docx');a.add_argument('--profile',required=True);a.add_argument('--output',type=Path,required=True);a.add_argument('--min-likes',type=int,default=500);a.add_argument('--strict',action='store_true');a.add_argument('--format-json',type=Path)
    a=sub.add_parser('transcribe');a.add_argument('--media',type=Path,action='append',required=True);a.add_argument('--model',type=Path,required=True);a.add_argument('--kind',choices=['video','image'],default='video');a.add_argument('--vocabulary',action='append',default=[])
    args=p.parse_args(argv);workspace=args.workspace.expanduser().resolve();workspace.mkdir(parents=True,exist_ok=True)
    temp=workspace/'tmp';temp.mkdir(exist_ok=True);os.environ['TMP']=os.environ['TEMP']=str(temp)
    if args.command=='ingest':return ci.ingest(workspace,json.loads(args.input.read_text(encoding='utf-8-sig')))
    if args.command=='monitor':return ci.monitor(workspace,args.profile,args.min_likes,args.strict)
    if args.command=='analyze':return ci.analyze(workspace,args.profile)
    if args.command=='rank-peers':return ci.rank_peers(args.platform,json.loads(args.input.read_text(encoding='utf-8-sig')))
    if args.command=='export-docx':
        from docx import Document
        from docx.shared import Pt
        _,files=ci.snapshots(workspace,args.profile)
        if not files:raise ValueError('No observations for this profile')
        scan=json.loads(files[-1].read_text(encoding='utf8'));style=json.loads(args.format_json.read_text(encoding='utf-8-sig')) if args.format_json else {}
        font=str(style.get('font','宋体'));heading_size=float(style.get('heading_pt',14));body_size=float(style.get('body_pt',10.5));gap=float(style.get('article_gap_pt',10))
        if not 6<=body_size<=30 or not 8<=heading_size<=40 or not 0<=gap<=80:raise ValueError('Invalid document format')
        doc=Document();heading=doc.add_paragraph(scan['profile']['name']);heading.paragraph_format.page_break_before=bool(style.get('account_page_break',True))
        for run in heading.runs:run.font.name=font;run.font.size=Pt(heading_size)
        count=0;pending=[]
        for post in sorted(scan['posts'],key=lambda p:p.get('published_at','')):
            likes=post['likes'];qualified=likes is not None and (likes>args.min_likes if args.strict else likes>=args.min_likes)
            if not qualified:continue
            body=post.get('transcript') if post.get('transcript_reviewed') else None
            if not body and post.get('media_type') in ('image','text'):body=post.get('caption')
            if not body:pending.append(post['url']);continue
            lines=[f"{post.get('published_at','日期待核验')}，点赞{likes} 评论{post.get('comments','未显示')} 收藏{post.get('favorites','未显示')} 分享{post.get('shares','未显示')}",str(post.get('media_type','作品')),str(post.get('title','')).strip(),body.strip()]
            for line in lines:
                if not line:continue
                paragraph=doc.add_paragraph(line);paragraph.paragraph_format.space_after=Pt(gap if line==lines[-1] else 0)
                for run in paragraph.runs:run.font.name=font;run.font.size=Pt(body_size)
            count+=1
        output=args.output.expanduser().resolve();output.parent.mkdir(parents=True,exist_ok=True);doc.save(output)
        return {'path':str(output),'included':count,'pending_review':pending,'coverage':scan['coverage'],'complete':scan['coverage']=='complete' and not pending}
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
