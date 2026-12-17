importScripts('/queue.js');
const CACHE='zhishu-v4', files=['/','/phone.css','/phone.js','/queue.js','/app.webmanifest','/zhishu-180.png','/zhishu-192.png','/zhishu-512.png'];
self.addEventListener('install',event=>event.waitUntil((async()=>{
  await (await caches.open(CACHE)).addAll(files);
  await self.skipWaiting();
})()));
self.addEventListener('activate',e=>e.waitUntil((async()=>{
  for(const k of await caches.keys()) if(/^(shiye|zhishu)-v\d+$/.test(k) && k!==CACHE) await caches.delete(k);
  await self.clients.claim();
})()));
async function receiveShare(req){
  let status='invalid';
  try{
    const form=await req.formData();
    const text=name=>typeof form.get(name)==='string'?form.get(name).trim():'';
    const body=text('text'),title=text('title'),link=text('url');
    const parts=[];
    if(title&&!body.includes(title))parts.push(title);
    if(body)parts.push(body);
    if(link&&!parts.some(p=>p.includes(link)))parts.push(link);
    const files=form.getAll('images').filter(f=>f instanceof File&&(f.name||f.size));
    status=await phoneQueue.save({note:parts.join('\n'),files,private:true,shared:true});
  }catch{/* A malformed share must not fall through to a network upload. */}
  // Never include text, URLs or filenames in the redirect or browser history.
  return Response.redirect(new URL('/?shared='+status,self.location.origin).href,303);
}
self.addEventListener('fetch',e=>{
  const req=e.request,url=new URL(req.url);
  if(url.origin!==self.location.origin)return;
  if(req.method==='POST'&&url.pathname==='/share'){
    const origin=req.headers.get('Origin');
    if(req.mode!=='navigate'||(origin&&origin!=='null'&&origin!==url.origin)||
       req.headers.get('Sec-Fetch-Site')==='cross-site'){
      e.respondWith(new Response('Forbidden',{status:403}));
    }else{
      e.respondWith(receiveShare(req));
    }
    return;
  }
  if(req.method==='GET'&&files.includes(url.pathname))
    e.respondWith(caches.open(CACHE).then(cache=>cache.match(req,{ignoreSearch:true})).then(hit=>hit||fetch(req)));
});
