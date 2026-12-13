"""Transcribe explicitly selected, locally authorized playback recordings."""
import argparse
from collections import Counter
import json
from pathlib import Path
import re
from urllib.parse import urlsplit
from uuid import uuid4

from .media import extract, model_is_ready
from .audio_quality import audio_quality

NAME=re.compile(r'collect-douyin-(\d{10,21})-(full|partial)(?: \(\d+\))?\.webm', re.I)
NUMBER=re.compile(r'\d[\d,.%％]*|[零一二三四五六七八九十百千万亿两]+(?=元|块|岁|年|天|个|次|成|倍|万|亿|%|％)')

def work_id(raw):
    try:
        u=urlsplit(str(raw))
        if u.scheme!='https' or u.netloc!='www.douyin.com':
            return None
        match=re.fullmatch(r'/video/(\d{10,21})/?',u.path)
        return match[1] if match else None
    except ValueError:
        return None

def prepare(selection):
    if selection.get('action')!='collect_selected_works' or not isinstance(selection.get('posts'),list):
        raise ValueError('请提供浮窗导出的「复制选中作品给 Collect」JSON。')
    reader=[]
    for post in selection['posts']:
        wid=work_id(post.get('url')) if isinstance(post,dict) else None
        if not wid:
            raise ValueError('清单包含非抖音视频链接；图文请分别处理。')
        if wid not in {x['id'] for x in reader}:
            reader.append({'id':wid,'title':str(post.get('title') or '未填写标题')[:150],
                           'url':f'https://www.douyin.com/video/{wid}','likes_display':post.get('likes')})
    if not 1<=len(reader)<=100:
        raise ValueError('每次请选择 1 到 100 条同批视频。')
    return reader

def match_files(folder):
    catalog={}
    for file in sorted(folder.iterdir()):
        m=NAME.fullmatch(file.name)
        if file.is_file() and not file.is_symlink() and file.stat().st_size>0 and m:
            catalog.setdefault(m[1],{}).setdefault(m[2].lower(),[]).append(file)
    return catalog

def stage(workspace, work, path, model, subtitle_dir, vocabulary, ocr_captions=False):
    recognized=extract({'type':'video','media':[str(path)],'asr_vocabulary':vocabulary},workspace,str(model))
    quality=audio_quality(recognized)
    segments=recognized.get('timing',{}).get('segments',[])
    flags=[]
    for seg in segments:
        text=seg.get('text','')
        low=any((w.get('probability') is not None and w['probability']<.4) for w in seg.get('words',[]))
        if low or NUMBER.search(text):
            flags.append({'seconds':seg.get('start',0),'text':text,'reason':'低置信度' if low else '数字或单位，建议对照原声'})
    if not quality['accepted']:
        flags.extend({'seconds':None,'reason':reason} for reason in quality['reasons'])
    draft=recognized
    label='原声转录，未逐句人工确认'
    sub=subtitle_dir/(work['id']+'.json') if subtitle_dir else None
    has_sub=bool(sub and sub.is_file() and not sub.is_symlink())
    if has_sub or ocr_captions:
        try:
            from .transcript_fusion import reconcile
            if has_sub:
                cues=json.loads(sub.read_text(encoding='utf-8-sig'))
            else:
                from .subtitles import extract_subtitles
                cues=extract_subtitles({'type':'video','media':[str(path)]},workspace,{'sample_fps':2})
            draft=reconcile(recognized,cues)
            label='原声与字幕已自动对照，未逐句人工确认'
            for decision in draft.get('subtitle_reconciliation',{}).get('decisions',[]):
                for change in decision.get('three_way_changes',[]):
                    flags.append({'seconds':decision['caption']['start'],'reason':'核对改动：'+change['before']+' → '+change['after']})
        except (ValueError, ModuleNotFoundError, KeyError, TypeError) as err:
            flags.append({'seconds':None,'reason':'字幕未能可靠对齐，保留原声音稿：'+str(err)})
    return dict(work,status='review_required' if flags else 'automatic_draft',basis=label,
        body=draft['body'],raw_asr=recognized['raw'],timing=recognized.get('timing',{}),
        subtitle_reconciliation=draft.get('subtitle_reconciliation'),review=flags)

def export_word(items, output):
    from docx import Document
    from docx.shared import Pt
    from docx.oxml.ns import qn
    doc=Document();style=doc.styles['Normal'];style.font.name='Times New Roman';style.font.size=Pt(12)
    style.element.get_or_add_rPr().rFonts.set(qn('w:eastAsia'),'宋体')
    count=sum(bool(x.get('body')) for x in items)
    doc.add_heading('抖音原声转录与校对稿' if count else '抖音作品处理清单（无逐字稿）',0)
    doc.add_paragraph(f'转录有正文 {count}/{len(items)} 条。自动稿未逐句由人核对；无音频或录音不完整的条目不补写。')
    for index,item in enumerate(items,1):
        doc.add_heading(f'{index}. {item["title"]}',1)
        doc.add_paragraph(item['url'])
        if item.get('likes_display') is not None:doc.add_paragraph(f'点赞（页面显示）：{item["likes_display"]}')
        doc.add_paragraph(item.get('basis') or item.get('status') or '本条处理状态未记录，请核对原声或正文。')
        for chunk in item.get('body','').splitlines():
            if chunk.strip():doc.add_paragraph(chunk.strip())
        if item.get('review'):
            doc.add_heading('复听提示',2)
            for flag in item['review']:
                sec=flag.get('seconds');label=f'{int(sec)//60:02d}:{int(sec)%60:02d} ' if isinstance(sec,(int,float)) else ''
                doc.add_paragraph(label+flag['reason']+('：'+flag['text'] if flag.get('text') else ''),style='List Bullet')
    output.parent.mkdir(parents=True,exist_ok=True)
    temp=output.with_name('.'+uuid4().hex+'.docx')
    try:
        doc.save(temp)
        # Do not overwrite an existing draft, including a concurrent export.
        with output.open('xb') as out:
            out.write(temp.read_bytes())
    finally:
        temp.unlink(missing_ok=True)

