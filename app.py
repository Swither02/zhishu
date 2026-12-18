import sys
from pathlib import Path
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT/'.deps'))

import io
import os
import re
import time
import sqlite3
import threading
import uuid
import webbrowser
import http.client
import socket
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from datetime import datetime, timedelta
from urllib.parse import urlsplit, parse_qs
from flask import Flask,request,jsonify,send_file,abort
from waitress import create_server
from PIL import Image, ImageOps
import pillow_heif
import engine
import knowledge
from mobile import Receiver

pillow_heif.register_heif_opener()
DATA=Path(os.environ.get('SHIYE_DATA',ROOT/'data')).resolve()
DATA.mkdir(exist_ok=True)
app=Flask(__name__)
app.config['MAX_CONTENT_LENGTH']=32*1024*1024
PORT=8765
URL=f'http://127.0.0.1:{PORT}'
pool=ThreadPoolExecutor(max_workers=2)
indexer=ThreadPoolExecutor(max_workers=1)
question_lock=threading.Lock()
report_lock=threading.Lock()
status={'busy':False,'error':''}
stopping=threading.Event()
FIELDS="""id,title,kind,url,source,note,tags,created,star,phone,state,images,ocr,article,
          private,auto_tag,auto_title,skip_clip,CASE WHEN auto_tag THEN COALESCE(topic,'') ELSE '' END AS topic"""

@contextmanager
def db():
    c=sqlite3.connect(DATA/'library.db',timeout=20)
    c.row_factory=sqlite3.Row
    c.execute('pragma foreign_keys=on')
    try:
        with c:
            yield c
    finally:
        c.close()

def now():
    return datetime.now().isoformat(timespec='seconds')

def init():
    with db() as c:
        c.executescript("""
        PRAGMA journal_mode=WAL;
        CREATE TABLE IF NOT EXISTS items(
          id INTEGER PRIMARY KEY AUTOINCREMENT,uid TEXT UNIQUE,title TEXT,kind TEXT,url TEXT,
          source TEXT,note TEXT,tags TEXT,created TEXT,star INTEGER DEFAULT 0,phone INTEGER,
          state TEXT,images INTEGER,ocr TEXT DEFAULT '',article TEXT DEFAULT '',auto_title INTEGER);
        CREATE TABLE IF NOT EXISTS photos(
          item INTEGER REFERENCES items ON DELETE CASCADE,pos INTEGER,photo BLOB,PRIMARY KEY(item,pos));
        CREATE TABLE IF NOT EXISTS reports(
          id INTEGER PRIMARY KEY,created TEXT,mode TEXT,body TEXT,refs TEXT);
        CREATE TABLE IF NOT EXISTS settings(single INTEGER PRIMARY KEY,cadence TEXT,hour INTEGER,
          last TEXT,cursor INTEGER,receive INTEGER);
        """)
        c.execute("INSERT OR IGNORE INTO settings VALUES(1,'off',20,?,0,0)",(now(),))
        knowledge.schema(c)
        if 'skip_clip' not in {r[1] for r in c.execute('PRAGMA table_info(items)')}:
            c.execute('ALTER TABLE items ADD COLUMN skip_clip INTEGER NOT NULL DEFAULT 0')

def settings():
    with db() as c:
        return dict(c.execute('SELECT * FROM settings').fetchone())

def prepare_photo(f):
    try:
        with Image.open(f.stream) as img:
            if img.format not in ('JPEG','PNG','WEBP','GIF','HEIF','AVIF','HEIC') or img.width*img.height>52000000:
                raise ValueError()
            img.draft('RGB',(2400,2400))
            img.thumbnail((3500,3500))
            img=ImageOps.exif_transpose(img)
            if 'A' in img.getbands():
                bg=Image.new('RGB',img.size,'white')
                bg.paste(img,mask=img.getchannel('A'))
                img=bg
            out=io.BytesIO()
            img.convert('RGB').save(out,'JPEG',quality=91)
            return out.getvalue()
    except Exception:
        raise ValueError('无法读取这张图片，请尝试较小的 JPG、PNG 或 HEIC。') from None

