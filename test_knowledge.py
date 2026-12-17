"""End-to-end desktop tests with disposable local data and a simulated external API."""
import os
import tempfile
import threading
import time
from pathlib import Path
from unittest.mock import patch
from playwright.sync_api import sync_playwright

def main():
    with tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parent,prefix='.test-') as temp:
        os.environ['SHIYE_DATA']=temp
        import app,knowledge
        from waitress import create_server
        app.PORT=18766
        app.URL='http://127.0.0.1:18766'
        app.init()
        app.init()
        client=app.app.test_client()
        def post(path,**fields):
            res=client.post('/api/'+path,base_url=app.URL,headers={'X-Shiye':'1','Origin':app.URL},data=fields)
            assert res.status_code==200,res.data
            return res.get_json()
        def wait_index():
            app.indexer.submit(lambda:None).result(timeout=40)
        post('items',title='主机检修',note='电脑散热器积灰导致主机过热自动断电，拆机清理风扇后恢复正常。',tags='工作')
        post('items',title='阳台记录',note='阳台上的番茄盆土发白时，沿盆边缓慢浇透水。')
        post('items',title='私密档案',note='电脑断电排查，内部编号 abc890',private='1')
        wait_index()
        assert app.settings()['cadence']=='off'
        with app.db() as c:
            assert c.execute("SELECT count(*) FROM embeddings").fetchone()[0]==3
            print('Topics',[r[0] for r in c.execute('SELECT topic FROM embeddings')])
        gardener=post('knowledge/search',question='种菜怎么补水')
        assert gardener['semantic'] and gardener['hits'][0]['id']==2,gardener
        assert post('knowledge/search',question='abc890')['hits'][0]['private']
        with patch('engine.ask',side_effect=AssertionError('external data sent')):
            assert not post('knowledge/ask',question='火星移民计划')['hits']
            assert not post('knowledge/ask',question='私密档案',id='3')['hits']
        def reply(prompt):
            assert 'abc890' not in prompt and '私密档案' not in prompt
            return '积灰导致过热断电。清理风扇后恢复正常。[1]'
        with patch('engine.ask',side_effect=reply):
            out=post('knowledge/ask',question='电脑断电怎么办？')
            assert '[1]' in out['answer'],out
            app.generate('7')
            while app.status['busy']:
                time.sleep(.1)
            assert not app.status['error']
            with app.db() as c:
                assert c.execute('SELECT refs FROM reports').fetchone()[0]=='1,2'
        with patch('engine.ask',return_value='捏造编号 [990]'):
            assert '[990]' not in post('knowledge/ask',question='电脑断电怎么办')['answer']
        print('PASS local inference, no-hit, privacy, report, invalid citation')
        server=create_server(app.app,host='127.0.0.1',port=app.PORT)
        threading.Thread(target=server.run,daemon=True).start()
        try:
            with sync_playwright() as p,patch('engine.ask',side_effect=reply) as ai:
                b=p.chromium.launch(channel='chrome',headless=True,args=['--no-proxy-server'])
                d=b.new_page(viewport={'width':1300,'height':860})
                d.set_default_timeout(8000)
                errors=[]
                d.on('pageerror',lambda e:errors.append(str(e)))
                d.goto(app.URL)
                d.locator('.card').first.wait_for()
                d.locator('button[data-view=ask]').click()
                d.locator('#question').fill('笔记本突然关机怎么办？')
                d.locator('#askForm [value=search]').click()
                d.locator('.excerpt input[value="1"]').check()
                assert not ai.called
                d.locator('[data-follow]').first.click()
                d.locator('.cite').first.wait_for()
                assert ai.call_count==1
                d.screenshot(path='.test-ask.png')
                d.locator('.cite').first.click()
                assert d.locator('#dialogTitle').inner_text()=='主机检修'
                d.locator('[data-act=close]').click()
                d.locator('[data-follow]').first.click()
                d.locator('#question').fill('后来恢复了吗')
                d.locator('#askForm [value=ask]').click()
                d.wait_for_function("document.querySelectorAll('.cite').length===2")
                assert '笔记本突然关机怎么办' in ai.call_args.args[0]
                d.locator('#newAsk').click()
                d.locator('[data-view=all]').click()
                d.locator('.card[data-item="2"]').click()
                d.locator('[data-edit]').click()
                d.locator('#save textarea').fill('钢琴曲演奏技巧与指法')
                d.locator('[name=auto_tag]').uncheck()
                d.locator('[name=private]').check()
                d.locator('#save .primary').click()
                d.locator('dialog').wait_for(state='hidden')
                wait_index()
                with app.db() as c:
                    assert tuple(c.execute('SELECT private,auto_tag FROM items WHERE id=2').fetchone())==(1,0)
                assert not post('knowledge/search',question='种菜怎么补水')['hits']
                post('items/2/delete',submit='1')
                with app.db() as c:
                    assert not c.execute('SELECT * FROM embeddings WHERE item=2').fetchone()
                assert not errors,errors
                b.close()
                print('PASS desktop search, selected sources, citation, follow-up, edit/delete')
        finally:
            app.indexer.shutdown()
            server.close()

if __name__=='__main__':
    main()