def run(selection, folder, model, workspace, output, subtitle_dir=None, vocabulary=(), official_cli=None,
        owned_ids=(), media_map=None, ocr_captions=False):
    if output.exists() or output.suffix.lower()!='.docx':
        raise ValueError('请选择一个尚不存在的 .docx 文件名。')
    works=prepare(selection)
    files=match_files(folder) if folder else {}
    media_map=media_map or {}
    if not isinstance(media_map,dict) or not set(media_map)<={p['id'] for p in works}:
        raise ValueError('原片映射只能包含本次勾选的作品 ID。')
    originals={}
    for wid,raw in media_map.items():
        f=Path(raw).expanduser()
        if (not f.is_absolute() or f.is_symlink() or not f.is_file() or not f.stat().st_size or
                f.suffix.lower() not in ('.mp4','.m4a','.mov','.wav','.mp3','.webm','.mkv','.flac','.aac','.opus')):
            raise ValueError('请为映射提供实际存在的本机音视频绝对路径：'+wid)
        originals[wid]=f
    if len(set(originals.values()))!=len(originals):
        raise ValueError('同一原声不能同时绑定到不同作品。')
    evidence_dir=workspace/('playback-'+uuid4().hex)
    evidence_dir.mkdir(parents=True,exist_ok=False)
    items=[]
    for work in works:
        official_error=None
        if official_cli and work['id'] in owned_ids:
            from .official_text import get
            text,official_error=get(official_cli,work['id'],owned_ids)
            if text:
                items.append(dict(work,status='official_text',basis='抖音官方返回的作品文本，未和原声逐句比对',
                                  body=text,source_field='high_quality_text'));continue
        group=files.get(work['id'],{})
        original=originals.get(work['id'])
        full=[original] if original else group.get('full',[])
        if len(full)!=1:
            state='duplicate_recordings' if len(full)>1 else 'incomplete_recording' if group else 'missing_audio'
            messages={'duplicate_recordings':'有多个完整录音，无法判断使用哪份；请只保留此次要转录的录音。',
                      'incomplete_recording':'只有不完整录音，请从开头播完一次。','missing_audio':'未找到本条对应的本机录音。'}
            items.append(dict(work,status=state,basis=messages[state],official_note=official_error));continue
        if not model_is_ready(model):
            items.append(dict(work,status='model_missing',basis='本机语音模型尚未准备好。'));continue
        try:
            items.append(stage(workspace,work,full[0],model,subtitle_dir,vocabulary,ocr_captions=bool(ocr_captions and original)))
        except Exception as err:
            items.append(dict(work,status='recognition_failed',basis='这条原声未能转录，需检查录音或模型。',
                              error=type(err).__name__+': '+str(err)[:300]))
    (evidence_dir/'evidence.json').write_text(json.dumps(items,ensure_ascii=False,indent=2),encoding='utf-8')
    export_word(items,output)
    return {'output':str(output),'evidence':str(evidence_dir/'evidence.json'),'counts':dict(Counter(x['status'] for x in items)),
            'completed_drafts':sum(bool(x.get('body')) for x in items),'selected':len(items),'human_reviewed':False}

def main(argv=None):
    p=argparse.ArgumentParser(description='从选中作品的本机录音输出逐字稿草稿与复听提示。')
    for arg in ('selection','model','workspace','output'):
        p.add_argument('--'+arg,type=Path,required=True)
    p.add_argument('--audio-dir',type=Path)
    p.add_argument('--media-map',type=Path,help='可选：作品 ID 到获授权本机音视频绝对路径的 JSON')
    p.add_argument('--ocr-captions',action='store_true',help='对获授权的本机完整视频尝试 OCR 画面作者字幕')
    p.add_argument('--subtitle-dir',type=Path)
    p.add_argument('--vocabulary',action='append',default=[])
    p.add_argument('--official-cli',type=Path,help='可选：已安装、已授权的官方 CLI 完整路径')
    p.add_argument('--owned-video-id',action='append',default=[],help='用户确认属于本人账号且授权读取的作品 ID，可重复')
    a=p.parse_args(argv)
    if bool(a.official_cli)!=bool(a.owned_video_id):
        p.error('使用官方 CLI 时必须显式指定本人作品 ID。')
    return run(json.loads(a.selection.read_text(encoding='utf-8-sig')),a.audio_dir.resolve() if a.audio_dir else None,a.model.resolve(),
               a.workspace.resolve(),a.output.resolve(),a.subtitle_dir,a.vocabulary,a.official_cli,set(a.owned_video_id),
               json.loads(a.media_map.read_text(encoding='utf-8-sig')) if a.media_map else None,a.ocr_captions)
