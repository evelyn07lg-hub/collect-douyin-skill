from contextlib import nullcontext
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock,patch

from douyin_viral_collector import creator_search as CS,one_request as B
from douyin_viral_collector.browser import BrowserBlocked

N='蜗牛学长'
P='https://www.douyin.com/user/'
A={'name':N,'url':P+'exact1','number':'703620023'}
B2={'name':N,'url':P+'exact2'}
NEAR={'name':'他们都叫我蜗牛学长','url':P+'similar3'}

class CreatorSearchTests(TestCase):
 def test_search_waits_same_page_and_returns_late_exact_candidate(self):
  p=Mock(url=CS.create_query(N)[1]);p.goto.return_value=SimpleNamespace(status=200)
  p.evaluate.side_effect=[
   {'rows':[],'busy':True},{'rows':[NEAR,A],'busy':False},
   {'rows':[NEAR,A],'busy':False},{'rows':[NEAR,A],'busy':False},
  ]
  with patch.object(CS,'monotonic',side_effect=[0,0,1,2,3]):
   r=CS.search_on_page(Mock(),p,N)
  self.assertEqual(r['status'],'candidate_found')
  self.assertEqual(r['candidates'][0]['url'],A['url'])
  p.goto.assert_called_once()
  p.reload.assert_not_called()
 def test_ambiguous_and_fuzzy_search_never_opens_profile(self):
  for rows in ([A,B2],[NEAR]):
   with self.subTest(rows=rows),patch.object(CS,'search_on_page',return_value=CS.decide(N,CS.normalize_rows(rows),True)),patch.object(B,'verify_home') as verify:
    r=CS.resolve_verified(Mock(),Mock(),N)
    self.assertEqual(r['status'],'choose_candidate')
    self.assertIsNone(r['profile'])
    verify.assert_not_called()
 def test_search_result_must_also_match_actual_homepage(self):
  decision=CS.decide(N,CS.normalize_rows([A,A,NEAR]),True)
  with patch.object(CS,'search_on_page',return_value=decision),patch.object(B,'verify_home',side_effect=BrowserBlocked('profile_identity_changed')) as verify:
   guard=Mock();p=Mock()
   r=CS.resolve_verified(guard,p,N)
   verify.assert_called_once_with(guard,p,'exact1',N)
   self.assertIsNone(r['profile']);self.assertEqual(r['status'],'profile_not_verified')
 def test_profile_still_wins_and_explicit_nickname_is_not_replaced_by_cache(self):
  base={'public_profiles':[dict(name=N,sec_uid='oldMatch',name_verified=True)]}
  self.assertEqual(B.request_target(None,A['url'],30000,base,creator=N),('exact1',30000,None))
  self.assertEqual(B.request_target(None,None,30000,base,creator=N),(None,30000,N))
 def test_unsettled_search_never_returns_an_account_even_if_one_candidate_appeared(self):
  r=CS.decide(N,CS.normalize_rows([A]),False)
  self.assertEqual(r['status'],'search_not_loaded')
  self.assertIsNone(r['profile'])
 def test_rate_limit_stops_without_polling_or_refresh(self):
  p=Mock(url=CS.create_query(N)[1]);p.goto.return_value=SimpleNamespace(status=429)
  with self.assertRaisesRegex(BrowserBlocked,'rate_limited'):CS.search_on_page(Mock(),p,N)
  p.evaluate.assert_not_called();p.reload.assert_not_called()
 def test_ambiguity_does_not_start_scan_or_create_word(self):
  with TemporaryDirectory() as f:
   p=Path(f);collector=Mock();page=Mock()
   result=CS.decide(N,CS.normalize_rows([A,B2]),True)
   with patch.object(B,'BrowserCollector',return_value=collector),patch.object(B,'open_local_browser',return_value=nullcontext(SimpleNamespace(new_page=lambda:page))),patch.object(CS,'resolve_verified',return_value=result):
    r=B.execute(p,p/'out.docx',creator=N,minimum=30000,authorize_media=True,browser='edge')
   self.assertIsNone(r['output']);self.assertEqual(r['matching_status'],'unverified')
   self.assertFalse((p/'out.docx').exists())
   collector.scan_profile.assert_not_called()
   page.close.assert_called_once()
