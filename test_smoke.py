"""Integration check with an isolated temporary library. Run with the desktop server stopped."""
import os, tempfile, threading, time
from pathlib import Path
from playwright.sync_api import sync_playwright
from unittest.mock import patch
from datetime import datetime,timedelta
import sqlite3
import requests

def main():
    with tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parent,prefix='.test-') as folder:
        os.environ['SHIYE_DATA']=folder
        import app
        app.PORT=18764
        app.URL='http://127.0.0.1:18764'
        from PIL import Image,ImageDraw,ImageFont
        from waitress import create_server
        from engine import due_at
        image=Path(folder)/'note.jpg'
        im=Image.new('RGB',(620,120),'white')
        ImageDraw.Draw(im).text((10,12),'知识库测试 2026',font=ImageFont.truetype('C:/Windows/Fonts/msyh.ttc',55),fill='black')
        im.save(image)
        app.init()
        assert app.settings()['cadence']=='off'
        assert due_at(datetime(2026,12,21,10),'weekly',20)==datetime(2026,12,20,20)
        server=create_server(app.app,host='127.0.0.1',port=app.PORT)
        threading.Thread(target=server.run,daemon=True).start()
        try:
            with sync_playwright() as p:
                b=p.chromium.launch(channel='chrome',headless=True,args=['--no-proxy-server'])
                d=b.new_page(viewport={'width':1330,'height':850})
                errors=[]
                for event in ['pageerror']:
                    d.on(event,lambda e:errors.append(str(e)))
                d.set_default_timeout(10000)
                d.goto(app.URL)
                d.wait_for_selector('.empty')
                assert d.title()=='知枢 · 个人外置大脑'
                assert d.locator('.logo img').evaluate('img=>img.naturalWidth>0')
                d.screenshot(path='.test-desktop.png')
                d.locator('header [data-act=add]').click()
                d.locator('#save textarea').fill('星期三复习线性代数')
                d.locator('[name=tags]').fill('学习 数学')
                d.locator('#save .primary').click()
                d.locator('.card').wait_for()
                d.locator('[data-star]').click()
                d.locator('.gold').wait_for()
                d.locator('#query').fill('不存在')
                d.locator('[data-act=clear]').click()
                d.locator('.card').click()
                d.locator('[data-edit]').click()
                d.locator('#save textarea').fill('读一本关于数学的书。')
                d.locator('#save .primary').click()
                d.get_by_text('读一本关于数学的书。').wait_for()
                d.locator('[data-view=report]').click()
                assert d.get_by_text('自动回顾已关闭').is_visible()
                d.locator('[data-act=settings]').first.click()
                assert d.locator('[name=cadence]').input_value()=='off'
                d.locator('#schedule .primary').click()
                d.locator('dialog').wait_for(state='hidden')
                print('PASS desktop CRUD, search, settings',flush=True)
                d.locator('header [data-act=phone]').click()
                d.locator('[data-act=on]').click()
                d.locator('.code').wait_for()
                d.screenshot(path='.test-pair.png')
                info=app.receiver.info()
                assert info['issuer']=='Zhishu Offline'
                origin='https://'+info['ip']+':8743'
                session=requests.Session()
                session.trust_env=False
                from cryptography import x509
                from cryptography.hazmat.primitives.serialization import Encoding
                root=x509.load_der_x509_certificate((Path(folder)/'phone.cer').read_bytes())
                cert=Path(folder)/'trust.pem'
                cert.write_bytes(root.public_bytes(Encoding.PEM))
                session.verify=str(cert)
                assert session.get(origin+'/api/data',timeout=5).status_code==404
                assert session.post(origin+'/upload',headers={'Origin':origin},timeout=5).status_code==401
                print('PASS TLS and access isolation',flush=True)
                import base64,hashlib
                from cryptography.hazmat.primitives.serialization import PublicFormat
                leaf=x509.load_pem_x509_certificate((Path(folder)/'site.pem').read_bytes())
                key=leaf.public_key().public_bytes(Encoding.DER,PublicFormat.SubjectPublicKeyInfo)
                pin=base64.b64encode(hashlib.sha256(key).digest()).decode()
                mobile_browser=p.chromium.launch(channel='chrome',headless=True,args=[
                    '--no-proxy-server','--ignore-certificate-errors-spki-list='+pin])
                ctx=mobile_browser.new_context(viewport={'width':390,'height':844},is_mobile=True,has_touch=True)
                m=ctx.new_page()
                m.on('pageerror',lambda e:errors.append(str(e)))
                m.on('console',lambda msg:print('phone console',msg.text[:180],flush=True) if msg.type=='error' else None)
                m.set_default_timeout(12000)
                m.goto(origin)
                m.get_by_text('可离线使用',exact=False).wait_for()
                assert m.locator('.brand').inner_text().strip()=='知枢'
                manifest=session.get(origin+'/app.webmanifest',timeout=5).json()
                assert manifest['short_name']=='知枢'
                for icon in manifest['icons']+[dict(src='/zhishu-180.png',sizes='180x180')]:
                    from io import BytesIO
                    img=Image.open(BytesIO(session.get(origin+icon['src'],timeout=5).content))
                    assert img.size==tuple(map(int,icon['sizes'].split('x')))
                m.locator('[name=code]').fill(info['code'])
                m.locator('#pairform button').click()
                m.get_by_text('配对成功',exact=False).wait_for()
                ctx.set_offline(True)
                m.reload()
                m.locator('textarea').fill('新鲜番茄与橄榄油 https://example.org/recipe')
                m.locator('#files').set_input_files(image)
                m.locator('[name=private]').check()
                m.locator('#capture button').click()
                m.locator('article').wait_for()
                m.reload()
                assert '1 张图片' in m.locator('article').inner_text()
                assert m.locator('.brand img').evaluate('img=>img.naturalWidth===192')
                m.screenshot(path='.test-phone.png')
                m.locator('#sync').click()
                m.get_by_text('电脑未连接',exact=False).wait_for()
                ctx.set_offline(False)
                m.locator('#sync').click()
                m.get_by_text('已同步 1 条',exact=False).wait_for()
                print('PASS offline restart and manual sync',flush=True)
                for _ in range(50):
                    with app.db() as c:
                        row=c.execute('SELECT * FROM items WHERE phone=1').fetchone()
                    if row['state']!='处理中':
                        break
                    time.sleep(.2)
                assert '知识库测试' in row['ocr'],(row['state'],row['ocr'])
                assert row['private']==1
                tok=m.evaluate('localStorage.phone')
                assert session.post(origin+'/upload',data=dict(uid=row['uid']),headers={'Origin':origin,'X-Phone':tok},timeout=5).json()['id']==row['id']
                with app.db() as c:
                    assert c.execute('SELECT COUNT(*) FROM items').fetchone()[0]==2
                print('PASS OCR and upload idempotence',flush=True)
                d.locator('[data-act=close]').click()
                with patch('app.engine.summarize',return_value='测试总结 [2]'):
                    d.locator('[data-act=generate]').click()
                    d.locator('.sheet').wait_for()
                    d.locator('.sheet').click()
                    d.locator('.detail').get_by_text('测试总结',exact=False).wait_for()
                    d.locator('[data-act=close]').click()
                    app.generate('weekly',datetime.now())
                    while app.status['busy']:
                        time.sleep(.1)
                    assert app.settings()['cursor']==1
                    with app.db() as c:
                        assert all(r[0]=='1' for r in c.execute('SELECT refs FROM reports'))
                assert not errors,errors
                d.locator('[data-view=all]').click()
                d.screenshot(path='.test-cards.png')
                backup=Path(folder)/'copy.db'
                backup.write_bytes(session.get(app.URL+'/api/backup',timeout=4).content)
                copy=sqlite3.connect(backup)
                assert copy.execute('select count(*) from photos').fetchone()[0]==1
                copy.close()
                print('PASS simulated AI, scheduling, SQLite backup',flush=True)
                mobile_browser.close()
                b.close()
        finally:
            app.indexer.shutdown()
            app.receiver.stop()
            server.close()

if __name__=='__main__':
    main()
