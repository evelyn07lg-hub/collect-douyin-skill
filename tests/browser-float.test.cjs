const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const M = require('../browser-extension/model.js');
const u='https://www.douyin.com/user/DEMO';
const sample=(n,likes,more={})=>({visible:true,url:'/video/'+n,alt:'测试商家：公开作品',title:'测试作品',likes,...more});
const obs=(cards,more={})=>M.snapshot({url:u,title:'测试商家的抖音 - 抖音',cards,...more});
test('manifest grants access to current tab only on user action',()=>{
 const mf=JSON.parse(fs.readFileSync('browser-extension/manifest.json','utf8'));
 assert.deepEqual(mf.permissions,['activeTab','scripting','storage','tabCapture','offscreen','downloads']);
 assert.ok(!mf.host_permissions&&!mf.content_scripts&&mf.background.service_worker==='background.js');
});
test('rejects deceptive domains, unrelated pages and unverified identity',()=>{
 assert.equal(M.profileUrl('https://www.douyin.com.evil.test/user/demo'),null);
 assert.equal(M.profileUrl('https://www.douyin.com@evil.test/user/demo'),null);
 assert.equal(obs([],{url:'https://www.douyin.com/video/1'}),null);
 assert.equal(obs([],{title:'抖音 - 推荐'}),null);
});
test('filters hidden cards, other authors and duplicates; preserves partial sample',()=>{
 const o=obs([sample(1,'99',{alt:'其他博主：作品'}),sample(2,'99',{visible:false}),sample(3,'3万'),sample(3,'100'),sample(4,'30,000',{alt:'测试商家于20261201发布的作品'})]);
 assert.equal(o.coverage,'partial');
 assert.equal(o.posts.length,2);
 assert.equal(o.posts[0].likes,'3万');
 assert.equal(o.posts[1].likes,30000);
 assert.deepEqual(M.stats(o.posts,'likes'),{n:1,median:30000,average:30000,total:30000});
 assert.deepEqual(M.stats(o.posts,'comments'),{n:0,median:null,average:null,total:null});
});
test('enforces sample cap and preserves zero and independently present metrics',()=>{
 const o=obs([sample(1,'0',{comments:'1'}),sample(2,'4',{comments:'3'}),sample(3,'5')],{limit:2});
 assert.equal(o.posts.length,2);
 assert.deepEqual(M.stats(o.posts,'comments'),{n:2,median:2,average:2,total:4});
 assert.equal(o.posts[0].likes,0);
});
test('copied JSON is valid and empty data is not a negative result',()=>{
 const message=M.buttonPrompt(obs([]));
 assert.match(message,/不把空样本当作没有作品/);
 assert.equal(JSON.parse(message.slice(message.indexOf('\n\n')+2))[0].profile.url,u);
});
const P=require('../browser-extension/peers-model.js');
test('suggests editable keywords from loaded titles without external calls',()=>{
 assert.ok(P.suggest([{title:'给老板的 AI办公练习 #企业培训'}]).includes('AI办公'));
 assert.equal(new URL(P.queryUrl('AI #培训')).origin,'https://www.douyin.com');
 assert.equal(P.queryUrl('   '),null);
});
test('merges duplicate public authors, excludes reference and prevents unsupported post URLs',()=>{
 const o=P.findCandidates([{url:u,visible:true},{url:'/user/B',visible:true,posts:[{url:'/video/100'},{url:'https://fake.example/video/1'}]},
  {url:'/user/B',visible:true,name:'参考同行',posts:[{url:'/video/100'}]},{url:'/user/C',visible:false}],u,M);
 assert.equal(o.length,1);assert.equal(o[0].name,'参考同行');assert.equal(o[0].posts.length,1);
});
test('only saved candidates go to Collect; unsupported evidence is not asserted',()=>{
 const out=P.handoff({url:u,name:'参考'},[{url:'/user/B',status:'跳过'},{url:'/user/C',status:'收藏',posts:[]}]);
 assert.match(out,/没有作品证据就注明/);
 const data=JSON.parse(out.split('\n\n')[1]);
 assert.equal(data.candidates.length,1);
 assert.equal(data.candidates[0].profile,'/user/C');
});

test('filter includes displayed equality without changing precise stats or selected handoff',()=>{
 const o=obs([sample(1,'29,999'),sample(2,'30,000'),sample(3,'3万'),sample(4,'41000'),sample(5,'3.0万'),sample(6,'2.9万'),sample(7,'9.0万'),sample(8,''),sample(9,'1000+')],10);
 const got=P.filterWorks(o.posts,30000,M);
 assert.deepEqual(got.confirmed.map(x=>x.likes),['9.0万',41000,30000,'3万','3.0万']);
 assert.deepEqual(got.below.map(x=>x.likes),[29999,'2.9万']);
 assert.deepEqual(got.pending.map(x=>x.likes),[null,'1000+']);
 assert.equal(M.stats(o.posts,'likes').n,3);
 const payload=JSON.parse(P.workHandoff(o,[o.posts[1].url,o.posts[4].url],30000,M).split('\n\n')[1]);
 assert.equal(payload.visible_sample_size,9); assert.equal(payload.coverage,'partial');
 assert.equal(payload.threshold_mode,'page_display_inclusive');
 assert.deepEqual(payload.posts.map(x=>[x.likes,x.threshold_status,x.threshold_basis]),[
   [30000,'confirmed','exact'],['3.0万','confirmed','page_display']
 ]);
});
test('exact title evidence is distinct from associated link or profile only',()=>{
 const d={posts:[{title:'老板怎么用AI',url:'/video/1'}]};
 assert.equal(P.evidence(d,'AI').level,2);assert.equal(P.evidence(d,'选品').level,1);
 assert.equal(P.evidence({posts:[]},'AI').level,0);
});
