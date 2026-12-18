const $=id=>document.getElementById(id),icons={
 clip:'M14 2H5a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2V9ZM14 2v7h7M8 15h8m-4-4v8',
 chat:'M5 3h14a3 3 0 013 3v9a3 3 0 01-3 3H10l-6 4v-4a3 3 0 01-2-3V6a3 3 0 013-3ZM7 9h10M7 13h6',
 shelf:'M3 4h4v16H3z M10 4h3v16h-3z M16 5l3-1 4 15-3 1z',
 star:'M12 2l3 6.5 7 1-5 5 1.2 7-6.2-3.4-6.2 3.4L7 14.5l-5-5 7-1Z',
 spark:'M9 4c0 6-2 9-7 9 5 0 7 3 7 9 0-6 3-9 8-9-5 0-8-3-8-9ZM18 2v7m-3.5-3.5h7M19 17v4m-2-2h4',
 phone:'M7 2h10a2 2 0 012 2v16a2 2 0 01-2 2H7a2 2 0 01-2-2V4a2 2 0 012-2ZM11 18.5h2',
 settings:'M10 3h4l.6 2.4 2 .9 2.3-1.1 2 3.5-1.8 1.7v3l1.8 1.8-2 3.5-2.3-1-2 .9L14 21h-4l-.6-2.4-2-.9-2.3 1-2-3.5 1.8-1.8v-3L3.1 8.7l2-3.5 2.3 1.1 2-.9zM15 12a3 3 0 11-6 0 3 3 0 016 0Z',
 search:'M18 10.5a7.5 7.5 0 11-15 0 7.5 7.5 0 0115 0ZM16 16l5 5',
 plus:'M5 12h14M12 5v14', close:'M5 5l14 14M19 5 5 19',sort:'M3 6h12M3 12h8M3 18h5M18 6v14m-3-3 3 3 3-3',
 qr:'M3 3h6v6H3zM15 3h6v6h-6zM3 15h6v6H3zM14 14h2v3h-2zM21 14v3M14 21h3m4 0h-.5'
};
const icon=n=>`<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round"><path d="${icons[n]}"/></svg>`;
const esc=v=>String(v??'').replace(/[&<>"']/g,a=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[a]));
const date=s=>s.slice(0,16).replace('T',' ').replaceAll('-','/');
function paint(){document.querySelectorAll('i[data-icon]').forEach(i=>i.innerHTML=icon(i.dataset.icon))}
let data,view='all',kind='',tag='',reverse=false,days='7',timer,photos=[];
function toast(s){
  if($('modal').open){
    let el=$('dialogError')||document.createElement('p');el.id='dialogError';el.className='error';el.textContent=s;$('dialogBody').append(el);return;
  }
  $('toast').textContent=s;$('toast').className='show';clearTimeout(timer);timer=setTimeout(()=>$('toast').className='',3300);
}
async function api(path,body){
  const r=await fetch('/api/'+path,body?{method:'POST',body,headers:{'X-Shiye':'1'}}:{});
  const res=await r.json().catch(()=>({}));
  if(!r.ok)throw Error(res.error||'请求失败，请检查本地服务。');
  return res;
}
async function refresh(){
  const result=await api('data');
  if(JSON.stringify(result)!==JSON.stringify(data)){
    const phoneChanged=JSON.stringify({...data?.phone,last_contact:null})!==JSON.stringify({...result.phone,last_contact:null});
    data=result;render();
    if(phoneChanged&&$('modal').open&&$('dialogBody').querySelector('.platforms'))phone(data.phone);
    if($('contact'))$('contact').textContent=data.phone.last_contact||'等待手机连接';
  }
}
function modal(title,body){
  $('dialogTitle').textContent=title;$('dialogBody').innerHTML=body;
  if(!$('modal').open)$('modal').showModal();
  $('modal').scrollTop=0;paint()
}
const btn=(name,act,cls='ghost')=>`<button class="${cls}" data-act="${act}">${name}</button>`;
function empty(title,desc,action=''){
 return `<div class="empty"><img src="/static/art.svg" alt=""><h2>${title}</h2><p>${desc}</p>${action}</div>`;
}
function cadence(){
 const s=data.settings;
 return s.cadence==='off'?'自动回顾已关闭':(s.cadence==='weekly'?'每周日':'每天')+' '+String(s.hour).padStart(2,'0')+':00 自动回顾';
}
function tagsOf(x){return [...new Set([...x.tags.split(' '),x.topic].filter(Boolean))]}
function render(){
 const q=$('query').value.trim().toLowerCase(),lib=$('library');
 $('total').textContent=data.items.length;$('stars').textContent=data.items.filter(x=>x.star).length;
 $('pendingCount').textContent=data.items.filter(needsClip).length;
 $('clipGuide').hidden=view!=='pending';
 $('heading').textContent=tag?'# '+tag:({all:'全部收藏',star:'星标收藏',pending:'待补全',report:'AI 回顾',ask:'知识问答'})[view];
 const tags=[...new Set(data.items.flatMap(tagsOf))];
 $('tags').innerHTML=tags.map(t=>`<button data-tag="${esc(t)}" class="${tag===t?'current':''}">#　${esc(t)}</button>`).join('')||'<p>还没有标签</p>';
 document.querySelectorAll('[data-view]').forEach(b=>b.classList.toggle('current',view===b.dataset.view&&!tag));
 $('filters').classList.toggle('hidden',['report','ask','pending'].includes(view));
 $('consult').hidden=view!=='ask';
 lib.hidden=view==='ask';
 if(view==='ask'){
   lib.replaceChildren();
   $('amount').textContent=data.items.length+' 条收藏';
   updateConsult();
   return;
 }
 if(view==='report'){
  const list=data.reports.filter(r=>r.body.toLowerCase().includes(q));
  $('amount').textContent=list.length+' 篇';
  lib.innerHTML=`<div class="intro"><div><h3>${cadence()}</h3><p>${esc(data.model||'未连接模型')} · <a data-act="settings">设置频率</a></p></div>
  <div class="flex"><select id="days" aria-label="回顾时间范围">${[1,7,30].map(n=>`<option value="${n}" ${days==n?'selected':''}>近 ${n} 天</option>`).join('')}</select>
  <button class="primary" data-act="generate" ${data.ai.busy?'disabled':''}>${data.ai.busy?'正在生成…':'立即生成'}</button></div>
  <p>生成时会将标题、标签、笔记、网页正文及图片识别文字发送给 DeepSeek，可能产生费用。每条最多取前 1 万字。</p></div>
  <p class="error">${esc(data.ai.error)}</p>`+
  (list.map(r=>`<div class="sheet" data-report="${r.id}"><small>${date(r.created)} · ${r.refs.split(',').length} 条收藏</small><h3>${reportName(r)}</h3><p>${esc(r.body)}</p></div>`).join('')||
    empty(q?'没有匹配的回顾':'还没有回顾','选择时间范围，点击「立即生成」即可整理这段时间的收藏。'));
  return;
 }
 const list=data.items.filter(x=>(!tag||tagsOf(x).includes(tag))&&(view!=='star'||x.star)&&(view!=='pending'||needsClip(x))&&(!kind||kind===x.kind)&&
   [x.title,x.note,x.url,x.source,x.article,x.ocr,x.tags,x.topic].some(v=>(v||'').toLowerCase().includes(q)));
 $('amount').textContent=list.length+' 条';
 document.querySelectorAll('[data-kind]').forEach(b=>b.classList.toggle('chosen',b.dataset.kind===kind));
 $('sort').lastElementChild.textContent=reverse?'最早添加':'最新添加';
 if(reverse)list.reverse();
 if(!list.length){
   if(q||tag||kind)lib.innerHTML=empty('没有匹配的收藏','试试其他关键词或筛选条件。',btn('清空筛选','clear'));
   else if(view==='star')lib.innerHTML=empty('还没有星标收藏','点击收藏右上角的星星，方便以后查找。');
   else if(view==='pending')lib.innerHTML=empty('没有待补全的链接','没有取得正文的网页会显示在这里。');
   else lib.innerHTML=empty('收下第一份灵感','保存知乎回答、公众号文章、图片和随手笔记。',`<div class="flex">${btn('<i data-icon="plus"></i>添加收藏','add','primary')}${btn('<i data-icon="qr"></i>手机采集','phone')}</div>`);
 }else lib.innerHTML='<div class="grid">'+list.map(x=>`<article class="card" tabindex="0" data-item="${x.id}">
 <div class="between"><span>${esc(x.source)}</span><button data-star="${x.id}" class="${x.star?'gold':''}" aria-label="切换星标"><i data-icon="star"></i></button></div>
 ${x.images?`<img loading="lazy" src="/photo/${x.id}/0" alt="">`:''}
 <h3>${esc(x.title)}</h3><p>${esc((x.note!==x.title&&x.note||x.article||x.ocr||x.url).slice(0,190))}</p>
 <div class="foot">${date(x.created).slice(0,10)} ${x.phone?' · 手机':''} ${x.private?' · 仅本地':''} ${needsClip(x)?'<span class="pendingLabel">待补全</span>':esc(clipState(x))} ${tagsOf(x).map(t=>`<span class="pill"># ${esc(t)}</span>`).join('')}</div>
 ${view==='pending'?`<div class="clipActions"><a target="_blank" rel="noopener noreferrer" href="${esc(x.url)}">打开原文 ↗</a><button class="ghost" data-fill="${x.id}">补全正文</button></div>`:''}
 </article>`).join('')+'</div>';
 paint()
}
const reportName=r=>({weekly:'每周回顾',daily:'每日回顾'})[r.mode]||'近 '+r.mode+' 天的回顾';
function openReport(r){
 modal(reportName(r),`<p>${date(r.created)}</p><div class="detail">${esc(r.body)}</div><hr><h3>相关收藏</h3>`+
 r.refs.split(',').map(id=>{let x=data.items.find(v=>v.id==id);return `<p>[${id}] ${x?`<a data-item="${id}">${esc(x.title)}</a>`:'已移除'}</p>`}).join(''))
}
function detail(x){
 modal(x.title,`<p>${date(x.created)} · ${esc(x.source)}　${x.url?`<a target="_blank" rel="noopener noreferrer" href="${esc(x.url)}">打开原文 ↗</a>`:''}</p>
 <p>${esc(x.tags)} ${x.topic?' · 自动分类 '+esc(x.topic):''} ${x.private?' · 仅本地':''}</p>${clipState(x)?`<p class="error">${esc(clipState(x))}</p>`:''}
 ${needsClip(x)?`<div class="clipActions"><button class="ghost" data-fill="${x.id}">补全正文</button><button data-skip="${x.id}">无需补全</button></div>`:x.skip_clip?`<button data-skip="${x.id}">移回待补全</button>`:''}
 ${x.private?'':`<button class="ask-single" data-consult="${x.id}">针对这条收藏提问 ↗</button>`}
 <div class="detail">${esc(x.note)}</div>${Array.from({length:x.images},(_,i)=>`<a href="/photo/${x.id}/${i}" target="_blank"><img class="full" src="/photo/${x.id}/${i}" alt="收藏图片"></a>`).join('')}
 ${x.ocr?`<h3>图片识别文字</h3><div class="detail">${esc(x.ocr)}</div>`:''}
 ${x.article?`<h3>网页正文</h3><div class="detail">${esc(x.article)}</div>`:''}
 <div class="between"><button class="danger" data-delete="${x.id}">删除收藏</button><button class="primary" data-edit="${x.id}">编辑笔记</button></div>`)
}
function form(x={}){
 photos=[];
 modal(x.id?'编辑笔记':'添加收藏',`<form id="save" data-id="${x.id||''}">
 <label>标题</label><input maxlength="160" name="title" placeholder="${x.id?'填写标题':'选填，留空时自动命名'}" value="${esc(x.title)}">
 <label>笔记或摘录</label><textarea name="note" rows="5" maxlength="60000" placeholder="${x.id?'添加摘录或想法':'粘贴分享文字、网页链接，或写下想法…'}">${esc(x.note)}</textarea>
 ${x.id?'':'<label class="addfile"><span id="filenames">＋ 选择图片，或在这里粘贴、拖入图片</span><input type="file" id="files" accept="image/*" multiple hidden></label><p>最多 6 张，共 31 MB。知乎、公众号会尝试提取公开正文。</p>'}
 <label>标签</label><input name="tags" maxlength="160" value="${esc(x.tags??tag)}" placeholder="多个标签用空格分隔">
 <div class="toggles"><label><input type="checkbox" name="auto_tag" ${x.auto_tag===0?'':'checked'}> 本地自动分类${x.topic?' · '+esc(x.topic):''}</label>
 <label><input type="checkbox" name="private" ${x.private?'checked':''}> 仅本地，不用于 AI 问答和回顾</label></div>
 <div class="row"><button type="button" data-act="close">取消</button><button class="primary">保存</button></div></form>`);
 if(!x.id){$('files').onchange=e=>attach([...e.target.files]);$('save').note.focus()}
}
function attach(files){
 if(!$('modal').open)form();
 if($('clipForm')){
   const transfer=new DataTransfer();
   for(const file of files)transfer.items.add(file);
   $('clipFiles').files=transfer.files;$('clipFiles').dispatchEvent(new Event('change'));return;
 }
 if(!$('files'))return;
 photos=files;$('filenames').textContent=photos.map(p=>p.name).join(' · ')||'＋ 选择图片';
}
function settings(){
 const s=data.settings;
 modal('偏好设置',`<h3>自动回顾</h3><p>${cadence()}。按电脑本地时间运行，错过后在下次启动时补做。只汇总新增收藏，首次包含已有收藏。</p>
 <form id="schedule"><label>生成频率与时间</label><div class="flex"><select name="cadence">
 <option value="off">关闭</option><option value="daily">每天</option><option value="weekly">每周日</option></select>
 <select name="hour">${Array.from({length:24},(_,i)=>`<option value="${i}">${String(i).padStart(2,'0')}:00</option>`).join('')}</select></div>
 <label>AI 接口 · ${esc(data.model||'未连接')}</label><p>启用后会将收藏文字和图片识别结果发送到 DeepSeek，可能产生接口费用。原图保留在本机。</p>
 <div class="row"><button class="primary">保存设置</button></div></form>
 <hr>${btn('安装浏览器助手','helper')}
 <hr><h3>本地数据</h3><p>资料存储在本机 data 文件夹。<a href="/api/backup">下载数据库备份</a></p>
 <hr><div class="between"><p>退出后，手机同步与定时回顾将暂停。</p>${btn('退出知枢','exit','danger')}</div>`);
 $('schedule').cadence.value=s.cadence;$('schedule').hour.value=s.hour
}
let phoneOS='iphone',useIP=null;
function phone(p){
 const direct=p.backup&&(useIP??!p.paired);
 const android=phoneOS==='android',name=android?'安卓':'iPhone',paired=p.devices?.includes(phoneOS);
 const verify=android?'扫码检测，按需下载证书。在设置搜索「安装证书」，选「CA 证书」。先核对下方指纹，无法核对时用 USB 从电脑复制 data/phone.cer。':
   '扫码检测，未信任时下载证书。在「设置 → 已下载描述文件」核对指纹后安装。再到「通用 → 关于本机 → 证书信任设置」信任 '+esc(p.issuer||'Zhishu Offline')+'。';
 const install=android?'扫码用 Chrome 打开，点菜单 → 添加到主屏幕 → 安装。从图标打开，等到显示「可离线使用」。':
   '扫码用 Safari 打开，点分享 → 添加到主屏幕。从图标打开，等到显示「可离线使用」。';
 modal('手机采集',`<div class="tabs platforms" aria-label="手机系统">${['iphone','android'].map(os=>
   `<button data-platform="${os}" aria-pressed="${os===phoneOS}" class="${os===phoneOS?'chosen':''}">${os==='iphone'?'iPhone':'安卓'}${p.devices?.includes(os)?' · 已配对':''}</button>`).join('')}</div>
 <p>${p.active?'局域网接收已开启 · '+p.ip:'手机和电脑先连接同一可信 Wi-Fi。开启后仅允许配对的手机上传，手机无法浏览电脑资料。'}</p><p class="error">${esc(p.error)}</p>`+
 (!p.active?`<div class="row">${btn('开启局域网接收','on','primary')}</div>`:
 `<p>${paired?name+' 已配对。重新配对只会替换同系统的设备。':'可同时连接一台安卓和一台 iPhone，每台手机使用独立配对码。'}</p>
 <p>手机连接检测　http://${p.ip}:8744/</p><small id="contact">${esc(p.last_contact||'等待手机连接')}</small>
 ${p.code?`<div class="pairgrid"><img src="/api/qr/cert" alt="连接检测和证书二维码"><div><h3>1　检测连接与证书</h3>
 <p>${verify}</p></div></div>
 <details><summary>核对 SHA-256 指纹 · 有效至 ${p.expires}</summary><small>${p.fingerprint}</small></details>
 <div class="pairgrid"><img id="siteQR" src="/api/qr/${direct?'ip':'site'}" alt="手机采集二维码"><div><h3>2　${android?'安装知枢':'添加到主屏幕'}</h3>
 <p>${install}</p><small id="addr">https://${direct?p.ip:p.name}:8743/</small>
 ${p.backup?`<p><a data-act="backupQR">${direct?'切换到本地域名':'切换到 IP 地址'}</a></p>`:''}</div></div>
 <h3>3　从主屏幕打开，输入配对码</h3><div class="code">${p.code}</div><p>10 分钟内有效，仅限一次。${android?'安装后试试「分享 → 知枢」。若只有快捷方式，请粘贴链接或手动选图。':'外出时先存到手机。'}回家后在手机点「同步到电脑」。</p>`:''}
 <div class="row phone-actions">${btn('关闭接收','off','danger')}${paired?btn('解除'+name+'配对','forget-'+phoneOS):''}${btn(p.code?'刷新配对码':'显示配对步骤','pair','primary')}</div>`))
}
function reset(){tag='';kind='';$('query').value=''}
document.addEventListener('click',async e=>{
 const target=e.target.closest('button,a,[data-item],[data-report]');if(!target)return;
 const d=target.dataset,a=d.act,find=id=>data.items.find(x=>x.id==id);
 try{
  if(d.view){reset();view=d.view;render()}
  if(d.tag){reset();view='all';tag=d.tag;render()}
  if('kind'in d){kind=d.kind;render()}
  if(d.star){await api('items/'+d.star+'/star',{});await refresh()}
  if(d.item){const item=find(d.item);if(item)detail(item);else toast('这条收藏已移除。')}
  if(d.edit)form(find(d.edit));
  if(a==='helper')helperGuide();
  if(d.fill)clipForm(find(d.fill));
  if(d.skip){
    await api('items/'+d.skip+(find(d.skip).skip_clip?'/restore':'/skip'),{});
    $('modal').close();await refresh();toast('已更新补全状态');
  }
  if(d.delete&&confirm('删除这条收藏和附图？已有的回顾会保留。')){await api('items/'+d.delete+'/delete',{});$('modal').close();await refresh()}
  if(d.report)openReport(data.reports.find(x=>x.id==d.report));
  if(a==='add')form();
  if(a==='close')$('modal').close();
  if(a==='clear'){reset();render()}
  if(a==='sort'){reverse=!reverse;render()}
  if(a==='settings')settings();
  if(a==='exit'&&confirm('退出本机服务？下次双击「启动知枢」即可重新打开。')){
    await api('exit',{});$('modal').close();document.body.innerHTML='<div class="empty"><h2>知枢已退出</h2><p>可以关闭此页面了。下次双击「启动知枢」重新打开。</p></div>';
  }
  if(a==='phone')phone(data.phone);
  if(d.platform){phoneOS=d.platform;phone(data.phone)}
  if(a==='backupQR'){useIP=!$('siteQR').src.endsWith('/ip');phone(data.phone)}
  if(['on','off','pair','forget-android','forget-iphone'].includes(a)){
    if(a.startsWith('forget-')&&!confirm('解除该手机的上传权限？手机中未同步的内容会保留。'))return;
    target.disabled=true;
    try{phone(await api('phone/'+a,{}));await refresh()}finally{target.disabled=false}
  }
  if(a==='generate'){await api('report/'+days,{});await refresh()}
 }catch(err){toast(err.message)}
});
document.addEventListener('submit',async e=>{
 if(e.target.id==='askForm')return;
 e.preventDefault();const f=e.target,body=new FormData(f),btn=f.querySelector('.primary');btn.disabled=true;
 try{
  if(f===$('clipForm')){
   body.set('private',f.elements.private?.checked?'1':'0');
   const result=await api('clip/save',body);
   await refresh();reset();view='all';render();
   detail(data.items.find(x=>x.id===result.id));return;
  }else if(f.id==='save'){
   for(const key of ['private','auto_tag'])body.set(key,f.elements[key].checked?'1':'0');
   if(!f.dataset.id)for(const p of photos)body.append('images',p);
   await api(f.dataset.id?'items/'+f.dataset.id+'/edit':'items',body);
   if(!f.dataset.id){reset();view='all';reverse=false}
  }else await api('schedule',body);
  $('modal').close();await refresh();toast(f.id==='save'?'已保存到知识库':'设置已保存');
 }catch(err){toast(err.message)}finally{btn.disabled=false}
});
$('query').oninput=()=>{if(view==='ask')view='all';if(data)render()};
document.addEventListener('change',e=>{if(e.target.id==='days')days=e.target.value});
document.addEventListener('keydown',e=>{
 if(e.key==='/'&&!$('modal').open&&!e.target.matches('textarea,input')){e.preventDefault();$('query').focus()}
 if(e.key==='Enter'&&e.target.matches('article'))e.target.click()
});
document.addEventListener('paste',e=>{if(e.clipboardData.files.length){e.preventDefault();attach([...e.clipboardData.files])}});
document.addEventListener('dragover',e=>e.preventDefault());
document.addEventListener('drop',e=>{e.preventDefault();if(e.dataTransfer.files.length)attach([...e.dataTransfer.files])});
document.addEventListener('DOMContentLoaded',()=>{
 if(location.hash==='#pending')view='pending';
 paint();refresh().catch(()=>toast('无法连接本地知识库'));
});
window.addEventListener('hashchange',()=>{
 if(location.hash==='#pending'&&data){reset();view='pending';render()}
});
setInterval(()=>{if(!document.hidden&&$('library'))refresh().catch(()=>{})},4000);