def web_address(url):
    try:
        p=urlsplit(url)
        if (len(url)>4096 or p.scheme not in ('http','https') or not p.hostname or
                p.username is not None or '\\' in url or re.search(r'[\x00-\x20]',url)):
            raise ValueError()
        _=p.port
        return p
    except ValueError:
        raise ValueError('请填写有效的 http 或 https 网页地址') from None

def page_key(url):
    """Only discard share parameters on routes with a stable article identity."""
    p=web_address(url)
    if engine.source(url)=='知乎':
        answer=re.fullmatch(r'/(?:question/\d+/)?answer/(\d+)/?',p.path)
        if answer and p.hostname in ('zhihu.com','www.zhihu.com'):
            return ('answer',answer[1])
        if p.hostname=='zhuanlan.zhihu.com' and re.fullmatch(r'/p/\d+/?',p.path):
            return ('post',p.path.rstrip('/'))
    if engine.source(url)=='微信公众号':
        if re.fullmatch(r'/s/[\w-]+',p.path):
            return ('wechat',p.path)
        if p.path=='/s':
            query=parse_qs(p.query)
            keys=('__biz','mid','idx','sn')
            if all(len(query.get(k,[]))==1 for k in keys):
                return ('wechat',*(query[k][0] for k in keys))
    return ('url',url)

def matching_items(c,url):
    key=page_key(url)
    for row in c.execute("SELECT id,url,article!='' AS filled,state FROM items WHERE url!='' ORDER BY id DESC"):
        try:
            if page_key(row['url'])==key:
                yield row
        except ValueError:
            continue  # Old imports may contain invalid links.

def save(phone=False):
    uid=request.form.get('uid') or str(uuid.uuid4())
    if not re.fullmatch('[a-zA-Z0-9-]{12,70}',uid):
        raise ValueError('无效的上传编号')
    with db() as c:
        old=c.execute('SELECT id FROM items WHERE uid=?',(uid,)).fetchone()
        if old:
            return old[0]
    note=request.form.get('note','').strip()
    if len(note)>60000:
        raise ValueError('每条正文最多 60000 字')
    title=request.form.get('title','').strip()[:160]
    tags=clean_tags(request.form.get('tags',''))
    url=request.form.get('url','').strip()
    if not url and (m:=engine.LINK.search(note)):
        url=m.group().rstrip('.,;)）')
        note=note.replace(url,'',1).strip()
    if url:
        p=web_address(url)
    files=[f for f in request.files.getlist('images') if f.filename]
    if len(files)>6:
        raise ValueError('每条最多 6 张图片')
    if not (title or note or url or files):
        raise ValueError('请添加链接、文字或图片')
    photos=[prepare_photo(f) for f in files]
    kind='link' if url else 'image' if photos else 'note'
    src=engine.source(url)
    pending=bool(src or photos)
    label=src or (p.hostname if url else '图片' if photos else '笔记')
    auto=not title
    title=title or (note.splitlines()[0][:65] if note else label+' · '+datetime.now().strftime('%m/%d %H:%M'))
    with db() as c:
        result=c.execute('''INSERT OR IGNORE INTO items(uid,title,kind,url,source,note,tags,created,phone,state,images,auto_title,private,auto_tag)
                VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)''',(uid,title,kind,url,label,note,tags,now(),phone,'处理中' if pending else '',len(photos),auto,
                    request.form.get('private')=='1',request.form.get('auto_tag')!='0'))
        if not result.rowcount:
            return c.execute('SELECT id FROM items WHERE uid=?',(uid,)).fetchone()[0]
        i=result.lastrowid
        c.executemany('INSERT INTO photos VALUES(?,?,?)',[(i,j,data) for j,data in enumerate(photos)])
    if pending:
        pool.submit(enrich,i)
    else:
        indexer.submit(knowledge.warm,db,i)
    return i

def clean_tags(value):
    return ' '.join(dict.fromkeys(re.findall(r'[^#，,\s]+',value[:160])))[:160]

