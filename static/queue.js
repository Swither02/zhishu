// Shared by the capture page and the offline share target. Keep the iOS database
// name, version and file format so updates don't orphan pending photos.
const phoneQueue=(()=>{
  let opening;
  function open(){
    if(!opening)opening=new Promise((resolve,reject)=>{
      const req=indexedDB.open('shiye',1);
      req.onupgradeneeded=()=>req.result.createObjectStore('pending',{keyPath:'uid'});
      req.onsuccess=()=>{
        const db=req.result;
        db.onversionchange=()=>{db.close();opening=null};
        db.onclose=()=>{opening=null};
        resolve(db);
      };
      req.onerror=()=>{opening=null;reject(req.error)};
    });
    return opening;
  }
  async function run(mode,operation){
    const db=await open();
    return new Promise((resolve,reject)=>{
      const tx=db.transaction('pending',mode);
      const result=operation(tx.objectStore('pending'));
      tx.oncomplete=()=>resolve(result());
      tx.onabort=()=>reject(tx.error);
    });
  }
  // Render previews without retaining every full-size image in memory.
  function list(){
    return run('readonly',table=>{
      const rows=[],cursor=table.openCursor();
      cursor.onsuccess=()=>{
        const item=cursor.result;
        if(!item)return;
        const row=item.value;
        rows.push({uid:row.uid,note:row.note.slice(0,90),count:row.files.length,
                   time:row.time,private:row.private,shared:row.shared});
        item.continue();
      };
      return ()=>rows.sort((a,b)=>b.time-a.time);
    });
  }
  function get(uid){
    return run('readonly',table=>{const req=table.get(uid);return ()=>req.result});
  }
  function remove(uid){
    return run('readwrite',table=>{table.delete(uid);return ()=>{}});
  }
  function setPrivate(uid,value){
    return run('readwrite',table=>{
      const req=table.get(uid);
      req.onsuccess=()=>{if(req.result)table.put({...req.result,private:value})};
      return ()=>{};
    });
  }
  const errors={
    empty:'请先输入文字或添加图片。',
    long:'文字超过 60000 字，请分段保存。',
    size:'每次最多 6 张图片，合计 31 MB，请分批保存。',
    type:'请使用 JPG、PNG、WebP、GIF、HEIC 或 AVIF 图片。',
    storage:'无法写入手机，请检查浏览器存储权限和可用空间。',
    invalid:'没有收到有效的分享内容，请复制链接或手动添加图片。'
  };
  async function save({note,tags='',files,private:isPrivate,shared=false}){
    note=note.trim();
    if(!note&&!files.length)return 'empty';
    if(note.length>60000)return 'long';
    if(files.length>6||files.reduce((sum,f)=>sum+f.size,0)>31*1024**2)return 'size';
    if(files.some(f=>!f.size||!(/^image\/(jpeg|jpg|png|webp|gif|heic|heif|avif)$/i.test(f.type)||
        /\.(jpe?g|png|webp|gif|heic|heif|avif)$/i.test(f.name))))return 'type';
    try{
      const copies=await Promise.all(files.map(async f=>({
        name:f.name||'image',type:f.type,bytes:await f.arrayBuffer()
      })));
      const row={uid:crypto.randomUUID(),time:Date.now(),note,tags,files:copies,private:isPrivate,shared};
      await run('readwrite',table=>{table.add(row);return ()=>{}});
      return 'saved';
    }catch{return 'storage'}
  }
  return {save,list,get,remove,setPrivate,errors};
})();
