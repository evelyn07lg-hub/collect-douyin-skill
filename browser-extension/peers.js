(() => {
  'use strict';
  const host=globalThis.__collectPanel, P=globalThis.__collectPeerModel,M=globalThis.__collectModel;
  if (!host?.isConnected) return;
  if(host.collectPeerLoaded){host.collectPeerResume?.();return;}
  host.collectPeerLoaded=true;
  const {body,nav,make,button,current,visible,link,clamp}=host.collectPeerContext;
  const activeKey='peer:active';
  let seed=null, found=[], revision=0, matchedTerm='';
  let tabSession=globalThis.__collectLaunch?.session||null;
  const onResults=()=>/^\/search(?:\/|$)/.test(location.pathname);
  const entryKey=(a,b)=>'peer:item:'+a+'|'+b;
  const shell=make('div',null,body); shell.hidden=true;
  shell.style.cssText='margin-top:10px;padding:9px;border:1px solid #405f4e;border-radius:10px';
  const title=make('h2','找相似博主',shell), context=make('p','',shell);
  const form=make('div',null,shell);
  const words=make('input',null,form); words.maxLength=60; words.placeholder='比如：老板怎么用 AI';
  words.setAttribute('aria-label','要搜索的关键词');
  words.style.cssText='width:100%;padding:7px;border-radius:8px;margin:2px 0 6px;box-sizing:border-box';
  const chips=make('nav',null,form);
  const controls=make('nav',null,form);
  const search=link('https://www.douyin.com/','去抖音搜这个词 ↗',controls);
  search.style.cssText='padding:6px 8px;background:#29523c;border-radius:7px;flex:none';
  const searchSource=()=>{const url=P.queryUrl(words.value); if(url)search.href=url; return url;};
  search.addEventListener('click',e=>{
    const url=searchSource(); e.preventDefault();
    if(!url||!seed){status.textContent='先选参考博主，再输入一个词。';return;}
    openRelated(url,'search');
  });
  words.addEventListener('input',searchSource);
  const own=button('把当前博主加入候选',controls,async()=>{
    await run(async()=>{
      const o=current();if(!seed||!o||o.profile.url===seed.url)return;
      await mark({url:o.profile.url,name:o.profile.name,posts:o.posts.slice(0,3).map(p=>({url:p.url,title:p.title}))},'收藏','来自当前博主主页；是否相似待确认');
    });
  });
  const reload=button('再读本页候选',controls,()=>run(readPage));
  button('复制收藏给 Collect',controls,()=>run(copySaved));
  const status=make('p','',shell);status.setAttribute('role','status');
  const candidates=make('div',null,shell),saved=make('div',null,shell);
  const handle=button('找相似博主',nav,()=>run(async()=>{
    if(!shell.hidden){shell.hidden=true;return;}
    shell.hidden=false;
    await setup();
    if(onResults())await readPage();
    shell.scrollIntoView?.({block:'nearest'});
    clamp();
  }));
  const selected=(o)=>({url:o.profile.url,name:o.profile.name,keywords:P.suggest(o.posts)});
  async function run(cb){try{await cb();}catch{status.textContent='这次没完成，请重新打开浮窗再试。';}}
  async function setup() {
    const request=++revision;
    const data=await chrome.storage.local.get(activeKey);
    if(request!==revision)return;
    seed=tabSession?.seed ?? data[activeKey] ?? null;
    const o=current();
    found=[];matchedTerm='';status.textContent='';reload.hidden=!onResults();
    if (!seed && o) {
      seed=selected(o);
      await chrome.storage.local.set({[activeKey]:seed});
    }
    chips.replaceChildren();
    if (o && o.profile.url!==seed?.url) button('改用当前主页作参考',chips,()=>run(async()=>{
      seed=selected(o);tabSession=null;await chrome.storage.local.set({[activeKey]:seed});words.value='';
      await setup();
    }));
    context.textContent=seed?'参考博主：'+seed.name+'。搜索结果页可读当前显示的主页；是否真的相似，请点原作判断。':'先在一个博主主页打开此入口，设定要找谁的同行。';
    for (const term of seed?.keywords||[])button(term,chips,()=>{words.value=term;searchSource();words.focus();});
    if(onResults())words.value=tabSession?.keyword||termFromLocation();
    else if(!words.value)words.value=tabSession?.keyword||seed?.keywords?.[0]||'';

    searchSource();own.hidden=!o||o.profile.url===seed?.url;
    await render();
  }
  function termFromLocation(){
    try{return P.clean(decodeURIComponent(location.pathname.slice(8)));}catch{return '';}
  }
  function openRelated(url,kind,view='peers'){
    return run(async()=>{
      const result=await chrome.runtime.sendMessage({type:'collect-open-peer-tab',kind,url,
        session:{seed,keyword:kind==='search'?P.clean(words.value):matchedTerm||P.clean(words.value),view}});
      if(!result?.ok)status.textContent='没能打开下一页。可以复制关键词，用抖音页面搜索。';
    });
  }
  async function readPage() {
    if(!seed){status.textContent='请先选定参考博主。';return;}
    if(!onResults()){status.textContent='请先去抖音搜索，再在结果页打开 Collect。';return;}
    const localPath=location.pathname;
    const cards=Array.from(document.querySelectorAll('main a[href], [role="main"] a[href], [data-e2e^="search-result"] a[href]')).slice(0,1000);
    const rows=cards.filter(a=>M.profileUrl(a.href)&&visible(a)).map(a=>{
      const group=a.closest('article, li, [data-e2e="search-result-item"], [data-e2e="search-result-card"]');
      const others=group?new Set([...group.querySelectorAll('a[href]')].filter(visible).map(x=>M.profileUrl(x.href)).filter(Boolean)):new Set();
      const works=others.size===1?[...group.querySelectorAll('a[href]')].filter(x=>visible(x)&&M.workUrl(x.href)):[];
      return {url:a.href,name:a.innerText||a.getAttribute('aria-label')||'',visible:true,
        posts:works.map(x=>({url:x.href,title:x.innerText||x.getAttribute('aria-label')}))};
    });
    if (location.pathname!==localPath)return;
    const lookup=P.findCandidates(rows,seed.url,M);
    found=lookup;matchedTerm=termFromLocation()||tabSession?.keyword||'';
    await render();
    status.textContent=lookup.length?'只读取本页已显示的账号；待核实候选可以打开主页核对。':'本页暂时没读到候选。先在抖音点开一个博主主页，再打开 Collect，点「把当前博主加入候选」。';
  }
  async function stored() {
    const all=await chrome.storage.local.get(null);
    return seed?Object.entries(all).filter(([k])=>k.startsWith('peer:item:'+seed.url+'|')).map(([,v])=>v):[];
  }
  function item(d,parent) {
    const w=make('div',null,parent);w.style.cssText='padding:7px 0;border-bottom:1px solid #405f4e';
    const a=link(d.url,d.name||'打开账号主页',w);
    a.addEventListener('click',e=>{e.preventDefault();openRelated(d.url,'profile');});
    const info=P.evidence(d,d.keyword||matchedTerm);
    make('p',info.label+' · '+(d.reason || info.reason),w);
    const prioritized=[...d.posts].sort((a,b)=>Number(b.url===info.post)-Number(a.url===info.post));
    for(const post of prioritized) {link(post.url,post.title||'打开关联作品',make('div',null,w));}
    if(d.status!=='跳过')button('看这个博主的高赞作品',w,()=>openRelated(d.url,'profile','works'));
    return w;
  }
  async function render() {
    const rev=++revision, rows=await stored();
    if(rev!==revision)return;
    candidates.replaceChildren();saved.replaceChildren();
    const existing=new Set(rows.map(x=>x.url));
    const available=found.filter(d=>!existing.has(d.url));
    for(const [heading,items] of [['有内容线索',available.filter(d=>P.evidence(d,matchedTerm).level===2)],
        ['待核实',available.filter(d=>P.evidence(d,matchedTerm).level<2)]]){
      if(!items.length)continue;
      make('h3',heading+' · '+items.length,candidates);
      for(const d of items){
        const w=item(d,candidates);
        button('收藏',w,()=>run(()=>mark(d,'收藏')));
        button('跳过',w,()=>run(()=>mark(d,'跳过')));
      }
    }
    make('p','当前参考博主的名单 · 已收藏 '+rows.filter(x=>x.status==='收藏').length+' · 已跳过 '+rows.filter(x=>x.status==='跳过').length,saved);
    for(const d of rows) {
      const w=item({...d,reason:(d.status==='跳过'?'已跳过 · ':'已收藏 · ')+d.reason},saved);
      button('撤销',w,()=>run(async()=>{await chrome.storage.local.remove(entryKey(seed.url,d.url));await render();}));
    }
  }
  async function mark(d,flag,reason) {
    if(!seed)return;
    const keyword=matchedTerm||P.clean(words.value), key=entryKey(seed.url,d.url);
    const data=await chrome.storage.local.get(key);
    if(data[key]){status.textContent='已经记录，可在下面撤销。';return;}
    await chrome.storage.local.set({[key]:{...d,keyword,status:flag,reason:reason||
      P.evidence(d,keyword).reason}});
    await render();
  }
  async function copySaved() {
    if(!seed)return;
    const rows=await stored();if(!rows.some(x=>x.status==='收藏')){status.textContent='先收藏至少一个候选。';return;}
    const text=P.handoff(seed,rows);
    try{await navigator.clipboard.writeText(text);status.textContent='已复制，粘贴到 Collect 的对话即可。';}
    catch{shell.querySelector('textarea')?.remove();const box=make('textarea',null,shell);box.readOnly=true;box.value=text;box.select();status.textContent='请按 Ctrl+C 手动复制。';}
  }
  host.collectPeerRoute=()=>{if(!shell.hidden)run(async()=>{await setup();if(onResults())await readPage();});};
  host.collectPeerResume=()=>{
    tabSession=globalThis.__collectLaunch?.session||tabSession;
    if(tabSession?.view==='works'&&!onResults()){host.collectOpenWorks?.();return;}
    if(onResults()||globalThis.__collectLaunch?.resume){
      if(shell.hidden)handle.click(); else host.collectPeerRoute();
    }
  };
  host.collectPeerResume();
})();
