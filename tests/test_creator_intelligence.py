import json,tempfile,unittest
from pathlib import Path
from douyin_viral_collector.creator_intelligence import ingest,monitor,analyze,rank_peers,platform_of

PROFILE='https://www.xiaohongshu.com/user/profile/abc123'
def scan(at,likes,second=False):
 posts=[{'url':'https://www.xiaohongshu.com/explore/post123','likes':likes,'title':'创业获客','caption':'讲创业获客','media_type':'image','published_at':'2026-12-06'}]
 if second:posts.append({'url':'https://www.xiaohongshu.com/explore/post456','likes':620,'title':'创业复盘','caption':'复盘','media_type':'image','published_at':'2026-12-07'})
 return {'profile':{'url':PROFILE,'name':'示例','followers':12000,'bio':'创业内容'},'observed_at':at,'coverage':'complete','posts':posts}

class CreatorIntelligenceTest(unittest.TestCase):
 def test_platform_and_threshold_crossing(self):
  self.assertEqual(platform_of(PROFILE),'xiaohongshu')
  with tempfile.TemporaryDirectory() as folder:
   ingest(folder,scan('2026-12-06T08:00:00+08:00',480))
   ingest(folder,scan('2026-12-07T08:00:00+08:00',501,True))
   result=monitor(folder,PROFILE,500,True)
   self.assertEqual(len(result['newly_qualified']),2)
   self.assertTrue(result['complete'])
   self.assertEqual(analyze(folder,PROFILE)['posts_observed'],2)
 def test_ambiguous_display_is_unresolved(self):
  with tempfile.TemporaryDirectory() as folder:
   ingest(folder,scan('2026-12-07T08:00:00+08:00','1.2万'))
   result=monitor(folder,PROFILE,500,True)
   self.assertEqual(result['newly_qualified'],[])
   self.assertEqual(len(result['unresolved_likes']),1)
   self.assertFalse(result['complete'])
 def test_peer_ranking_needs_real_pool(self):
  items=[]
  for i in range(5):
   item=scan(f'2026-12-07T0{i}:00:00+08:00',i*100+100)
   item['profile']['url']=f'https://www.xiaohongshu.com/user/profile/{i}'
   item['profile']['followers']=1000+i*1000
   item['posts']=[dict(item['posts'][0],url=f'https://www.xiaohongshu.com/explore/{i}{j}',likes=i*100+j*10+100) for j in range(3)]
   items.append(item)
  ranked=rank_peers('xiaohongshu',items)
  self.assertTrue(ranked['head_label_available'])
  self.assertTrue(ranked['candidates'][0]['head_verified'])
  self.assertEqual(ranked['ranking_scope'],'observed_candidates_only')
 def test_cross_platform_post_rejected(self):
  item=scan('2026-12-07T08:00:00+08:00',600)
  item['posts'][0]['url']='https://www.douyin.com/video/123'
  with tempfile.TemporaryDirectory() as folder:
   with self.assertRaises(ValueError):ingest(folder,item)

if __name__=='__main__':unittest.main()
