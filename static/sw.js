const CACHE='zhishu-v3', files=['/','/phone.css','/phone.js','/app.webmanifest','/zhishu-180.png','/zhishu-192.png','/zhishu-512.png'];
self.addEventListener('install',event=>event.waitUntil((async()=>{
  await (await caches.open(CACHE)).addAll(files);
  await self.skipWaiting();
})()));
self.addEventListener('activate',e=>e.waitUntil((async()=>{
  for(const k of await caches.keys()) if(/^(shiye|zhishu)-v\d+$/.test(k) && k!==CACHE) await caches.delete(k);
  await self.clients.claim();
})()));
self.addEventListener('fetch',e=>{
  if(e.request.method==='GET' && files.includes(new URL(e.request.url).pathname))
    e.respondWith(caches.match(e.request,{ignoreSearch:true}).then(hit=>hit||fetch(e.request)));
});
