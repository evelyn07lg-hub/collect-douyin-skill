"""Independent scheduled worker. Records real outcomes; never treats local files as WPS success."""
import argparse,json
from pathlib import Path
import os,sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
from douyin_viral_collector.service import Service,now
from douyin_viral_collector.monitor_status import classify_monitor,record_monitor


def _qualified(service):
    config = service.config
    if not isinstance(config, dict) or not isinstance(config.get('threshold'), int):
        return None
    return {(row['account_id'], row['id']) for row in service.store.rows(
        'SELECT account_id,id FROM works WHERE likes>?',
        (config['threshold'],))}


def main(workspace=None, monitor_only=False):
    root=Path(workspace or os.environ.get('COLLECT_WORKSPACE',str(Path.home()/'.collect-douyin'))).expanduser().resolve()
    record={'started_at':now(),'document_updated':False}
    try:
        service=Service(root/'config.json')
    except Exception as exc:
        record.update(ok=False,status='failed',error=type(exc).__name__,finished_at=now())
        record['monitor_health']=record_monitor(root/'data',{'status':'failed'},source='scheduled',
                                                finished_at=record['finished_at'],started_at=record['started_at'])
        print(json.dumps(record,ensure_ascii=False))
        return 2
    monitored={'status':'failed'}
    try:
        prior = _qualified(service)
        result=({'monitor':service.run('monitor-only')} if monitor_only else service.run('run'))
        record['result']=result
        record['monitor_only']=monitor_only
        monitored=dict(result.get('monitor',{}))
        latest = _qualified(service)
        if prior is not None and latest is not None and prior:
            monitored.setdefault('new_count',len(latest-prior))
        remote=result.get('archive',{}).get('remote')
        records=result.get('archive',{}).get('results',[])
        record['document_updated']=any(r.get('status')=='archived' for r in records)
        monitor_state=classify_monitor(monitored)
        blocked=monitor_state in ('login_expired','verification_required','action_required','rate_limited','partial')
        blocked=blocked or (bool(monitored.get('monitor') or monitored.get('accounts')) and monitor_state=='failed')
        failed=result.get('process',{}).get('failed',0)>0 or result.get('process',{}).get('waiting_subtitles',0)>0 or remote in ('needs_review','setup_required') or blocked
        record['ok']=not failed
        waiting=result.get('process',{}).get('waiting_media',0)
        record['waiting_media']=waiting
        record['waiting_subtitles']=result.get('process',{}).get('waiting_subtitles',0)
        record['status']='needs_attention' if failed else ('updated_with_waiting_media' if record['document_updated'] and waiting else 'updated' if record['document_updated'] else 'waiting_media' if waiting else 'no_new_ready_transcripts')
        if failed:service.store.event('scheduled_attention','Scheduled cycle needs review; see data/scheduler/last-run.json')
    except Exception as exc:
        record.update(ok=False,status='failed',error=type(exc).__name__)
        service.store.event('scheduled_failed',record['error'])
    finally:
        record['finished_at']=now()
        try:
            record['monitor_health']=record_monitor(service.root,monitored,source='scheduled',
                                                     finished_at=record['finished_at'],started_at=record['started_at'])
            destination=service.root/'scheduler';destination.mkdir(exist_ok=True)
            path=destination/'last-run.json';temp=path.with_suffix('.tmp')
            temp.write_text(json.dumps(record,ensure_ascii=False,indent=2),encoding='utf-8');temp.replace(path)
            service.store.set('last_scheduled_run',record)
        finally:
            service.store.db.close()
    print(json.dumps(record,ensure_ascii=False))
    return 0 if record.get('ok') else 2


def preflight(workspace=None):
    from douyin_viral_collector.wps_writer import WPSBrowserWriter
    from douyin_viral_collector.media import model_is_ready,ffmpeg_executable
    service=Service((Path(workspace).expanduser().resolve() if workspace else Path(__file__).resolve().parents[1])/'config.json')
    try:
        from douyin_viral_collector.wps_browser import configured_wps_target
        _, title = configured_wps_target(service.config)
        WPSBrowserWriter(service, target_title=title)
        model=model_is_ready(service.path.parent/service.config['model'])
        if not model:raise RuntimeError('local model incomplete')
        report={'ok':True,'mode':'preflight_only','document_modified':False,'writer_guard_passed':True,
            'model_ready':model,'ffmpeg_ready':bool(ffmpeg_executable()),'checked_at':now()}
        directory=service.root/'scheduler';directory.mkdir(exist_ok=True)
        (directory/'preflight.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
        print(json.dumps(report,ensure_ascii=False));return 0
    finally:service.store.db.close()


if __name__=='__main__':
    parser=argparse.ArgumentParser(description='Run one scheduled Collect cycle locally')
    parser.add_argument('--workspace',type=Path)
    mode=parser.add_mutually_exclusive_group()
    mode.add_argument('--preflight',action='store_true')
    mode.add_argument('--monitor-only',action='store_true',help='只复查元数据，不转录、导出或写共享文档')
    args=parser.parse_args()
    raise SystemExit(preflight(args.workspace) if args.preflight else main(args.workspace, monitor_only=args.monitor_only))
