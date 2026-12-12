(() => {
  'use strict';
  const OLD = globalThis.__collectPanel;
  if (OLD?.isConnected) { OLD.collectOpen(); return; }
  const M = globalThis.__collectModel;
  const host = document.createElement('collect-creator-desk');
  globalThis.__collectPanel = host;
  const shadow = host.attachShadow({mode:'closed'});
  const style = document.createElement('style');
  style.textContent = `
    :host{all:initial;display:block!important;position:fixed!important;right:18px;top:74px;z-index:2147483647!important;
    width:min(376px,calc(100vw - 24px));font-family:system-ui,"Microsoft YaHei",sans-serif!important;color-scheme:dark}
    *{box-sizing:border-box}section{background:#14201a;color:#f2faf5;border:1px solid #3d5649;border-radius:16px;box-shadow:0 10px 32px #0009;overflow:auto;max-height:calc(100dvh - 22px)}
    header{padding:12px 12px 10px;display:flex;align-items:center;gap:5px;border-bottom:1px solid #30463a;cursor:move;touch-action:none;user-select:none}
    strong{flex:1;font-size:13px;letter-spacing:1px;color:#bbefce}
    main{padding:12px}h2{font-size:16px;margin:2px 0 8px;overflow-wrap:anywhere}p{font-size:12px;line-height:1.5;color:#bdd0c4;margin:8px 0}
    button,select,a{font:inherit}button,select{color:#e9f6ef;background:#24382d;border:1px solid #405f4e;border-radius:7px;padding:5px 8px;font-size:12px;cursor:pointer}
    button:disabled{opacity:.5;cursor:default}button.primary{background:#aee9c8;color:#10281c;font-weight:700}
    label{font-size:12px;color:#c3d6c9;display:inline-flex;align-items:center;gap:4px;margin-right:7px}
    .stats{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:5px;margin:10px 0}
    article{background:#1d3025;border-radius:8px;padding:7px 5px;text-align:center;overflow-wrap:anywhere}
    article b{display:block;font-size:15px;color:#b8f0cf}small{font-size:11px;color:#bdcfc3}
    ul{padding:0;list-style:none;max-height:128px;overflow:auto;margin:7px 0}li{padding:5px 1px;border-bottom:1px solid #30463a;display:flex;gap:6px;align-items:start}
    li span{font-size:11px;color:#c2d9c9;white-space:nowrap}a{font-size:12px;color:#d2f6e1;overflow-wrap:anywhere;flex:1}
    nav{display:flex;gap:5px;flex-wrap:wrap;margin-top:8px}.tip{min-height:18px;margin-bottom:0;color:#bbefce}
    textarea{display:block;width:100%;height:82px;margin-top:6px;background:#14281d;color:#e8f5eb;border:1px solid #496756}
    [hidden]{display:none!important}`;
  const make = (tag, text, parent) => {
    const n = document.createElement(tag);
    if (text !== null && text !== undefined) n.textContent = text;
    parent?.append(n); return n;
  };
  const box = make('section',null,shadow);
  shadow.prepend(style);
  box.setAttribute('aria-label','Collect 对标浮窗');
  const bar = make('header',null,box);
  make('strong','COLLECT / 对标工作台',bar);
  const button = (title,parent,fn) => {
    const b = make('button',title,parent); b.type='button'; b.addEventListener('click',fn);return b;
  };
  const fold = button('收起',bar,()=>expand(body.hidden));
  button('关闭',bar,()=>{ resize.abort(); clearInterval(routeTimer); host.remove(); });
  const body = make('main',null,box);
  const name = make('h2','正在读取主页',body);
  const options = make('div',null,body);
  const select = (label, choices) => {
    const wrapper=make('label',label,options), s=make('select',null,wrapper);
    for (const [k,v] of choices) {const o=make('option',v,s);o.value=k;}
    return s;
  };
  const limit=select('样本',[[10,'前 10 条'],[20,'前 20 条'],[30,'前 30 条']]);
  const metric=select('统计',[['median','中位数'],['average','平均值'],['total','合计']]);
  const hint=make('p','',body), tiles=make('div',null,body);
  tiles.className='stats';
  const list=make('ul',null,body);
  const nav=make('nav',null,body);
  host.collectPeerContext={body, nav, make, button, tip:()=>tip, current, visible, link, clamp};
  button('读本页',nav,refresh);
  const save=button('收藏主页',nav,toggleSave);
  button('收藏夹',nav,showSaved);
  const copy=button('复制给 Collect',nav,copyPrompt);copy.className='primary';
  const file=button('导出 JSON',nav,download);
  const shelves=make('ul',null,body); shelves.hidden=true;
  const tip=make('p','',body);tip.className='tip';tip.setAttribute('role','status');
  let obs=null, route=location.pathname + document.title, readId=0;
  function expand(visible) {body.hidden=!visible;fold.textContent=visible?'收起':'展开';fold.setAttribute('aria-expanded',String(visible));}
  host.collectOpen=()=>{expand(true);refresh();};
  function clamp() {
    const r=host.getBoundingClientRect();
    if (r.left<8 || r.top<8 || r.right>innerWidth-8 || r.bottom>innerHeight-8) position(r.left,r.top);
  }
  function position(x,y) {
    const r=host.getBoundingClientRect();
    host.style.setProperty('left',Math.max(8,Math.min(x,innerWidth-r.width-8))+'px','important');
    host.style.setProperty('top',Math.max(8,Math.min(y,innerHeight-r.height-8))+'px','important');
    host.style.setProperty('right','auto','important');
  }
  let drag=null;
  bar.addEventListener('pointerdown',e=>{
    if (e.target.closest('button') || e.button!==0) return;
    const r=host.getBoundingClientRect();
    drag=[e.pointerId,e.clientX-r.left,e.clientY-r.top];bar.setPointerCapture(e.pointerId);
  });
  bar.addEventListener('pointermove',e=>{if(drag?.[0]===e.pointerId)position(e.clientX-drag[1],e.clientY-drag[2]);});
  for (const k of ['pointerup','pointercancel','lostpointercapture']) bar.addEventListener(k,()=>{drag=null;});
  const resize=new AbortController();window.addEventListener('resize',clamp,{signal:resize.signal});
  function visible(n) {
    if (!n || !n.getClientRects().length || n.closest('[hidden],[aria-hidden="true"]')) return false;
    const v=getComputedStyle(n);return v.display!=='none' && v.visibility!=='hidden';
  }
  function field(a, selectors) {
    for (const s of selectors) {const v=a.querySelector(s); if(visible(v))return v.innerText.trim();}
    return '';
  }
  async function refresh() {
    const id=++readId; route=location.pathname + document.title; tip.textContent='';
    body.querySelector('textarea')?.remove();
    const cards=Array.from(document.querySelectorAll('a:has(.author-card-user-video-like)')).slice(0,500).map(a=>({
      url:a.href, visible:visible(a), alt:a.querySelector('img')?.getAttribute('alt'),
      title:field(a,['p']), likes:field(a,['.author-card-user-video-like']),
      comments:field(a,['.author-card-user-video-comment']),
      favorites:field(a,['.author-card-user-video-collect'])
    }));
    obs=M.snapshot({url:location.href,title:document.title,cards,limit:Number(limit.value)});
    draw();
    try {
      const url=obs?.profile.url;
      if (url) {
        const stored=await chrome.storage.local.get('collect:'+url);
        if (id===readId && url===obs?.profile.url) save.textContent=stored['collect:'+url]?'取消收藏':'收藏主页';
      }
    } catch { if(id===readId)tip.textContent='暂时读不到本地收藏。'; }
  }
  function draw() {
    name.textContent=obs?.profile.name || '暂未核实主页';
    hint.textContent=!obs?'请确认作品主页已正常打开，再点「读本页」。遇到验证或页面报错，本工具不会代为处理。':
      obs.posts.length?'已读取 '+obs.posts.length+' 条已加载作品，按页面顺序（可能含置顶）。缩写和缺失数字不计入统计。':
      '本页暂未读到可确认的作品。可以在正常页面向下浏览后再点「读本页」，不代表该账号没有作品。';
    tiles.replaceChildren();list.replaceChildren();
    for(const [key,label] of [['likes','点赞'],['comments','评论'],['favorites','收藏']]){
      const a=make('article',null,tiles), s=M.stats(obs?.posts||[],key), v=s[metric.value];
      make('small',label,a);make('b',v===null?'—':v.toLocaleString('zh-CN'),a);
      make('small',s.n?'样本 '+s.n:'无精确数据',a);
    }
    for(const p of obs?.posts||[]) {
      const row=make('li',null,list);link(p.url,p.title||'打开原作',row);
      make('span',p.likes===null?'赞·未知':'赞 '+p.likes,row);
    }
    save.disabled=copy.disabled=!obs;file.disabled=!obs?.posts.length;host.collectRefreshWorks?.();clamp();
  }
  function link(url,label,parent) {
    const a=make('a',label,parent); a.href=url;a.target='_blank'; a.rel='noopener noreferrer'; return a;
  }
  function current(){return obs?.profile.url===M.profileUrl(location.href)?obs:null;}
  async function toggleSave() {
    const o=current();if(!o)return;
    const key='collect:'+o.profile.url;save.disabled=true;
    try {
      const state=await chrome.storage.local.get(key);
      if (state[key]) {await chrome.storage.local.remove(key);tip.textContent='已取消收藏。';}
      else {await chrome.storage.local.set({[key]:o.profile});tip.textContent='已收藏到这台电脑。';}
      if(!shelves.hidden)await renderSaved();
      if(obs?.profile.url===o.profile.url)save.textContent=state[key]?'收藏主页':'取消收藏';
    } catch {tip.textContent='本地收藏操作失败。';}
    finally{save.disabled=!obs;}
  }
  async function renderSaved() {
    shelves.replaceChildren();
    const all=await chrome.storage.local.get(null);
    for(const [k,data] of Object.entries(all).filter(([k])=>k.startsWith('collect:')).sort((a,b)=>String(a[1]?.name).localeCompare(String(b[1]?.name),'zh-CN'))){
      const url=M.profileUrl(data?.url);if(!url)continue;
      const li=make('li',null,shelves);link(url,data.name||url,li);
      button('移除',li,async()=>{try{await chrome.storage.local.remove(k);await renderSaved();await refresh();}catch{tip.textContent='移除失败。';}});
    }
    if(!shelves.children.length)make('li','还没有收藏的主页。',shelves);
  }
  async function showSaved() {
    shelves.hidden=!shelves.hidden;
    if(!shelves.hidden)try{await renderSaved();}catch{tip.textContent='暂时读不到本地收藏。';}
  }
  async function copyPrompt() {
    const o=current();if(!o)return;
    const text=M.buttonPrompt(o);
    try {await navigator.clipboard.writeText(text);tip.textContent='已复制，粘贴到 Codex 的 Collect 对话。';}
    catch {
      body.querySelector('textarea')?.remove();
      const t=make('textarea',null,body);t.readOnly=true;t.value=text;t.setAttribute('aria-label','要复制给 Collect 的内容');t.select();
      tip.textContent='浏览器没有自动复制，请按 Ctrl+C 手动复制。';
    }
  }
  function download() {
    const o=current();if(!o?.posts.length)return;
    const u=URL.createObjectURL(new Blob([JSON.stringify([o],null,2)],{type:'application/json'}));
    const a=make('a',null,shadow);a.href=u;a.download='collect-observation.json';a.click();a.remove();
    setTimeout(()=>URL.revokeObjectURL(u),4000);
    tip.textContent='已请求下载。把 JSON 发给 Codex，即可接着分析。';
  }
  limit.addEventListener('change',refresh);metric.addEventListener('change',draw);
  document.documentElement.append(host); expand(true);refresh();
  const routeTimer=setInterval(()=>{
    if(location.pathname + document.title!==route){body.querySelector('textarea')?.remove(); refresh();host.collectPeerRoute?.();}
  },500);
})();
