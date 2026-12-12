(() => {
  const host=globalThis.__collectPanel,M=globalThis.__collectModel,P=globalThis.__collectPeerModel;
  if(!host?.isConnected||host.collectWorksLoaded)return;
  host.collectWorksLoaded=true;
  const {body,nav,make,button,current,link,clamp}=host.collectPeerContext;
  const section=make('div',null,body); section.hidden=true;
  section.style.cssText='margin-top:10px;padding:8px;border:1px solid #405f4e;border-radius:10px';
  make('h2','筛高赞作品',section);
  const controls=make('nav',null,section), label=make('label','至少多少赞',controls), input=make('input',null,label);
  input.type='number';input.min='0';input.max=String(Number.MAX_SAFE_INTEGER);input.step='1';input.value='30000';
  input.style.cssText='width:95px;background:#24382d;color:inherit;border:1px solid #405f4e;padding:4px;border-radius:6px';
  const status=make('p','',section);status.setAttribute('role','status');
  const list=make('div',null,section), actions=make('nav',null,section);
  let previous=null, selected=new Set();
  const copy=button('复制选中作品给 Collect',actions,async()=>{
    const o=current(), n=minimum();
    if(!o||n===null||!selected.size)return;
    const value=P.workHandoff(o,selected,n,M);
    section.querySelector('textarea')?.remove();
    try {await navigator.clipboard.writeText(value);status.textContent='已复制，粘贴到 Codex 的 Collect 对话即可。';}
    catch{const t=make('textarea',null,section);t.value=value;t.readOnly=true;t.select();status.textContent='请按 Ctrl+C 手动复制。';}
  });
  copy.className='primary';
  function minimum(){const n=Number(input.value);return input.value!==''&&Number.isSafeInteger(n)&&n>=0?n:null;}
  const handle=button('筛高赞作品',nav,()=>{
    if(!section.hidden){section.hidden=true;return;}
    section.hidden=false;draw();section.scrollIntoView?.({block:'nearest'});clamp();
  });
  function draw(){
    if(section.hidden)return;
    section.querySelector('textarea')?.remove();
    const o=current(),n=minimum();
    list.replaceChildren();copy.disabled=true;
    if(previous!==o?.profile.url){selected.clear();previous=o?.profile.url;}
    if(!o||n===null){selected.clear();status.textContent=o?'请输入有效的非负整数。':'先打开可确认的抖音博主主页。';return;}
    const {confirmed,pending,below}=P.filterWorks(o.posts,n,M);
    const available=new Set([...confirmed,...pending].map(x=>x.url));
    selected=new Set([...selected].filter(x=>available.has(x)));
    status.textContent='已读 '+o.posts.length+' 条本页作品（不代表完整历史）。按显示低于门槛 '+below.length+' 条。';
    function group(name,rows){
      make('p',name+' · '+rows.length,list);
      if(!rows.length)return;
      const pane=make('ul',null,list);
      for(const p of rows){
        const li=make('li',null,pane), c=make('input',null,li);c.type='checkbox';c.checked=selected.has(p.url);
        c.setAttribute('aria-label','选中 '+(p.title||p.url));
        c.addEventListener('change',()=>{if(c.checked)selected.add(p.url);else selected.delete(p.url);count();});
        link(p.url,p.title||'打开原作',li);
        make('span',p.likes===null?'未知':String(p.likes)+(p.threshold_basis==='page_display'?'（页面显示）':''),li);
      }
    }
    function count(){copy.disabled=!selected.size;copy.textContent='复制选中作品给 Collect'+(selected.size?'（'+selected.size+'）':'');}
    group('按页面显示达标',confirmed);group('点赞数待核实',pending);count();
  }
  input.addEventListener('input',draw);
  host.collectRefreshWorks=()=>{handle.hidden=!M.profileUrl(location.href);draw();};
  host.collectRefreshWorks();
  host.collectOpenWorks=()=>{section.hidden=false;draw();section.scrollIntoView?.({block:'nearest'});clamp();};
})();
