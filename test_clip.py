"""Exercise an unpacked MV3 helper, the desktop UI and a disposable phone import."""
import json
import os
import shutil
import tempfile
import threading
from pathlib import Path
from unittest.mock import patch

from playwright.sync_api import sync_playwright
from stop_zhishu import stop


def main():
    root=Path(__file__).resolve().parent
    with tempfile.TemporaryDirectory(dir=root,prefix='.test-clip-') as folder:
        os.environ['SHIYE_DATA']=folder
        import app
        from waitress import create_server
        app.PORT=18768
        app.URL=f'http://127.0.0.1:{app.PORT}'
        app.init()
        client=app.app.test_client()
        headers={'Origin':app.URL,'X-Shiye':'1'}
        def post(path,expected=200,**fields):
            response=client.post('/api/'+path,base_url=app.URL,headers=headers,data=fields)
            assert response.status_code==expected,response.data
            return response.get_json()
        original='https://www.zhihu.com/question/123/answer/456?share_code=demo'
        url=original.split('?')[0]
        with patch('engine.article',return_value=None):
            with app.app.test_request_context('/upload',method='POST',data=dict(
                    url=original,note='手机笔记',tags='检修',private='1',auto_tag='0')):
                assert app.save(True)==1
            app.pool.shutdown()
        post('items/1/star')
        assert post('clip/match',url=url)['ids']==[1]
        assert post('clip/match',url=url+'7')['ids']==[]
        post('clip/save',400,id=1,url=url+'7',article='不匹配')
        post('clip/save',400,url='javascript:alert(1)',article='非法网址')
        post('clip/save',400,url=url,article='重复新建')
        assert client.post('/api/clip/save',base_url=app.URL,data={'url':url}).status_code==403
        assert app.page_key('https://mp.weixin.qq.com/s/abc?from=1')==app.page_key('https://mp.weixin.qq.com/s/abc')
        # The isolated profile gets access only to mocked sites to simulate activeTab in headless mode.
        ext=Path(folder)/'extension'
        shutil.copytree(root/'extension',ext)
        manifest=ext/'manifest.json'
        config=json.loads(manifest.read_text(encoding='utf8'))
        config['host_permissions']+=['https://www.zhihu.com/*','https://example.org/*']
        manifest.write_text(json.dumps(config),encoding='utf8')
        worker=ext/'worker.js'
        worker.write_text(worker.read_text(encoding='utf8').replace('127.0.0.1:8765',f'127.0.0.1:{app.PORT}'),encoding='utf8')
        server=create_server(app.app,host='127.0.0.1',port=app.PORT)
        threading.Thread(target=server.run,daemon=True).start()
        try:
            with sync_playwright() as p:
                options={'channel':'chromium'}
                if os.getenv('TEST_CHROMIUM'):
                    options={'executable_path':os.environ['TEST_CHROMIUM']}
                ctx=p.chromium.launch_persistent_context(Path(folder)/'profile',headless=True,
                    args=[f'--disable-extensions-except={ext}',f'--load-extension={ext}','--no-proxy-server'],
                    viewport={'width':1240,'height':810},**options)
                ctx.set_default_timeout(10000)
                errors=[]
                ctx.on('weberror',lambda error:errors.append(str(error.error)))
                sw=ctx.service_workers[0] if ctx.service_workers else ctx.wait_for_event('serviceworker')
                page=ctx.new_page()
                page.goto(app.URL)
                page.locator('[data-view=pending]').click()
                page.locator('[data-fill]').wait_for()
                page.locator('[data-act=helper]').click()
                page.get_by_text('安装知枢浏览器助手').wait_for()
                page.locator('[data-act=close]').click()
                page.locator('.card').click()
                page.locator('[data-skip]').click()
                page.get_by_text('没有待补全的链接').wait_for()
                page.locator('[data-view=all]').click()
                page.locator('.card').click()
                page.locator('[data-skip]').click()
                page.locator('dialog').wait_for(state='hidden')
                page.goto(app.URL)
                page.locator('[data-view=pending]').click()
                page.locator('[data-fill]').click()
                page.locator('#clipText').fill('本地预览')
                with patch('engine.ocr',return_value='截图文字'):
                    page.locator('#clipFiles').set_input_files(root/'extension'/'icon.png')
                    page.get_by_text('已追加图片文字',exact=False).wait_for()
                assert '截图文字' in page.locator('#clipText').input_value()
                page.get_by_role('button',name='取消').click()
                print('PASS pending, skip/restore, OCR preview and cancel',flush=True)
                source=ctx.new_page()
                html="""<h1>风扇清理</h1>
                    <div class="AnswerItem" data-answer-id="999"><div class="RichContent-inner">其他回答</div></div>
                    <div class="AnswerItem"><meta itemprop="url" content="https://www.zhihu.com/question/123/answer/456">
                    <div class="RichContent-inner">拆下防尘网并清除积灰。<span hidden>隐藏</span></div></div>"""
                source.route('https://www.zhihu.com/**',lambda route:route.fulfill(content_type='text/html; charset=utf-8',body=html))
                source.goto(url)
                def capture():
                    with ctx.expect_page() as event:
                        sw.evaluate("""async url=>{
                          const tab=(await chrome.tabs.query({})).find(t=>t.url===url);
                          await capture(tab);
                        }""",source.url)
                    return event.value
                d=capture()
                d.locator('#clipText').wait_for()
                d.screenshot(path='.test-clip.png')
                assert d.locator('#clipText').input_value()=='拆下防尘网并清除积灰。'
                assert d.locator('#clipTitle').input_value()=='风扇清理'
                d.locator('#clipForm .primary').click()
                d.get_by_text('网页正文',exact=True).wait_for()
                with app.db() as c:
                    rows=c.execute('select * from items').fetchall()
                    assert len(rows)==1
                    r=rows[0]
                    assert r['phone'] and r['star'] and r['private'] and not r['auto_tag']
                    assert r['url']==original and r['note']=='手机笔记' and r['tags']=='检修'
                    assert not r['state'] and '防尘网' in r['article']
                assert post('knowledge/search',question='防尘网')['hits'][0]['id']==1
                post('clip/save',400,id=1,url=url,article='覆盖')
                capture().get_by_text('已收藏此网页',exact=True).wait_for()
                print('PASS extension extraction, link matching, no overwrite, metadata and search',flush=True)
                source.route('https://example.org/**',lambda route:route.fulfill(content_type='text/html',body='<article><b>Selected</b> only</article>'))
                source.goto('https://example.org/page')
                source.evaluate("getSelection().selectAllChildren(document.querySelector('b'))")
                d=capture()
                d.locator('#clipText').wait_for()
                assert d.locator('#clipText').input_value()=='Selected'
                d.locator('#clipForm .primary').click()
                d.get_by_text('网页正文',exact=True).wait_for()
                with app.db() as c:
                    assert tuple(c.execute('select article,private from items where id=2').fetchone())==('Selected',1)
                assert not errors,errors
                ctx.close()
            post('items',url='https://example.org/two',title='保留标题')
            post('items',url='https://example.org/two',note='另一条')
            assert len(post('clip/match',url='https://example.org/two')['ids'])==2
            post('clip/save',id=3,url='https://example.org/two',title='不要覆盖',article='补全正文')
            with app.db() as c:
                assert tuple(c.execute('select title,article from items where id=3').fetchone())==('保留标题','补全正文')
                assert c.execute('select article from items where id=4').fetchone()[0]==''
            threading.Thread(target=lambda:(app.stopping.wait(20),server.close()),daemon=True).start()
            assert stop(app.PORT)=='知枢服务已关闭。'
            assert stop(app.PORT)=='知枢服务已经关闭。'
            print('PASS selection, local-only default, graceful exit and repeat exit')
        finally:
            app.indexer.shutdown()
            server.close()

if __name__=='__main__':
    main()
