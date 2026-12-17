const $=id=>document.getElementById(id), say=text=>$('feedback').textContent=text;
const database=new Promise((resolve,reject)=>{
  const req=indexedDB.open('shiye',1);
  req.onupgradeneeded=()=>req.result.createObjectStore('pending',{keyPath:'uid'});
  req.onsuccess=()=>resolve(req.result);
  req.onerror=()=>reject(req.error);
});
async function store(action,value){
  const db=await database;
  return new Promise((resolve,reject)=>{
    const t=db.transaction('pending','readwrite'), table=t.objectStore('pending');
    const r=value===undefined?table[action]():table[action](value);
    t.oncomplete=()=>resolve(r.result);
    t.onabort=()=>reject(t.error);
  });
}
async function show(){
  const rows=(await store('getAll')).sort((a,b)=>a.time-b.time);
  $('queue').replaceChildren();$('count').textContent=rows.length;
  if(!rows.length) $('queue').innerHTML='<p>暂时没有待同步的收藏</p>';
  for(const row of rows){
    let el=document.createElement('article'),txt=document.createElement('span'),del=document.createElement('button');
    txt.textContent=(row.private?'仅本地 · ':'')+row.note.slice(0,75)+(row.files.length?' · '+row.files.length+' 张图片':'');
    del.textContent='移除';del.onclick=async()=>{
      if(confirm('确认从手机移除这条尚未同步的收藏？')){await store('delete',row.uid);show()}
    };
    el.append(txt);
    if(navigator.share){
      const copy=document.createElement('button');copy.textContent='备份';
      copy.onclick=async()=>{
        const files=row.files.map(img=>new File([img.bytes],img.name,{type:img.type}));
        if(row.note||row.tags) files.unshift(new File([row.note+'\n'+row.tags],'知枢笔记.txt',{type:'text/plain'}));
        try{await navigator.share({files})}catch(e){if(e.name!=='AbortError')say('当前浏览器无法分享这组文件，请保留原始资料。')}
      };
      el.append(copy);
    }
    el.append(del);$('queue').append(el);
  }
  $('summary').textContent=localStorage.phone?'已配对 · 重新配对':'配对电脑';
}
$('files').onchange=()=>{$('files').parentNode.firstChild.textContent=$('files').files.length?'已选 '+$('files').files.length+' 张':'＋ 添加图片'};
$('capture').onsubmit=async e=>{
  e.preventDefault();
  const f=e.target, note=f.note.value.trim(),files=Array.from($('files').files);
  if(!note&&!files.length)return say('请先输入文字或添加图片');
  if(files.length>6||files.reduce((n,b)=>n+b.size,0)>31*1024**2)return say('每次最多 6 张、合计 31 MB，请分批保存。');
  const btn=f.querySelector('button');btn.disabled=true;
  try{
    // Copy photo bytes now. A file picker URL may expire before the next launch.
    const copies=await Promise.all(files.map(async f=>({name:f.name,type:f.type,bytes:await f.arrayBuffer()})));
    await store('put',{uid:crypto.randomUUID(),note,tags:f.tags.value,private:f.elements.private.checked,files:copies,time:Date.now()});
    f.reset();$('files').onchange();say('已存到这台手机，回家后点「同步到电脑」。');await show();
  }catch{say('保存失败，请检查手机存储空间并重试。')}
  finally{btn.disabled=false}
};
$('pairform').onsubmit=async e=>{
  e.preventDefault();
  try{
    const r=await fetch('/pair',{method:'POST',body:new FormData(e.target)});
    if(!r.ok)return say('配对码无效或已过期，请在电脑重新生成。');
    localStorage.phone=(await r.json()).token;
    e.target.reset();$('pair').open=false;say('配对成功，可以同步了。');await show();
  }catch{say('无法连接电脑，请检查 Wi-Fi 和电脑上的知枢。')}
};
$('sync').onclick=async()=>{
  if(!localStorage.phone){$('pair').open=true;return say('请先配对电脑。')}
  $('sync').disabled=true;
  try{
    const rows=await store('getAll');
    if(!rows.length)return say('没有需要同步的收藏。');
    let done=0,err='';
    for(const row of rows){
      say('正在同步 '+(done+1)+' / '+rows.length);
      const f=new FormData();
      for(let k of ['uid','note','tags'])f.set(k,row[k]);
      f.set('private',row.private?'1':'0');
      for(const img of row.files)f.append('images',new Blob([img.bytes],{type:img.type}),img.name);
      const r=await fetch('/upload',{method:'POST',headers:{'X-Phone':localStorage.phone},body:f});
      if(r.status===401){localStorage.removeItem('phone');$('pair').open=true;return say('配对已失效，请重新配对。')}
      if(!r.ok){err=(await r.json().catch(()=>({}))).error||'上传失败';continue}
      if((await r.json()).id){await store('delete',row.uid);done++}
    }
    say('已同步 '+done+' 条。'+(err?'其余内容已保留。'+err:''));
  }catch{say('电脑未连接，未同步的资料仍保存在手机上。')}
  finally{$('sync').disabled=false;show()}
};
$('pair').open=!localStorage.phone;
show().catch(()=>say('浏览器存储不可用，请退出无痕浏览。'));
(async()=>{
  try{
    await navigator.serviceWorker.register('/sw.js');
    await navigator.serviceWorker.ready;
    $('offline').textContent='✓ 可离线使用';
    navigator.storage?.persist?.().catch(()=>{});
  }catch{$('offline').textContent='离线未就绪，请联网重试'}
})();
