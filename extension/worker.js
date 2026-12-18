const DESK='http://127.0.0.1:8765/#clip';

// Runs in an isolated world only on the tab chosen by the user.
function readPage(){
  const url=location.href;
  const selected=window.getSelection()?.toString().trim();
  const visible=node=>node?.getClientRects().length && getComputedStyle(node).visibility==='visible';
  const first=selector=>[...document.querySelectorAll(selector)].find(visible);
  let title=first('#activity-name, h1')?.innerText.trim()||document.title;
  let text=selected,warning=selected?'只收录了选中的文字。':'';
  if(!text){
    let body;
    if(['www.zhihu.com','zhihu.com'].includes(location.hostname)){
      const id=location.pathname.match(/\/answer\/(\d+)\/?$/)?.[1];
      const answers=[...document.querySelectorAll('.AnswerItem')].filter(visible);
      const answer=id&&answers.find(node=>{
        return node.dataset.answerId===id||
          [...node.querySelectorAll('meta[itemprop="url"]')].some(meta=>
            meta.content.split(/[?#]/)[0].replace(/\/$/,'').endsWith('/answer/'+id));
      });
      if(answer)body=answer.querySelector('.RichContent-inner, .RichText');
      if(!body)warning='未能确定对应回答。请回到原文选中文字再点助手，或直接粘贴。';
      else if(answer?.querySelector('.RichContent.is-collapsed, .ContentItem-more')||
              body.closest('.is-collapsed'))warning='回答可能尚未展开，请核对文字是否完整。';
    }else if(location.hostname==='mp.weixin.qq.com'){
      body=first('#js_content');
    }else{
      body=first('.Post-RichTextContainer')||first('article')||first('main, [role="main"]');
    }
    text=visible(body)?body.innerText.trim():'';
    if(!text&&!warning)warning='没有识别到正文，请选中文字再点助手或手动粘贴。';
  }
  if(text.length>60000){
    warning+=' 内容较长，预览只保留前 60000 字。';
    text=text.slice(0,60000);
  }
  return {url,title:title.slice(0,160),text,warning};
}

async function sendToDesk(clip){
  const tab=await chrome.tabs.create({url:DESK});
  await new Promise((resolve,reject)=>{
    function finish(ok){
      clearTimeout(timer);
      chrome.tabs.onUpdated.removeListener(updated);
      if(ok)resolve();
      else reject(Error('请先启动知枢，再回到原文重试'));
    }
    function updated(id,change){
      if(id===tab.id&&change.status==='complete')finish(true);
    }
    const timer=setTimeout(()=>finish(false),12000);
    chrome.tabs.onUpdated.addListener(updated);
    chrome.tabs.get(tab.id).then(t=>{
      if(t.status==='complete'&&t.url===DESK)finish(true);
    }).catch(()=>finish(false));
  });
  const [sent]=await chrome.scripting.executeScript({
    target:{tabId:tab.id},args:[DESK,clip],
    func:(desk,content)=>{
      if(location.href!==desk||document.documentElement.dataset.clipReady!=='1')return false;
      window.dispatchEvent(new CustomEvent('zhishu-clip',{detail:JSON.stringify(content)}));
      return true;
    }
  });
  if(!sent.result)throw Error('请更新并重启电脑上的知枢');
}

async function capture(tab){
  if(!/^https?:\/\//.test(tab.url||'')||['127.0.0.1','localhost','[::1]'].includes(new URL(tab.url).hostname)){
    throw Error('请在普通网页上点击知枢');
  }
  const [page]=await chrome.scripting.executeScript({target:{tabId:tab.id},func:readPage});
  if(!page.result||page.result.url!==tab.url)throw Error('页面发生变化，加载完成后请重试');
  await sendToDesk(page.result);
}

chrome.action.onClicked.addListener(async tab=>{
  const tabId=tab.id;
  await chrome.action.setBadgeText({tabId,text:''});
  await chrome.action.setTitle({tabId,title:'用知枢收藏或补全正文'});
  try{await capture(tab)}
  catch(err){
    const title=/[\u4e00-\u9fff]/.test(err.message)?err.message:'请确认知枢已启动，并在允许使用扩展的网页上重试';
    await chrome.action.setTitle({tabId,title});
    await chrome.action.setBadgeText({tabId,text:'!'});
  }
});