def enrich(i):
    with db() as c:
        row=c.execute('SELECT url FROM items WHERE id=?',(i,)).fetchone()
        photos=c.execute('SELECT photo FROM photos WHERE item=? ORDER BY pos',(i,)).fetchall()
    if not row:
        return
    title=body=''
    messages=[]
    if engine.source(row[0]):
        try:
            title,body=engine.article(row[0]) or ('','')
        except Exception:
            pass
        if not body:
            messages.append('未取得网页正文')
    lines=[]
    for photo in photos:
        try:
            lines.append(engine.ocr(photo[0]))
        except Exception:
            messages.append('图片识别失败')
    ocr='\n'.join(lines).strip()
    if photos and not ocr and not messages:
        messages.append('未识别到文字')
    with db() as c:
        c.execute("""UPDATE items SET title=CASE WHEN auto_title AND ?!='' THEN ? ELSE title END,
          article=?,ocr=?,state=? WHERE id=?""",(title,title,body,ocr,' · '.join(set(messages)),i))
    indexer.submit(knowledge.warm,db,i)

receiver=Receiver(DATA,save)

@app.before_request
def local_only():
    if request.host not in (f'127.0.0.1:{PORT}',f'localhost:{PORT}'):
        abort(403)
    if request.method!='GET' and (request.headers.get('Origin')!='http://'+request.host or request.headers.get('X-Shiye')!='1'):
        abort(403)

@app.after_request
def headers(r):
    r.headers.update({'Content-Security-Policy':"default-src 'self'; img-src 'self' blob:; frame-ancestors 'none'; base-uri 'none'",
                      'X-Content-Type-Options':'nosniff','Cache-Control':'no-store'})
    return r

@app.errorhandler(ValueError)
def invalid(e):
    return jsonify(error=str(e)),400

@app.errorhandler(413)
def oversize(e):
    return jsonify(error='一次上传不能超过 32 MB'),413

@app.get('/')
def home():
    return app.send_static_file('index.html')

@app.get('/health')
def health():
    return 'shiye-ready'

@app.post('/api/exit')
def shutdown():
    threading.Timer(.4,stopping.set).start()
    return jsonify(ok=True)

@app.get('/api/data')
def data():
    with db() as c:
        rows=[dict(r) for r in c.execute('SELECT '+FIELDS+' FROM items LEFT JOIN embeddings ON item=id ORDER BY id DESC')]
        reports=[dict(r) for r in c.execute('SELECT * FROM reports ORDER BY id DESC')]
    try:
        model=engine.config()[2]
    except ValueError:
        model=''
    return jsonify(items=rows,reports=reports,settings=settings(),ai=status,model=model,phone=receiver.info())

@app.post('/api/items')
def add():
    return jsonify(id=save())

@app.post('/api/clip/match')
def clip_match():
    with db() as c:
        return jsonify(ids=[r['id'] for r in matching_items(c,request.form.get('url',''))])

@app.post('/api/clip/save')
def clip_save():
    form=request.form
    url=form.get('url','').strip()
    address=web_address(url)
    title=form.get('title','').strip()[:160]
    body=form.get('article','').strip()
    if not body or len(body)>60000:
        raise ValueError('请填写正文，最多 60000 字。')
    with db() as c:
        # Match again inside the transaction. A stale preview cannot replace a newer capture.
        c.execute('BEGIN IMMEDIATE')
        matches={str(r['id']):r for r in matching_items(c,url)}
        target=form.get('id','')
        if target:
            row=matches.get(target)
            if not row or row['filled'] or row['state']=='处理中':
                raise ValueError('收藏已变更或正在处理，请刷新后重试。已有正文不会被覆盖。')
            i=row['id']
            state=' · '.join(s for s in row['state'].split(' · ') if s!='未取得网页正文')
            c.execute("""UPDATE items SET article=?,state=?,skip_clip=0,
                         title=CASE WHEN auto_title AND ?!='' THEN ? ELSE title END,auto_title=0
                         WHERE id=?""",(body,state,title,title,i))
        else:
            if matches:
                raise ValueError('此网页已收藏，请重新打开助手查看匹配结果。')
            source=engine.source(url) or address.hostname
            i=c.execute("""INSERT INTO items(uid,title,kind,url,source,note,tags,created,
                       phone,state,images,article,auto_title,private,auto_tag)
                       VALUES(?,?,'link',?,?,'','',?,0,'',0,?,0,?,1)""",
                       (str(uuid.uuid4()),title or source,url,source,now(),body,form.get('private')!='0')).lastrowid
    indexer.submit(knowledge.warm,db,i)
    return jsonify(id=i)

