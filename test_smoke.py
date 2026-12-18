"""Integration check with an isolated temporary library. Run with the desktop server stopped."""
import os, tempfile, threading, time
from pathlib import Path
from playwright.sync_api import sync_playwright
from unittest.mock import patch
from datetime import datetime,timedelta
import sqlite3
import requests

def android_share(p,pin,desktop,origin,session,manifest,image,app,ios_token,ios_row):
    """Exercise the manifest's real multipart navigation with a mobile Chromium profile."""
    target=manifest['share_target']
    assert target['method']=='POST' and target['enctype']=='multipart/form-data'
    assert target['params']['files'][0]['accept']==['image/*']
    desktop.locator('header [data-act=phone]').click()
    desktop.locator('[data-platform=android]').click()
    desktop.locator('[data-act=pair]').click()
    desktop.locator('.code').wait_for()
    assert 'Chrome' in desktop.locator('#dialogBody').inner_text()
    code=desktop.locator('.code').inner_text()
    device=dict(p.devices['Pixel 7'])
    device.pop('default_browser_type',None)
    device['device_scale_factor']=1
    ctx=p.chromium.launch_persistent_context(image.parent/'android-profile',channel='chrome',
        headless=True,args=['--no-proxy-server','--ignore-certificate-errors-spki-list='+pin],**device)
    page=ctx.new_page()
    page.set_default_timeout(10000)
    errors=[]
    page.on('pageerror',lambda e:errors.append(str(e)))
    page.goto(origin)
    page.locator('#offline').filter(has_text='可离线使用').wait_for()
    cdp=ctx.new_cdp_session(page)
    manifest_errors=cdp.send('Page.getAppManifest')['errors']
    assert not manifest_errors,manifest_errors
    install=cdp.send('Page.getInstallabilityErrors')['installabilityErrors']
    assert not install,install
    print('PASS Chromium manifest and installability check')
    assert page.locator('#android').is_visible()
    page.locator('[name=code]').fill(code)
    page.locator('#pairform button').click()
    page.get_by_text('配对成功',exact=False).wait_for()
    tok=page.evaluate('localStorage.phone')
    assert set(app.receiver.info()['devices'])=={'iphone','android'}
    assert session.post(origin+'/pair',data={'code':code},headers={'Origin':origin},timeout=5).status_code==403
    def share(fields,files=()):
        page.evaluate("""({target,fields})=>{
          const form=document.createElement('form');
          form.method=target.method;form.action=target.action;form.enctype=target.enctype;
          for(const [key,value] of Object.entries(fields)){
            const el=document.createElement('input');el.name=target.params[key];el.value=value;form.append(el);
          }
          const file=document.createElement('input');file.type='file';file.multiple=true;
          file.name=target.params.files[0].name;file.id='sharedFiles';form.append(file);
          document.body.append(form);
        }""",dict(target=target,fields=fields))
        if files:
            page.locator('#sharedFiles').set_input_files(list(files))
        with page.expect_navigation(wait_until='load'):
            page.evaluate('document.forms[document.forms.length-1].submit()')
        assert page.url==origin+'/',page.url
    ctx.set_offline(True)
    page.reload()
    url='https://example.org/garden'
    share(dict(title='阳台笔记',text='番茄种植 '+url,url=url))
    page.get_by_text('分享已存到手机',exact=False).wait_for()
    assert page.locator('article').inner_text().count(url)==1
    page.locator('article input').uncheck()
    page.wait_for_function("async()=>!(await phoneQueue.list())[0].private")
    share(dict(text='旅行清单'))
    share({},[image,image])
    page.close()
    page=ctx.new_page()
    page.set_default_timeout(10000)
    page.on('pageerror',lambda e:errors.append(str(e)))
    page.goto(origin)
    page.locator('article').nth(2).wait_for()
    assert '2 张图片' in page.locator('article').first.inner_text()
    assert page.locator('article input:checked').count()==2
    assert page.evaluate("document.documentElement.scrollWidth<=window.innerWidth")
    page.screenshot(path='.test-android.png',full_page=True)
    share({},[image]*7)
    page.get_by_text('分享未保存',exact=False).wait_for()
    assert page.locator('article').count()==3
    with app.db() as c:
        assert c.execute('SELECT COUNT(*) FROM items').fetchone()[0]==2
    ctx.set_offline(False)
    page.locator('#sync').click()
    page.get_by_text('已同步 3 条',exact=False).wait_for()
    with app.db() as c:
        rows=c.execute('SELECT url,private,images,note FROM items WHERE id>2').fetchall()
        assert len(rows)==3
        assert any(row['url']==url and not row['private'] and '阳台笔记' in row['note'] for row in rows)
        assert any(row['note']=='旅行清单' and row['private'] for row in rows)
        assert any(row['images']==2 and row['private'] for row in rows)
    desktop.on('dialog',lambda dialog:dialog.accept())
    desktop.locator('[data-act=forget-android]').click()
    desktop.locator('[data-act=forget-android]').wait_for(state='hidden')
    for key,expected in ((tok,401),(ios_token,200)):
        assert session.post(origin+'/upload',data=dict(uid=ios_row['uid']),
                            headers={'Origin':origin,'X-Phone':key},timeout=5).status_code==expected
    assert not errors,errors
    ctx.close()
    print('PASS Android share target offline text/link/multiple images, limits, privacy and independent pairing')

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
                check='http://'+info['ip']+':8744'
                setup=check+'/'+app.receiver.download+'/setup'
                public=session.get(check+'/',timeout=5)
                assert public.ok and app.receiver.download not in public.text and info['code'] not in public.text
                guide=session.get(setup,timeout=5)
                assert guide.ok and 'zhishu.cer' in guide.text and info['code'] not in guide.text
                assert session.get(setup.replace('/setup','/zhishu.cer'),timeout=5).content==root.public_bytes(Encoding.DER)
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
                ctx=mobile_browser.new_context(**{**p.devices['iPhone 13'],'default_browser_type':'chromium'})
                m=ctx.new_page()
                m.on('pageerror',lambda e:errors.append(str(e)))
                m.on('console',lambda msg:print('phone console',msg.text[:180],flush=True) if msg.type=='error' else None)
                m.set_default_timeout(12000)
                m.goto(setup)
                m.locator('#open').wait_for()
                m.locator('#open').click()
                m.locator('#offline').filter(has_text='可离线使用').wait_for()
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
                assert session.get(setup.replace('/setup','/zhishu.cer'),timeout=5).status_code==404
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
                android_share(p,pin,d,origin,session,manifest,image,app,tok,row)
                assert not errors,errors
                mobile_browser.close()
                b.close()
        finally:
            app.receiver.stop()
            app.pool.shutdown()
            app.indexer.shutdown()
            server.close()

if __name__=='__main__':
    main()
