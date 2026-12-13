"""Resolve one creator using visible results from Douyin's ordinary Users search."""
import argparse
import json
import re
from pathlib import Path
from time import monotonic
from unicodedata import normalize
from urllib.parse import parse_qs, quote, unquote, urlsplit

from .browser import BrowserBlocked, BrowserCollector
from .progress import progress
from .storage import lock

ROOT=Path(__file__).resolve().parents[2]
FIELDS=r"""()=>{
 const scope=document.querySelector('#search-content-area,[data-e2e="search-content-area"]');
 if(!scope)return {rows:[],busy:true};
 const visible=n=>Boolean(n?.getClientRects().length)&&getComputedStyle(n).visibility==='visible';
 const links=[...scope.querySelectorAll('a[href*="/user/"]')].filter(n=>{
  let u;try{u=new URL(n.href,location.href)}catch(e){return false}
  return visible(n)&&u.protocol==='https:'&&['www.douyin.com','douyin.com'].includes(u.host)&&
         /^\/user\/[A-Za-z0-9_-]{3,180}\/?$/.test(u.pathname)&&!/^\/user\/self\/?$/.test(u.pathname);
 });
 const lines=n=>(n?.innerText||'').split('\n').map(t=>t.trim()).filter(Boolean);
 const firstName=items=>items.find(t=>!(/^(关注|已关注|互相关注|进入主页|查看主页|私信)$/.test(t)||
   /^(抖音号|粉丝|获赞|作品|简介)[：:\s]/.test(t)))||'';
 const named=n=>[...n.querySelectorAll('[data-e2e="user-info-name"],[data-e2e="user-name"],[data-e2e="search-user-name"]')]
   .filter(visible).map(x=>firstName(lines(x))).find(Boolean);
 const rows=[];
 for(const a of links){
  const own=firstName(lines(a));let name=named(a)||own, number=null, fans=null;
  for(let n=a,i=0;n&&n!==scope&&i<4;n=n.parentElement,i++){
   const urls=new Set(links.filter(x=>n.contains(x)).map(x=>new URL(x.href).pathname.replace(/\/$/,'')));
   if(urls.size!==1)break;
   const t=lines(n).join(' '), metadata=/(?:抖音号\s*[:：]|粉丝\s*[:：]?\s*\d)/.test(t);
   if(!metadata)continue;
   name=named(n)||name||firstName(lines(n));
   number=t.match(/抖音号\s*[:：]\s*([A-Za-z0-9_.-]+)/)?.[1]||null;
   fans=t.match(/粉丝\s*[:：]?\s*(\d[\d,.]*\s*[万亿]?)/)?.[1]?.trim()||null;
   break;
  }
  if(name)rows.push({url:a.href,name,number,fans});
 }
 const busy=[...scope.querySelectorAll('[aria-busy="true"],[role="progressbar"],[data-e2e*="skeleton"]')].some(visible);
 return {rows,busy};
}"""

def canonical_name(s):
    return normalize('NFC',str(s)).strip()

def create_query(name):
    value=canonical_name(name)
    if not value or len(value)>100 or '://' in value or any(ord(c)<32 for c in value):
        raise ValueError('请输入一个博主的昵称，不要把整句话、链接或多个名字作为搜索词。')
    return value, 'https://www.douyin.com/search/'+quote(value,safe='')+'?type=user'

def normalize_rows(rows):
    from .one_request import profile_id
    seen={}
    for raw in rows:
        uid=profile_id(raw.get('url',''))
        name=canonical_name(raw.get('name') or '')
        if not uid or not name or len(name)>100 or any(ord(c)<32 for c in name):
            continue
        row={'sec_uid':uid,'name':name,'url':'https://www.douyin.com/user/'+uid}
        for key in ('number','fans'):
            value=raw.get(key)
            if isinstance(value,str) and re.fullmatch(r'[A-Za-z0-9.,_\- 万亿]{1,45}',value):
                row[key]=value
        prior=seen.get(uid)
        if prior is None:
            seen[uid]=row
        elif prior['name']==name and not any(prior.get(k) and row.get(k) and prior[k]!=row[k] for k in ('number','fans')):
            prior.update(row)
        else:
            prior['conflicting']=True
    return list(seen.values())

