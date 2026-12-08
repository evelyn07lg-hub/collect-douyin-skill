import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from douyin_viral_collector.service import Service

ROOT = Path(__file__).resolve().parents[1]


def config(folder, **extra):
    data = {'mode':'mock', 'model':'models/demo', 'data_dir':'data',
            'accounts':[{'id':'a','name':'示例'}], 'threshold':9999}
    data.update(extra)
    target=Path(folder)/'config.json'
    target.write_text(json.dumps(data), encoding='utf8')
    return target


def post(work_id, published='2026-12-05', likes=12000, **extra):
    data = {'account_id':'a','id':work_id,'likes':likes,'published_at':published,
            'account_name':'示例', 'title':'标题 '+work_id, 'url':'https://www.douyin.com/video/'+work_id,
            'type':'video', 'detail_verified':True}
    data.update(extra)
    return data


class WorklistUX(unittest.TestCase):
    def test_discover_is_metadata_only_and_does_not_mutate_settings(self):
        with tempfile.TemporaryDirectory() as folder:
            s=Service(config(folder,mode='browser',media_sources={'authorized_player_download':True}))
            def scan(collector, **kwargs):
                self.assertFalse(collector.config['media_sources']['authorized_player_download'])
                self.assertEqual(kwargs['max_details'], 6)
                s.ingest([post('1'),post('2','2026-11-01'),post('3',None),post('4',likes=8000)],'browser')
                return {'monitor':'browser_partial','unverified_count':2,'details_verified':4,
                        'unverified_candidates':[{'id':'9'}, {'id':'10'}]}
            try:
                with patch('douyin_viral_collector.browser.BrowserCollector.run',scan), \
                     patch('douyin_viral_collector.service.extract',side_effect=AssertionError('ASR ran')):
                    r=s.run('discover',from_date='2026-12-01')
                self.assertFalse(r['asr_started'])
                self.assertEqual([w['id'] for w in r['works']], ['1'])
                self.assertEqual([w['id'] for w in r['date_pending']], ['3'])
                self.assertEqual(r['last_discovery']['unverified_count'],2)
                self.assertTrue(s.config['media_sources']['authorized_player_download'])
                with patch.object(s,'monitor',side_effect=AssertionError('rescanned')):
                    self.assertEqual(s.run('work-list')['eligible_count'],1)
            finally:
                s.store.db.close()

    def test_targeted_missing_media_resume_and_skip_other_works(self):
        with tempfile.TemporaryDirectory() as folder:
            s=Service(config(folder))
            s.ingest([post('1'),post('2')],'mock')
            try:
                with patch.object(s,'monitor',side_effect=AssertionError('rescanned')), \
                     patch('douyin_viral_collector.service.extract',side_effect=[
                         None,{'raw':'口播原文','body':'口播正文'}]) as extract:
                    s.run('select',work_ids=['1'])
                    first=s.run('process',selected=True)
                    self.assertFalse(first['rescanned'])
                    self.assertEqual(first['items'][0]['status'],'waiting_media')
                    second=s.run('process',work_ids=[first['items'][0]['work_ref']])
                    self.assertEqual(second['items'][0]['status'],'ready_to_archive')
                    again=s.run('process',selected=True)
                    self.assertEqual(again['attempted'],0)
                    self.assertEqual(extract.call_count,2)
                    untouched=s.store.rows("SELECT status, attempts FROM works WHERE id='2'")[0]
                    self.assertEqual(untouched, {'status':'discovered','attempts':0})
            finally:
                s.store.db.close()

    def test_cli_only_exports_selection_and_keeps_pending(self):
        with tempfile.TemporaryDirectory() as folder:
            s=Service(config(folder))
            s.ingest([post('1'), post('2'), post('3')],'mock')
            s.store.execute("UPDATE works SET status='ready_to_archive',body='不应导出' WHERE id='2'")
            s.store.execute("UPDATE works SET status='ready_to_archive',body='所选正文' WHERE id='1'")
            s.store.db.close()
            def cli(*args):
                result=subprocess.run([sys.executable,str(ROOT/'scripts/collect.py'),'--workspace',folder,*args],
                                     text=True,encoding='utf8',capture_output=True,env={**os.environ,'PYTHONIOENCODING':'utf8'})
                self.assertEqual(result.returncode,0,result.stdout+result.stderr)
                return json.loads(result.stdout)['result']
            r=cli('work-list')
            self.assertEqual(r['eligible_count'],3)
            cli('select','--work-id','1','--work-id','3')
            report=cli('export-word','--selected')
            self.assertEqual(report['pending_count'],1)
            self.assertEqual(report['pending'][0]['id'],'3')
            self.assertEqual([r['id'] for r in report['works']],['1'])
            with ZipFile(report['path']) as z:
                xml=z.read('word/document.xml').decode()
            self.assertIn('所选正文',xml)
            self.assertIn('https://www.douyin.com/video/1',xml)
            self.assertNotIn('不应导出',xml)
            self.assertEqual(cli('work-list')['last_confirmed_export']['path'],report['path'])

    def test_ambiguous_id_rejected_before_selection_changes(self):
        with tempfile.TemporaryDirectory() as folder:
            s=Service(config(folder))
            try:
                s.ingest([post('1'), post('1',account_id='b')],'mock')
                with self.assertRaisesRegex(ValueError,'work_ref'):s.run('select',work_ids=['1'])
                self.assertIsNone(s.store.get('worklist_selection'))
            finally:
                s.store.db.close()
