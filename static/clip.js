const needsClip=x=>x.url&&!x.article&&!x.skip_clip&&x.state!=='处理中';
const clipState=x=>x.skip_clip?x.state.split(' · ').filter(s=>s!=='未取得网页正文').join(' · '):x.state;
function helperGuide(){
 modal('安装知枢浏览器助手',`<h3>1　打开扩展管理页面</h3>
 <p>在电脑浏览器地址栏输入，Chrome 用 <b>chrome://extensions</b>，Edge 用 <b>edge://extensions</b>。</p>
 <hr><h3>2　加载助手</h3><p>打开「开发者模式」，点击「加载已解压的扩展程序」，选择知枢项目里的 <b>extension</b> 文件夹。将知枢固定到工具栏。</p>
 <hr><h3>3　打开原文，点击知枢图标</h3><p>先展开回答或选中想收下的文字。助手会在新标签页预览内容，核对后保存。同一条链接会匹配原收藏。</p>
 <p>助手只在点击时读取当前网页，提取文字和网址，不读取登录凭据。请仅保存有权使用的内容。</p>`);
}
function clipForm(item,clip={},matches=[]){
 const existing=Boolean(item),url=clip.url||item.url;
 const choices=matches.length>1;
 const initial=clip.text||'';
 modal(existing?'补全网页正文':'收藏网页',`<form id="clipForm">
 <input type="hidden" name="url" value="${esc(url)}">
 <a class="clipUrl" target="_blank" rel="noopener noreferrer" href="${esc(url)}">${esc(url)} ↗</a>
 ${choices?`<label for="clipTarget">匹配到多条收藏，请选择要补全的一条</label>
 <select name="id" id="clipTarget" required><option value="">请选择</option>${matches.map(x=>`<option value="${x.id}">#${x.id} · ${date(x.created)} · ${esc(x.title)}</option>`).join('')}</select>`:
 `<input type="hidden" name="id" value="${item?.id||''}">`}
 <p class="hint" id="clipHint"></p>
 <label for="clipTitle">标题</label><input id="clipTitle" name="title" maxlength="160">
 <label for="clipText">正文或选段</label>
 <textarea id="clipText" name="article" rows="9" maxlength="60000" required placeholder="粘贴正文，或从下方选择截图识别文字…"></textarea>
 <div class="clipActions"><input type="file" id="clipFiles" accept="image/*" multiple hidden>
 <button type="button" class="ghost" id="readImages">识别截图</button>
 <button type="button" class="ghost" id="useOldOCR" hidden>插入已有图片文字</button>
 <small id="clipLength"></small></div>
 <p id="clipStatus" role="status">也可粘贴或拖入截图。本机识别后只追加文字，不保存新图片。</p>
 ${existing?'':'<div class="toggles"><label><input name="private" type="checkbox" checked> 仅本地，不用于 AI 问答和回顾</label></div>'}
 <div class="row"><button type="button" data-act="close">取消</button><button class="primary">${existing?'补全原收藏':'保存到知识库'}</button></div></form>`);
 const form=$('clipForm'),area=$('clipText'),title=$('clipTitle'),ocr=$('useOldOCR'),status=$('clipStatus');
 const save=form.querySelector('.primary'),read=$('readImages'),files=$('clipFiles');
 const length=()=>{$('clipLength').textContent=area.value.length+' / 60000';area.setCustomValidity(area.value.length>60000?'请精简至 60000 字以内。':'')};
 area.value=initial;area.oninput=length;length();
 const describe=x=>{
   title.value=x&&!x.auto_title?x.title:clip.title||x?.title||'';
   title.readOnly=!!x&&!x.auto_title;
   $('clipHint').textContent=[clip.warning,x?
    '补到《'+x.title+'》，保留笔记、标签和'+(x.private?'「仅本地」设置。':'原有 AI 使用权限。'):
    choices?'选择原收藏后确认隐私设置。':'请核对网址、标题和正文，再保存为新收藏。'].filter(Boolean).join(' ');
   ocr.hidden=!x?.ocr;
   ocr.onclick=()=>append(x.ocr);
 };
 describe(choices?null:item);
 if(choices)$('clipTarget').onchange=e=>describe(matches.find(x=>x.id==e.target.value));
 function append(text){
   area.value+=(area.value?'\n\n':'')+text;length();
   area.scrollTop=area.scrollHeight;
   status.textContent='已追加图片文字，请检查顺序和识别结果。';
 }
 read.onclick=()=>files.click();
 files.onchange=async()=>{
   if(!files.files.length||read.disabled)return;
   const body=new FormData();
   for(const file of files.files)body.append('images',file);
   read.disabled=save.disabled=true;status.textContent='正在本机识别…';
   try{append((await api('clip/ocr',body)).text)}
   catch(err){status.textContent=err.message}
   finally{read.disabled=save.disabled=false;files.value=''}
 };
 if(!initial)area.focus()
}
async function previewClip(clip){
 const body=new FormData();body.set('url',clip.url);
 const {ids}=await api('clip/match',body);
 await refresh();
 const rows=data.items.filter(x=>ids.includes(x.id));
 const available=rows.filter(x=>!x.article&&x.state!=='处理中');
 if(rows.length&&!available.length){
   modal('已收藏此网页',`<p>已有正文或仍在处理中，未重复保存。</p>`+rows.map(x=>
     `<p><a data-item="${x.id}">${esc(x.title)} ↗</a></p>`).join(''));
   return;
 }
 clipForm(available[0],clip,available);
}
if(location.hash==='#clip'){
 // A one-time handoff from the extension's isolated world. Only the preview opens.
 window.addEventListener('zhishu-clip',event=>{
   history.replaceState(null,'','/');
   previewClip(JSON.parse(event.detail)).catch(err=>toast(err.message));
 },{once:true});
 document.documentElement.dataset.clipReady='1';
}
