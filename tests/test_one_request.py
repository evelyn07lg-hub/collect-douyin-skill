import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
from docx import Document

from douyin_viral_collector import one_request as One

ID='creatorX'
PROFILE='https://www.douyin.com/user/'+ID
V1='7710971806751952163';V2='7619945412647980323'

class OneRequestTests(TestCase):
    def test_resolve_name_and_inclusive_threshold(self):
        base={'public_profiles':[{'name':'蜗牛学长','sec_uid':ID,'name_verified':True}]}
        self.assertEqual(One.request_target('蜗牛学长3.0万赞以上 直接出逐字稿',None,None,base),(ID,30000,'蜗牛学长'))
        self.assertEqual(One.request_target('作品逐字稿',PROFILE,30000,{}),(ID,30000,None))
        with self.assertRaisesRegex(ValueError,'未唯一确认'):
            One.request_target('蜗牛学长3万赞以上',None,None,{})
        with self.assertRaises(ValueError):
            One.request_target('蜗牛学长3万赞以上','https://fake.invalid/user/'+ID,None,base)
        self.assertEqual(One.picked([{'likes_display':v} for v in ['2.9万','3.0万','9.0万','29,999','?']],30000),
                         ([{'likes_display':'9.0万'},{'likes_display':'3.0万'}],1))

    def test_remembers_verified_profile_delivers_partial_and_saves_no_dummy_word_for_blocked_listing(self):
        with TemporaryDirectory() as folder:
            p=Path(folder); source=p/'good.webm';source.write_bytes(b'dummy fixture')
            rows=[{'id':V1,'url':'https://www.douyin.com/video/'+V1,'title':'第一条','likes_display':'3.1万',
                   '_path':source,'_actual':{'type':'video'},'status':'source_ready'},
                  {'id':V2,'url':'https://www.douyin.com/video/'+V2,'title':'第二条','likes_display':'3.0万',
                   'status':'source_unavailable','basis':'没有完整原声。'}]
            scanned={'works':rows,'coverage':{'historical_complete':True},'pending_likes':0,
                     'blocked':None,'profile':{'url':PROFILE,'name':'蜗牛学长','sec_uid':ID,'name_verified':True}}
            with patch.object(One,'read_sources',return_value=scanned) as browse,patch.object(One,'stage',return_value={
                    'status':'automatic_draft','body':'测试样例：第一条有正文。','basis':'原声转录，待复听。'}):
                result=One.execute(p,p/'test.docx',profile=PROFILE,minimum=30000,authorize_media=True)
            self.assertEqual(browse.call_args.args[2:6],(ID,30000,None,True))
            self.assertEqual(result['completed_drafts'],1)
            self.assertFalse(result['all_matches_transcribed'])
            self.assertNotIn('body',result['works'][0])
            text=' '.join(n.text for n in Document(result['output']).paragraphs)
            self.assertIn('第一条有正文',text);self.assertIn('没有完整原声',text);self.assertIn('3.0万',text)
            self.assertFalse((p/'config.json').exists())
            err={'works':[],'coverage':None,'pending_likes':0,'blocked':'site_unavailable','profile':None}
            with patch.object(One,'read_sources',return_value=err) as browse:
                again=One.execute(p,p/'empty.docx',request='蜗牛学长3万赞以上')
            self.assertEqual(browse.call_args.args[2:6],(ID,30000,'蜗牛学长',False))
            self.assertIsNone(again['output'])
            self.assertFalse((p/'empty.docx').exists())

    def test_one_session_stops_at_platform_block_and_does_not_open_other_captures(self):
        from contextlib import nullcontext
        from types import SimpleNamespace
        with TemporaryDirectory() as folder:
            p=Path(folder)
            cfg=p/'config.json'; cfg.write_text(json.dumps({'data_dir':'data','accounts':[],
                        'public_profiles':[],'mode':'browser','minimum_likes':30000}))
            svc=One.Service(cfg)
            One.BrowserCollector(svc)
            exposed=[]
            class Page:
                def close(self):pass
            def detail(page,card):
                exposed.append(card['id'])
                raise One.BrowserBlocked('browser_action_required: verification_required')
            def scan(*args,**kwargs):
                for wid,likes in [(V1,'3.0万'),(V2,'3.1万'),('7619945412647980324','2.9万')]:
                    payload=json.dumps({'id':wid,'url':'https://www.douyin.com/video/'+wid,'likes_display':likes})
                    svc.store.execute("INSERT INTO browser_candidates(account_id,id,payload,observed_at) VALUES(?,?,?,?)",
                                      ('douyin-public:'+ID,wid,payload,'test'))
                return {'historical_complete':True}
            try:
                with patch.object(One,'BrowserCollector',return_value=SimpleNamespace(scan_profile=scan,detail=detail)), \
                     patch.object(One,'open_local_browser',return_value=nullcontext(SimpleNamespace(new_page=Page))), \
                     patch.object(One,'verify_home',return_value={'name':'蜗牛学长'}):
                    result=One.read_sources(svc,svc.root,ID,30000,'蜗牛学长',True,True,3,5)
                self.assertEqual(exposed,[V2])
                self.assertEqual(result['matched'],2)
                self.assertEqual([w['status'] for w in result['works']],['access_blocked','access_blocked'])
            finally:
                svc.store.db.close()

    def test_direct_link_wins_over_name_and_search_url_is_rejected(self):
        base={'public_profiles':[{'name':'蜗牛学长','sec_uid':'anotherID','name_verified':True}]}
        text='蜗牛学长3万赞以上 https://douyin.com/user/'+ID+'?from=share'
        self.assertEqual(One.request_target(text,None,None,base),(ID,30000,None))
        with self.assertRaisesRegex(ValueError,'主页链接'):
            One.request_target(text,'https://www.douyin.com/search/703620023?type=user',None,base)

    def test_loading_timeout_keeps_login_diagnosis(self):
        from playwright.sync_api import TimeoutError
        from unittest.mock import Mock
        page=Mock()
        page.locator.return_value.first.wait_for.side_effect=TimeoutError('slow')
        collector=Mock()
        with self.assertRaisesRegex(One.BrowserBlocked,'profile_not_loaded'):
            One.verify_home(collector,page,ID,None)
        collector.open.assert_called_once_with(page,PROFILE)
        collector.guard.side_effect=One.BrowserBlocked('browser_action_required: login_required')
        with self.assertRaisesRegex(One.BrowserBlocked,'login_required'):
            One.verify_home(collector,page,ID,None)

    def test_listing_wait_reuses_current_home_page(self):
        from playwright.sync_api import TimeoutError
        from unittest.mock import Mock
        from douyin_viral_collector.browser import BrowserCollector
        collector=Mock()
        page=Mock(url=PROFILE)
        page.wait_for_function.side_effect=TimeoutError('skeleton only')
        with self.assertRaisesRegex(One.BrowserBlocked,'listing_unreadable'):
            BrowserCollector.scan_profile(collector,page,{'sec_uid':ID},True,1,already_open=True)
        collector.open.assert_not_called()
        collector.guard.assert_called_once_with(page)

    def test_empty_result_distinguishes_not_loaded_from_no_matches(self):
        with TemporaryDirectory() as folder:
            p=Path(folder)
            for case,complete,blocked,pending,expected in [
                ('loading',False,'listing_unreadable',0,'unverified'),
                ('partial',False,None,0,'unverified'),
                ('pending',True,None,1,'unverified'),
                ('zero',True,None,0,'verified_no_matches'),
            ]:
                with self.subTest(case=case), patch.object(One,'read_sources',return_value={
                    'works':[],'profile':None,'coverage':{'historical_complete':complete},
                    'blocked':blocked,'pending_likes':pending
                }):
                    result=One.execute(p,p/(case+'.docx'),profile=PROFILE,minimum=30000)
                    self.assertEqual(result['matching_status'],expected)
                    self.assertIsNone(result['output'])