def decide(name, observed, settled):
    exact=[c for c in observed if c['name']==name]
    candidates=exact+[c for c in observed if c['name']!=name]
    if not settled:
        return {'status':'search_not_loaded','profile':None,'candidates':candidates[:5],
                'message':'搜索结果未稳定，尚未确认博主；没有刷新重试。'}
    if len(exact)==1 and not any(c.get('conflicting') for c in observed):
        return {'status':'candidate_found','profile':None,'candidates':exact}
    return {'status':'choose_candidate' if candidates else 'search_not_loaded','profile':None,'candidates':candidates[:5],
            'message':'搜索结果里无法唯一确认博主，请选一个候选；都不是的话再发主页链接。' if candidates
                      else '没有读到可核验的账号结果，不能判断这个博主是否存在。'}

def search_on_page(collector, page, name, timeout=23):
    """Navigate once, wait for visible user cards, return a decision without opening ambiguities."""
    from playwright.sync_api import Error as PlaywrightError
    name,url=create_query(name)
    progress('正在搜索抖音用户：'+name)
    try:
        response=page.goto(url,wait_until='domcontentloaded',timeout=25000)
    except PlaywrightError:
        response=None
    status=getattr(response,'status',None)
    for condition,code in ((status==429,'rate_limited'),(status in (401,403),'access_denied'),
                           (isinstance(status,int) and status>=500,'site_unavailable')):
        if condition:raise BrowserBlocked('browser_action_required: '+code)
    until=monotonic()+timeout
    last=None;since=None;observed=[]
    while True:
        collector.guard(page)
        current=urlsplit(page.url)
        if (current.scheme!='https' or current.netloc not in ('www.douyin.com','douyin.com') or
                unquote(current.path.removesuffix('/'))!='/search/'+name or parse_qs(current.query).get('type')!=['user']):
            raise BrowserBlocked('browser_action_required: search_page_unverified')
        snapshot=page.evaluate(FIELDS)
        observed=normalize_rows(snapshot['rows'])
        signature=tuple((c['sec_uid'],c['name'],c.get('number'),bool(c.get('conflicting'))) for c in observed)
        now=monotonic()
        if not snapshot['busy'] and signature:
            if signature!=last:since=now
            elif now-since>=2.0:return decide(name,observed,True)
            last=signature
        else:last=None;since=None
        if now>=until:return decide(name,observed,False)
        page.wait_for_timeout(500)

def resolve_verified(collector,page,name):
    from .one_request import verify_home
    result=search_on_page(collector,page,name)
    if result['status']!='candidate_found':
        return result
    target=result['candidates'][0]
    try:
        profile=verify_home(collector,page,target['sec_uid'],target['name'])
    except BrowserBlocked as exc:
        return dict(result,status='profile_not_verified',blocked=str(exc),
                    message='找到了候选，但还没有核对成功；不能拿该候选直接采集。')
    return dict(result,status='resolved',profile=profile,message='已通过搜索结果及账号主页核对。')

def main(workspace,args):
    from .one_request import open_local_browser
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--name',required=True)
    p.add_argument('--browser',choices=['edge','chrome','chromium'])
    a=p.parse_args(args)
    name,_=create_query(a.name)
    config=workspace/'config.json'
    config=json.loads((config if config.is_file() else ROOT/'config.example.json').read_text(encoding='utf-8-sig'))
    if a.browser:config['browser']=a.browser
    root=(workspace/config.get('data_dir','data')).resolve()
    root.mkdir(parents=True,exist_ok=True)
    try:
        with lock(root/'collect.lock'),open_local_browser(config,root) as context:
            page=context.new_page()
            # Search guard only reads visible block messages; no project database access.
            class SearchBrowser:
                guard=BrowserCollector.guard
                open=BrowserCollector.open
                store=type('NullStore',(),{'event':lambda *args:None})()
            return resolve_verified(SearchBrowser(),page,name)
    except (BrowserBlocked,ImportError,TimeoutError) as exc:
        return {'status':'search_blocked','profile':None,'candidates':[],'blocked':str(exc)[:180],
                'message':'未能核实搜索结果；根据当前登录、验证或浏览器状态处理，不循环刷新。'}
