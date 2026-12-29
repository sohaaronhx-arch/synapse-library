"""Optional Playwright and Chromium. All data and browser profiles are disposable."""
import os,json,sys,tempfile,subprocess,shutil
from pathlib import Path
from urllib.parse import urlsplit
from playwright.sync_api import sync_playwright,expect

def run():
    root=Path(__file__).resolve().parent
    with tempfile.TemporaryDirectory() as td, sync_playwright() as pw:
        d=Path(td);home=d/'测试 界面'
        browser=pw.chromium.launch(headless=True,executable_path=os.environ.get("CHROMIUM"))
        results={'chromium':browser.version,'events':[]}
        errors=[]
        for cycle in range(2):
            app=(root/'dist/Synapse.pyz')
            cmd=[str(app)] if app.exists() else ['-m','synext.desk']
            proc=subprocess.Popen([sys.executable,'-B','-X','utf8',*cmd,'--no-open','--home',str(home)],cwd=root,stdout=subprocess.PIPE,env=dict(os.environ,HOME=str(d),USERPROFILE=str(d)))
            try:
                url=proc.stdout.readline().decode().strip()
                assert urlsplit(url).hostname=='127.0.0.1'
                p=browser.new_page(viewport={'width':1240,'height':900})
                p.on('pageerror',lambda x:errors.append(str(x)))
                p.on('dialog',lambda x:x.accept('样本标签纠正') if x.type=='prompt' else x.accept())
                p.route('**/*',lambda r:r.continue_() if urlsplit(r.request.url).netloc==urlsplit(url).netloc else r.abort())
                p.set_default_timeout(9500)
                p.goto(url)
                def see(key,body):expect(p.locator('#'+key)).to_contain_text(body,timeout=8500)
                def nav(key):
                    p.click('nav [data-page='+key+']')
                    p.wait_for_selector('#'+key)
                    if key=='transfer':expect(p.locator('#action12')).to_have_value('move')
                def start(kind,path='',source='',pin=''):
                    p.select_option('#action12',kind)
                    if path:p.fill('#target12',str(path))
                    if source:p.fill('#origin12',str(source))
                    if pin:p.fill('#hash12',pin)
                    p.check('#consent12')
                    p.click('#preview12')
                def confirm(kind):
                    p.wait_for_selector('#prepare12')
                    p.click('#prepare12')
                    see('lifeResult','核验通过')
                    with p.expect_navigation(wait_until='load'):p.click('#switch12')
                    p.wait_for_selector('#ask')
                    results['events'].append(kind)
                def ask(text,answer):
                    nav('ask');p.fill('#question',text);p.click('#askForm button.primary')
                    see('answer',answer)
                def capture(name):
                    if not os.environ.get('SYN_SCREENSHOTS'):return
                    assert not p.locator('#newSecret').is_visible()
                    p.evaluate('document.fonts.ready')
                    p.evaluate('window.scrollTo(0,0)')
                    assert p.evaluate('document.documentElement.scrollWidth<=innerWidth'),name
                    out=Path(os.environ['SYN_SCREENSHOTS'])/(name+'.png')
                    p.screenshot(path=str(out),animations='disabled')
                if cycle==0:
                    see('rev','未连接')
                    assert not list(home.rglob('block.db'))
                    p.set_viewport_size({'width':390,'height':844})
                    assert p.evaluate('document.documentElement.scrollWidth<=innerWidth')
                    p.set_viewport_size({'width':1240,'height':900})
                    start('new',d/'first');confirm('new')
                    see('rev','版本 0')
                    capture('01-query')
                    nav('write');capture('02-write')
                    for field,text in dict(entity='银杯',aliases='silver cup',relation='颜色',value='蓝色',src='station',body='样本 #12 观测',capture='twelve',receipt='twelve').items():
                        p.fill('#inputForm [name='+field+']',text)
                    p.check('#inputForm [name=checked]');p.click('#save')
                    see('records','银杯');capture('03-records')
                    ask('What colour is silver cup?','蓝色')
                    nav('learn');capture('04-rules')
                    p.click('#gridQuery button');expect(p.locator('#gridResult')).not_to_be_empty()
                    nav('backup');capture('05-backup')
                    p.click('#copy button');see('snapshot','manifest_sha256')
                    full=json.loads(p.inner_text('#snapshot').split('\n',1)[1])
                    p.fill('#time','42');p.click('#clock button')
                    see('rev','版本 '+str(full['end'][0]+1))
                    p.click('#copy button')
                    expect(p.locator('#snapshot')).not_to_contain_text(full['manifest_sha256'])
                    inc=json.loads(p.inner_text('#snapshot').split('\n',1)[1])
                    assert inc['base']==full['end']
                    nav('transfer');capture('06-migration')
                    start('restore',d/'wrong',inc['manifest'],'0'*64)
                    see('lifeResult','未切换')
                    assert not (d/'wrong').exists()
                    start('restore',d/'restored',inc['manifest'],inc['manifest_sha256']);confirm('full+delta')
                    see('rev','版本 '+str(inc['end'][0]))
                    ask('银杯是什么颜色？','蓝色')
                    nav('transfer');start('move',d/'moved');confirm('move')
                    nav('transfer');start('rollback');confirm('rollback')
                    nav('transfer');start('open',source=d/'moved'/'block.db');confirm('open')
                    nav('backup');see('metrics',str(d/'moved'))
                    assert p.input_value('#after')=='0'
                else:
                    ask('银杯是什么颜色？','蓝色');results['events'].append('restart')
                    p.click('#visit')
                    for i in range(12):
                        p.click('#advance');see('step',str(i+1)+' / 12')
                    nav('backup');p.click('#copy button');see('snapshot','.kcr')
                    p.select_option('#workspace','library')
                    see('rev','版本 '+str(inc['end'][0]))
                    assert p.input_value('#after')=='0'
                    results['events'].append('tour12+reset')
                    nav('access');see('grantList','暂无授权')
                    p.fill('#agentName','样本整理助手');p.select_option('#level','4')
                    p.select_option('#agentTTL','0');p.click('#saveGrant')
                    see('grantList','已授权')
                    key=p.inner_text('#secret')
                    assert len(key)==43
                    address=p.inner_text('#agentAddress')
                    def agent(op,code=200,**kwargs):
                        r=p.request.post(address,headers={'Authorization':'Bearer '+key},
                            data=dict(protocol='SYN-AUTH/1',op=op,**kwargs))
                        assert r.status==code,(r.status,r.json().get('error'))
                        return r.json()
                    p.click('#forgetKey');assert not p.inner_text('#secret')
                    capture('07-access')
                    p.set_viewport_size({'width':390,'height':844})
                    capture('08-mobile')
                    p.set_viewport_size({'width':1240,'height':900})
                    h=agent('status')['revision']
                    r=agent('add',record=dict(entity='铜尺',relation='长度',value='003.0000',body='原始读数',source='样本'),revision=h,request_id='a')
                    agent('verify',id=r['result']['ids'][0],reason='请核对原件',revision=r['revision'],request_id='v')
                    p.click('#reloadGrants');see('requests','核对原件')
                    p.click('#requests button');see('trace','003.0000');p.click('#dismiss')
                    p.get_by_role('button',name='调整或重新绑定').click()
                    p.select_option('#level','1');p.click('#saveGrant');p.wait_for_selector('#newSecret')
                    agent('status',401)
                    key=p.inner_text('#secret')
                    p.click('#forgetKey')
                    agent('add',403)
                    p.locator('#grantList').get_by_role('button',name='撤销',exact=True).click()
                    see('grantList','已撤销');agent('status',401)
                    results['events'].append('grant + candidate + verification inbox + rotate + revoke')
                    nav('shelf')
                    p.locator('#records article').filter(has_text='银杯').get_by_role('button').first.click()
                    p.get_by_role('button',name='修正版本').click()
                    for field,text in dict(value='绿色',src='lab2',body='修正标签',capture='z2',receipt='z2').items():
                        p.fill('#inputForm [name='+field+']',text)
                    p.check('#inputForm [name=checked]');p.click('#save');see('records','绿色')
                    ask('银杯是什么颜色？','绿色')
                    nav('shelf')
                    p.locator('#records article').filter(has_text='绿色').get_by_role('button').first.click()
                    p.locator('#actions').get_by_role('button',name='撤回',exact=True).click()
                    see('records','已撤回')
                    ask('银杯是什么颜色？','暂无有效证据')
                    assert '绿色' not in p.locator('#answer .value').inner_text()
                    results['events'].append('human replace and withdraw')
                    nav('transfer')
                    p.select_option('#index13','light')
                    p.fill('#target12',str(d/'light'))
                    p.check('#consent12');p.click('#preview12')
                    see('lifeResult','全文索引 → 轻量模式');confirm('explicit light')
                    nav('transfer');see('libSummary','轻量模式')
                    start('move',d/'light2');confirm('preserved light')
                    nav('transfer');see('libSummary','轻量模式')
                p.click('#quit');assert proc.wait(timeout=6)==0
                p.close()
            except BaseException:
                print('UI error',errors,p.locator('#notice').inner_text()[:200],file=sys.stderr)
                raise
            finally:
                if proc.poll() is None:proc.kill();proc.wait()
        browser.close()
        assert not errors
        return dict(results,page_errors=0)
if __name__=='__main__':
    if not __debug__:raise RuntimeError('enable assertions')
    print(json.dumps(run()))