@app.post('/api/clip/ocr')
def clip_ocr():
    files=request.files.getlist('images')
    if not 1<=len(files)<=6:
        raise ValueError('请选择 1 至 6 张截图。')
    try:
        lines=[engine.ocr(prepare_photo(f)).strip() for f in files]
    except ValueError:
        raise
    except Exception:
        raise ValueError('识别失败，请检查 Windows OCR 语言包或换用清晰截图。') from None
    if not all(lines):
        raise ValueError('有截图未识别到文字，请分开尝试或粘贴文字。')
    return jsonify(text='\n\n'.join(lines))

@app.post('/api/items/<int:i>/<action>')
def edit(i,action):
    with db() as c:
        if action=='star':
            c.execute('UPDATE items SET star=1-star WHERE id=?',(i,))
        elif action=='delete':
            c.execute('DELETE FROM items WHERE id=?',(i,))
        elif action in ('skip','restore'):
            c.execute("UPDATE items SET skip_clip=? WHERE id=? AND url!='' AND article=''",
                      (action=='skip',i))
        elif action=='edit':
            form=request.form
            if not form['title'].strip() or len(form['note'])>60000:
                raise ValueError('请填写标题，正文最多 60000 字')
            c.execute('''UPDATE items SET title=?,note=?,tags=?,auto_title=0,
                         private=coalesce(?,private),auto_tag=coalesce(?,auto_tag) WHERE id=?''',
                      (form['title'].strip()[:160],form['note'].strip(),clean_tags(form['tags']),
                       form['private']=='1' if 'private' in form else None,
                       form['auto_tag']=='1' if 'auto_tag' in form else None,i))
        else:
            abort(404)
    if action=='edit':
        indexer.submit(knowledge.warm,db,i)
    return jsonify(ok=True)

@app.post('/api/knowledge/<mode>')
def consult(mode):
    if mode not in ('search','ask'):
        abort(404)
    question=request.form.get('question','').strip()
    previous=request.form.get('previous','').strip()
    if not 1<=len(question)<=400 or len(previous)>400:
        raise ValueError('请输入 1 到 400 字的问题。')
    ids=request.form.getlist('id')
    if len(ids)>6 or any(not re.fullmatch(r'[0-9]{1,18}',v) for v in ids):
        raise ValueError('最多可选 6 条收藏。')
    selected=set(map(int,ids)) if ids else None
    external=mode=='ask'
    if not question_lock.acquire(False):
        raise ValueError('上一个问题正在处理，请稍后再试。')
    try:
        hits,semantic=knowledge.search(db,question,external,selected,previous)
        result=dict(hits=hits,semantic=semantic,answer='',error='')
        if external and hits:
            try:
                result['answer']=knowledge.answer(question,hits,previous)
            except ValueError as e:
                result['error']=str(e)
        return jsonify(result)
    finally:
        question_lock.release()

@app.get('/photo/<int:i>/<int:j>')
def photo(i,j):
    with db() as c:
        r=c.execute('SELECT photo FROM photos WHERE item=? AND pos=?',(i,j)).fetchone()
    if not r:
        abort(404)
    return send_file(io.BytesIO(r[0]),mimetype='image/jpeg')

@app.get('/api/backup')
def backup():
    import tempfile
    with tempfile.TemporaryDirectory() as d:
        path=Path(d)/'backup.db'
        dest=sqlite3.connect(path)
        with db() as c:
            c.backup(dest)
        dest.close()
        return send_file(io.BytesIO(path.read_bytes()),mimetype='application/octet-stream',as_attachment=True,
                         download_name='zhishu-'+now().replace(':','-')+'.db')

@app.post('/api/phone/<action>')
def phone(action):
    if action=='off':
        receiver.stop()
    elif action in ('on','pair'):
        receiver.enable()
    elif action in ('forget','forget-iphone','forget-android'):
        receiver.forget(action.partition('-')[2] or None)
    else:
        abort(404)
    with db() as c:
        c.execute('UPDATE settings SET receive=?',(bool(receiver.servers),))
    return jsonify(receiver.info(action in ('on','pair')))

@app.get('/api/qr/<kind>')
def qr(kind):
    return receiver.qr(kind)

