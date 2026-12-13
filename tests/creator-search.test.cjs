const {readFileSync}=require('node:fs');
const {resolve}=require('node:path');
const {test}=require('node:test');
const assert=require('node:assert/strict');
const {runInNewContext}=require('node:vm');
const body=readFileSync(resolve(__dirname,'../src/douyin_viral_collector/creator_search.py'),'utf8').split('FIELDS=r"""')[1].split('"""')[0];
const host='https://www.douyin.com';
function link(href,text,hidden=false){
 return {href,innerText:text,getClientRects:()=>hidden?[]:[{}],querySelectorAll:()=>[],contains(n){return n===this}};
}
test('reads visible account anchors with display metadata, not personal nav or hidden placeholders',()=>{
 const a=link(host+'/user/exact01','蜗牛学长\n抖音号：703620023\n粉丝 15.8万');
 const hidden=link(host+'/user/hidden1','蜗牛学长',true);
 const self=link(host+'/user/self','我的');
 const untrusted=link('https://other.test/user/exact02','蜗牛学长');
 const result=runInNewContext(body,{
  location:{href:host+'/search/test?type=user'},
  URL,
  document:{querySelector:()=>({querySelectorAll:selector=>selector.startsWith('a[')?[hidden,a,self,untrusted]:[]})},
  getComputedStyle:()=>({visibility:'visible'}),
 })();
 assert.equal(result.rows.length,1);assert.equal(result.busy,false);
 assert.equal(result.rows[0].name,'蜗牛学长');assert.equal(result.rows[0].number,'703620023');
 assert.equal(result.rows[0].fans,'15.8万');
});
