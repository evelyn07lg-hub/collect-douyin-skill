import json,os
from pathlib import Path
import subprocess,sys,tempfile,unittest
from unittest.mock import patch
from zipfile import ZipFile
from contextlib import redirect_stdout
import importlib.util
from io import StringIO
from douyin_viral_collector.service import Service
from test_worklist_ux import config, post

ROOT=Path(__file__).resolve().parents[1]


class Integration22(unittest.TestCase):
    def test_overview_reads_monitor_without_refresh_or_creating_project(self):
        with tempfile.TemporaryDirectory() as name:
            workspace=Path(name)/'work'
            cmd=[sys.executable,str(ROOT/'scripts/collect.py'),'--workspace',str(workspace),'overview']
            def run():
                output=subprocess.check_output(cmd,encoding='utf8',env={**os.environ,'PYTHONIOENCODING':'utf8'})
                return json.loads(output)['result']
            self.assertIsNone(run()['monitor_health'])
            self.assertFalse(workspace.exists())
            workspace.mkdir()
            config(workspace,schedule={'enabled':True,'task_name':'empty-test'})
            result=run()
            self.assertEqual(result['monitor_health']['mode'],'configured_unverified')
            self.assertIn('配置待核验',result['message'])
            self.assertIsNone(result['monitor_health']['next_run_at'])

    def test_monitor_only_does_not_process_or_export(self):
        spec=importlib.util.spec_from_file_location('scheduled22',ROOT/'scripts/scheduled-run.py')
        worker=importlib.util.module_from_spec(spec);spec.loader.exec_module(worker)
        with tempfile.TemporaryDirectory() as name:
            config(name)
            with patch.object(Service,'run', autospec=True,return_value={'monitor':'browser_verified'}) as run, redirect_stdout(StringIO()) as result:
                status=worker.main(name,monitor_only=True)
            self.assertEqual(status,0)
            self.assertEqual(run.call_args.args[1],'monitor-only')
            rec=json.loads(result.getvalue())
            self.assertFalse(rec['document_updated'])
            self.assertTrue(rec['monitor_only'])

    def test_imported_platform_preview_then_subset_word(self):
        with tempfile.TemporaryDirectory() as name:
            folder=Path(name)
            profile='https://www.xiaohongshu.com/user/profile/example'
            prefix='https://www.xiaohongshu.com/explore/'
            observation={'profile':{'name':'示例','url':profile},
                         'observed_at':'2026-12-06T12:00:00+08:00','coverage':'partial',
                         'posts':[{'url':prefix+'a','likes':11000,'caption':'所选一篇','media_type':'image',
                                   'published_at':'2026-12-05'},
                                  {'url':prefix+'b','likes':12000,'caption':'不应该进入','media_type':'text',
                                   'published_at':'2026-12-05'}]}
            obs=folder/'obs.json';obs.write_text(json.dumps(observation),encoding='utf8')
            def cli(*args):
                raw=subprocess.check_output([sys.executable,str(ROOT/'scripts/creator.py'),'--workspace',name,*args],encoding='utf8',
                                            env={**os.environ,'PYTHONIOENCODING':'utf8'})
                return json.loads(raw)['result']
            cli('ingest','--input',str(obs))
            listing=cli('work-list','--profile',profile,'--min-likes','10000')
            self.assertEqual(listing['eligible_count'],2)
            self.assertFalse(listing['asr_started'])
            output=folder/'one.docx'
            result=cli('export-docx','--profile',profile,'--min-likes','10000','--output',str(output),'--work-url',prefix+'a')
            self.assertEqual(result['included'],1)
            with ZipFile(output) as z:
                self.assertNotIn('不应该进入',z.read('word/document.xml').decode())

    def test_chinese_native_dates_match_the_scan_filter(self):
        with tempfile.TemporaryDirectory() as name:
            service=Service(config(name))
            try:
                service.ingest([post('9','2026年12月7日')],'mock')
                data=service.run('discover',from_date='2026-12-07',to_date='2026-12-07')
                self.assertEqual(data['eligible_count'],1)
            finally:
                service.store.db.close()