@app.post('/api/schedule')
def schedule():
    cadence=request.form['cadence']
    hour=int(request.form['hour'])
    if cadence not in ('off','daily','weekly') or hour not in range(24):
        abort(400)
    with db() as c:
        c.execute('UPDATE settings SET cadence=?,hour=?,last=?',(cadence,hour,now()))
    return jsonify(ok=True)

def generate(mode,due=None):
    if not report_lock.acquire(False):
        return False
    status.update(busy=True,error='')
    def run():
        try:
            s=settings()
            with db() as c:
                if due:
                    rows=c.execute('SELECT * FROM items WHERE private=0 AND id>? ORDER BY id',(s['cursor'],)).fetchall()
                else:
                    since=(datetime.now()-timedelta(days=int(mode))).isoformat()
                    rows=c.execute('SELECT * FROM items WHERE private=0 AND created>=? ORDER BY id',(since,)).fetchall()
            if any(r['state']=='处理中' for r in rows):
                raise ValueError('有收藏正在提取正文或图片文字，请稍后再试。')
            if not rows and not due:
                raise ValueError('所选时间内没有允许发送给 AI 的收藏。')
            if rows:
                body=engine.summarize(rows)
                refs=','.join(str(r['id']) for r in rows)
            with db() as c:
                if rows:
                    c.execute('INSERT INTO reports(created,mode,body,refs) VALUES(?,?,?,?)',(now(),mode,body,refs))
                if due:
                    c.execute('UPDATE settings SET last=?,cursor=? WHERE last=?',
                        (due.isoformat(),rows[-1]['id'] if rows else s['cursor'],s['last']))
        except ValueError as e:
            status['error']=str(e)
        except Exception:
            status['error']='生成失败，请检查网络及现有 AI 配置。'
        finally:
            status['busy']=False
            report_lock.release()
    threading.Thread(target=run,daemon=True).start()
    return True

@app.post('/api/report/<mode>')
def report(mode):
    if mode not in ('1','7','30'):
        abort(400)
    if not generate(mode):
        raise ValueError('正在生成回顾，请稍候。')
    return jsonify(ok=True)

def scheduler():
    retry=0
    while not stopping.is_set():
        s=settings()
        due=engine.due_at(datetime.now(),s['cadence'],s['hour'])
        if s['cadence']!='off' and due>datetime.fromisoformat(s['last']) and time.time()>retry:
            if generate(s['cadence'],due):
                retry=time.time()+900
        if s['receive'] and not receiver.servers:
            receiver.enable()
        elif s['receive']:
            from mobile import local_ips
            if receiver.ips!=local_ips():
                receiver.enable()
        stopping.wait(45)

def main():
    listener=socket.socket(socket.AF_INET,socket.SOCK_STREAM)
    if hasattr(socket,'SO_EXCLUSIVEADDRUSE'):
        listener.setsockopt(socket.SOL_SOCKET,socket.SO_EXCLUSIVEADDRUSE,1)
    try:
        listener.bind(('127.0.0.1',PORT))
    except OSError:
        listener.close()
        check=http.client.HTTPConnection('127.0.0.1',PORT,timeout=3)
        try:
            check.request('GET','/health')
            if check.getresponse().read(32)==b'shiye-ready':
                if '--background' not in sys.argv:
                    webbrowser.open(URL)
                return
            raise RuntimeError('端口 8765 已被其他应用使用。')
        finally:
            check.close()
    server=create_server(app,sockets=[listener],threads=6,max_request_body_size=34*1024*1024)
    init()
    with db() as c:
        for row in c.execute("SELECT id,state FROM items LEFT JOIN embeddings ON id=item WHERE item IS NULL"):
            if row['state']=='处理中':
                pool.submit(enrich,row[0])
            else:
                indexer.submit(knowledge.warm,db,row[0])
    threading.Thread(target=scheduler,daemon=True).start()
    if '--background' not in sys.argv:
        threading.Timer(1.2,lambda:webbrowser.open(URL)).start()
    print('知枢正在本机运行',URL,'\n请保留此窗口，按 Ctrl+C 退出。',flush=True)
    worker=threading.Thread(target=server.run,daemon=True)
    worker.start()
    try:
        while worker.is_alive() and not stopping.wait(1):
            pass
    except KeyboardInterrupt:
        stopping.set()
    finally:
        receiver.stop()
        server.close()

if __name__=='__main__':
    main()
