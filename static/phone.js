const $=id=>document.getElementById(id);
const android=navigator.userAgentData?.platform==='Android'||/Android/i.test(navigator.userAgent);
const platform=android?'android':'iphone';
let syncing=false,installPrompt;
function say(text,success=false){
  $('feedback').textContent=text;
  $('feedback').classList.toggle('success',success);
}
if(android){
  $('android').hidden=false;
  $('pairHelp').textContent='在电脑点「手机采集」，输入 8 位配对码。配对后可与 iPhone 同时使用。';
}
window.addEventListener('beforeinstallprompt',e=>{
  if(!android)return;
  e.preventDefault();
  installPrompt=e;$('install').hidden=false;
});
$('install').onclick=async()=>{
  const prompt=installPrompt;
  if(!prompt)return;
  $('install').hidden=true;installPrompt=null;
  await prompt.prompt();
};
window.addEventListener('appinstalled',()=>{$('install').hidden=true});
function renderRow(row){
  const el=document.createElement('article'),preview=document.createElement('div');
  preview.className='preview';
  preview.textContent=(row.shared?'分享 · ':row.private?'仅本地 · ':'')+
    row.note+(row.count?(row.note?' · ':'')+row.count+' 张图片':'');
  if(row.shared){
    const label=document.createElement('label'),toggle=document.createElement('input');
    label.className='local';toggle.type='checkbox';toggle.checked=row.private;
    toggle.onchange=async()=>{
      toggle.disabled=true;
      try{await phoneQueue.setPrivate(row.uid,toggle.checked)}
      catch{toggle.checked=!toggle.checked;say('未能保存隐私设置，请重试。')}
      finally{toggle.disabled=syncing}
    };
    label.append(toggle,'仅本地，排除 AI');preview.append(label);
  }
  el.append(preview);
  if(navigator.share){
    const copy=document.createElement('button');copy.textContent='备份';
    copy.onclick=async()=>{
      try{
        const entry=await phoneQueue.get(row.uid);
        if(!entry)return show();
        const files=entry.files.map(img=>new File([img.bytes],img.name,{type:img.type}));
        if(entry.note||entry.tags)files.unshift(new File([entry.note+'\n'+entry.tags],'知枢笔记.txt',{type:'text/plain'}));
        await navigator.share({files});
      }catch(e){if(e.name!=='AbortError')say('当前浏览器无法分享这组文件，请保留原始资料。')}
    };
    el.append(copy);
  }
  const del=document.createElement('button');del.textContent='移除';
  del.onclick=async()=>{
    if(confirm('确认从手机移除这条尚未同步的收藏？')){await phoneQueue.remove(row.uid);await show()}
  };
  el.append(del);
  return el;
}
async function show(){
  const rows=await phoneQueue.list();
  $('queue').replaceChildren(...rows.map(renderRow));$('count').textContent=rows.length;
  if(!rows.length)$('queue').innerHTML='<p>暂时没有待同步的收藏</p>';
  $('summary').textContent=localStorage.phone?'已配对 · 重新配对':'配对电脑';
  if(syncing)disableQueue(true);
}
function disableQueue(value){
  $('sync').disabled=value;
  $('queue').querySelectorAll('input,button').forEach(el=>el.disabled=value);
}
$('files').onchange=()=>{$('files').parentNode.firstChild.textContent=$('files').files.length?'已选 '+$('files').files.length+' 张':'＋ 添加图片'};
$('capture').onsubmit=async e=>{
  e.preventDefault();
  const f=e.target,btn=f.querySelector('button');btn.disabled=true;
  try{
    const result=await phoneQueue.save({note:f.note.value,tags:f.tags.value,private:f.elements.private.checked,files:Array.from($('files').files)});
    if(result!=='saved')return say(phoneQueue.errors[result]);
    f.reset();$('files').onchange();say('已存到这台手机，回家后点「同步到电脑」。',true);await show();
  }finally{btn.disabled=false}
};
$('pairform').onsubmit=async e=>{
  e.preventDefault();
  try{
    const form=new FormData(e.target);form.set('platform',platform);
    const r=await fetch('/pair',{method:'POST',body:form});
    if(!r.ok)return say('配对码无效或已过期，请在电脑重新生成。');
    localStorage.phone=(await r.json()).token;
    e.target.reset();$('pair').open=false;say('配对成功，可以同步了。',true);await show();
  }catch{say('无法连接电脑，请检查 Wi-Fi 和电脑上的知枢。')}
};
$('sync').onclick=async()=>{
  if(!localStorage.phone){$('pair').open=true;return say('请先配对电脑。')}
  syncing=true;disableQueue(true);
  try{
    const rows=await phoneQueue.list();
    if(!rows.length)return say('没有需要同步的收藏。');
    let done=0,err='',index=0;
    for(const {uid} of rows){
      const row=await phoneQueue.get(uid);
      if(!row)continue;
      say('正在同步 '+(++index)+' / '+rows.length);
      const f=new FormData();
      for(const k of ['uid','note','tags'])f.set(k,row[k]);
      f.set('private',row.private?'1':'0');
      for(const img of row.files)f.append('images',new Blob([img.bytes],{type:img.type}),img.name);
      const r=await fetch('/upload',{method:'POST',headers:{'X-Phone':localStorage.phone},body:f});
      if(r.status===401){localStorage.removeItem('phone');$('pair').open=true;return say('配对已失效，请重新配对。')}
      if(!r.ok){err=(await r.json().catch(()=>({}))).error||'上传失败';continue}
      if((await r.json()).id){await phoneQueue.remove(row.uid);done++}
    }
    say('已同步 '+done+' 条。'+(err?'其余内容已保留。'+err:''),!err);
  }catch{say('电脑未连接，未同步的资料仍保存在手机上。')}
  finally{syncing=false;disableQueue(false);await show()}
};
const shared=new URLSearchParams(location.search).get('shared');
if(shared){
  history.replaceState(null,'','/');
  if(shared==='saved'){
    say('分享已存到手机，默认仅本地。可在待同步列表调整。',true);
  }else{
    say('分享未保存。'+(phoneQueue.errors[shared]||phoneQueue.errors.invalid));
  }
}
$('pair').open=!localStorage.phone;
show().catch(()=>say('浏览器存储不可用，请退出无痕浏览。'));
document.addEventListener('visibilitychange',()=>{if(!document.hidden&&!syncing)show()});
(async()=>{
  try{
    await navigator.serviceWorker.register('/sw.js');
    await navigator.serviceWorker.ready;
    $('offline').textContent='✓ 可离线使用';
    navigator.storage?.persist?.().catch(()=>{});
  }catch{$('offline').textContent='离线未就绪，请联网重试'}
})();
