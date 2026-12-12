'use strict';
(() => {
  function workId(raw) {
    try {
      const u=new URL(raw);
      if(u.origin!=='https://www.douyin.com'||u.username||u.password)return null;
      return /^\/video\/(\d{10,21})\/?$/.exec(u.pathname)?.[1]||null;
    } catch {return null;}
  }
  function classify(reason,state) {
    return reason==='ended'&&state?.valid===true&&state?.seeked===false ? 'full' : 'partial';
  }
  const api={workId,classify};
  if(typeof module!=='undefined'&&module.exports)module.exports=api;
  else globalThis.collectRecorderModel=api;
})();
