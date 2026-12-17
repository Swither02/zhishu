// Conversation stays in this tab. Each request re-checks visibility on the server.
let conversation=[],focusIds=[],priorQuestion='',working=false;
const askForm=$('askForm'),questionBox=$('question');
function updateConsult(){
 const usable=data.items.filter(x=>!x.private).length;
 $('askHint').textContent=usable+' 条可用于 AI 问答';
 const scope=$('scope');
 scope.hidden=!focusIds.length;
 if(focusIds.length){
   const names=focusIds.map(id=>data.items.find(x=>x.id===id)?.title||'已移除');
   scope.innerHTML=`<span>${priorQuestion?'追问 · 将附上前一个问题':'限定范围'}　${esc(names.join('、'))}</span><button type="button" id="unselect">取消限定</button>`;
   $('unselect').onclick=()=>{focusIds=[];priorQuestion='';updateConsult()};
 }
 if(!working&&!conversation.length){
  $('results').innerHTML=data.items.length?`<section class="ask-tips"><h3>从一条收藏开始</h3><p>点标题，把提问范围限定到这条收藏。</p>
    ${data.items.filter(x=>!x.private).slice(0,3).map(x=>`<button data-consult="${x.id}"><span>${esc(x.title)}</span> ↗</button>`).join('')||'<p>全部收藏均设为仅本地，可以使用本地查找。</p>'}</section>`:
    `<div class="ask-tips"><h3>先存一份值得回看的资料</h3><p>比如写下你解决过的故障。以后即使记不住原词，也可以用自己的话找回来。</p>${btn('添加收藏','add')}</div>`;
 }
}
function resetAsk(){
 if(working)return;
 focusIds=[];priorQuestion='';conversation=[];questionBox.value='';
 $('askStatus').textContent='';updateConsult();questionBox.focus();
}
function setFocus(ids,previous='',question=''){
 focusIds=ids;priorQuestion=previous;questionBox.value=question;
 updateConsult();questionBox.focus();askForm.scrollIntoView({block:'center'});
}
function answerHtml(answer,hits){
 return esc(answer).replace(/\[(\d{1,10})\]/g,(all,id)=>{
   const source=hits.find(h=>h.id===Number(id));
   return source?`<button class="cite" title="${esc(source.title)}" data-item="${source.id}">${all}</button>`:all;
 });
}
function turnHtml(turn,idx){
 const {question,hits,answer,error,mode,semantic}=turn;
 const canSelect=hits.some(h=>!h.private);
 const local=mode==='search';
 return `<section class="turn" data-turn="${idx}">
 <div class="between"><h3>${esc(question)}</h3><small>${local?'本地查找':'AI 问答'}</small></div>
 ${error?`<p class="error">${esc(error)} 可先阅读下面的本地摘录。</p>`:''}
 ${answer?`<div class="response">${answerHtml(answer,hits)}</div>`:''}
 ${hits.length?`<div class="between source-head"><strong>${local?'匹配收藏':'参考资料'} · ${hits.length}</strong><small>${semantic?'本地语义检索':'模型未就绪，使用关键词匹配'}</small></div>
 ${hits.map(h=>`<div class="excerpt">
 <div class="source-title">${h.private?'<small>仅本地</small>':`<input type="checkbox" aria-label="选择收藏 ${h.id}" value="${h.id}">`}
 <button data-item="${h.id}">[${h.id}] ${esc(h.title)}</button><small>${esc(h.source)} · ${date(h.created).slice(0,10)}</small></div>
 ${h.excerpts.map(ex=>`<p><span>${esc(ex.field)}</span>${esc(ex.text)}</p>`).join('')}
 </div>`).join('')}
 ${canSelect?`<div class="source-actions"><small>勾选最多 6 条，限定 AI 可参考的资料</small>
 <button class="ghost" data-follow="${idx}">${local?'用所选资料回答':'继续追问'}</button></div>`:''}`:
 `<p class="no-hits">没有找到${local?'相关':'可供 AI 使用的相关'}资料，未调用外部模型。试试换个说法，或给收藏补充文字。</p>`}
 </section>`;
}
async function runQuery(mode){
 if(working)return;
 const question=questionBox.value.trim();
 if(!question){questionBox.focus();return}
 if(!data.items.length){$('askStatus').textContent='还没有收藏，请先添加资料。';return}
 const payload=new FormData();
 payload.set('question',question);
 if(priorQuestion)payload.set('previous',priorQuestion);
 for(const id of focusIds)payload.append('id',id);
 working=true;
 const busy=$('askStatus');
 busy.textContent=mode==='search'?'正在电脑上查找相关资料…':'正在检索收藏并核对来源，请稍候…';
 askForm.querySelectorAll('button,textarea').forEach(b=>b.disabled=true);
 try{
   const result=await api('knowledge/'+mode,payload);
   conversation.unshift({...result,mode,question});
   conversation.length=Math.min(conversation.length,8);
   $('results').innerHTML=conversation.map(turnHtml).join('');
   busy.textContent='';
   if(!result.error&&result.hits.length){questionBox.value='';focusIds=[];priorQuestion=''}
   updateConsult();
 }catch(err){busy.textContent=err.message}
 finally{
   working=false;
   askForm.querySelectorAll('button,textarea').forEach(b=>b.disabled=false);
 }
}
askForm.onsubmit=e=>{e.preventDefault();runQuery(e.submitter?.value||'search')};
questionBox.onkeydown=e=>{
 if(e.key==='Enter'&&(e.ctrlKey||e.metaKey)&&!e.isComposing){e.preventDefault();runQuery('search')}
};
$('newAsk').onclick=resetAsk;
document.addEventListener('click',e=>{
 const button=e.target.closest('button');
 if(!button||working)return;
 if(button.dataset.consult){
   $('modal').close();reset();view='ask';render();
   setFocus([Number(button.dataset.consult)]);
 }
 if(button.dataset.follow!==undefined){
   const turn=conversation[Number(button.dataset.follow)];
   const ids=[...button.closest('.turn').querySelectorAll('input:checked')].map(b=>Number(b.value));
   if(ids.length>6)return toast('最多选择 6 条收藏。');
   if(turn.mode==='search'){
     if(!ids.length)return toast('请先勾选要给 AI 参考的收藏。');
     setFocus(ids,'',turn.question);runQuery('ask');
   }else{
     setFocus(ids.length?ids:turn.hits.map(h=>h.id),turn.question);
   }
 }
});
