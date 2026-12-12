import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from douyin_viral_collector.browser import validate_detail
from douyin_viral_collector.likes_display import shown_meets
from douyin_viral_collector.worklist import row_meets_threshold, row_item

PROFILE='https://www.douyin.com/user/test_creator'

class DisplayThreshold(unittest.TestCase):
    def test_display_value_is_inclusive_without_claiming_exact(self):
        for value in ('3万','3.0万','9.0万','30,000','30000+'):
            with self.subTest(value=value):
                self.assertIs(shown_meets(value,30000),True)
        for value in ('2.9万','29,999'):
            with self.subTest(value=value):
                self.assertIs(shown_meets(value,30000),False)
        for value in ('1000+',None,'未显示'):
            self.assertIsNone(shown_meets(value,30000))

    def test_browser_rows_keep_conservative_floor_and_show_display_basis(self):
        url='https://www.douyin.com/video/1'
        card={'account_id':'douyin-public:test_creator','url':url,'id':'1'}
        detail={'url':url,'author_urls':[PROFILE],'likes_display':'3.0万',
                'description':'测试作品','published_at':'2026-12-01'}
        with self.assertRaisesRegex(ValueError,'likes_require_review'):
            validate_detail(card,detail,threshold=29999)
        work=validate_detail(card,detail,threshold=29999,use_page_display=True)
        row={'id':'1','account_id':card['account_id'],'payload':json.dumps(work),
             'likes':work['likes'],'status':'discovered'}
        self.assertEqual(row['likes'],29500)
        self.assertTrue(row_meets_threshold(row,{'threshold':29999,'minimum_likes':30000}))
        self.assertFalse(row_meets_threshold(row,{'threshold':30000}))
        self.assertIsNone(row_item(row)['likes'])
        self.assertEqual(row_item(row)['likes_display'],'3.0万')

    def test_actual_ingest_and_work_list_command(self):
        with tempfile.TemporaryDirectory() as root:
            root=Path(root)
            posts=[{'url':f'https://www.douyin.com/video/{i+1}','likes':v,'title':str(v)}
                   for i,v in enumerate(['3.0万','9.0万',30000,29999,'2.9万',None])]
            obs=root/'sample.json'
            obs.write_text(json.dumps({'profile':{'url':PROFILE,'name':'测试账号'},
                   'observed_at':'2026-12-12T17:12:15+08:00','coverage':'partial','posts':posts}))
            base=[sys.executable,str(Path(__file__).resolve().parents[1]/'scripts/creator.py'),'--workspace',str(root)]
            def run(*args):
                return json.loads(subprocess.check_output(base+list(args),text=True))['result']
            run('ingest','--input',str(obs))
            result=run('work-list','--profile',PROFILE,'--min-likes','30000')
            self.assertEqual(result['eligible_count'],3)
            self.assertEqual([(p['likes'],p['likes_display'],p['threshold_basis']) for p in result['works']],
                             [(None,'3.0万','page_display'),(None,'9.0万','page_display'),(30000,'30000','exact')])
            self.assertEqual(result['unresolved_likes'],[posts[-1]['url']])
            self.assertEqual(result['coverage'],'partial')
            self.assertFalse(result['asr_started'])
            self.assertEqual(run('work-list','--profile',PROFILE,'--min-likes','30000','--strict')['eligible_count'],0)
