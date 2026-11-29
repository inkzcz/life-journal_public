"""Real production ConfirmHost in isolated loopback browser, no backend writes."""
import argparse,json,re
from pathlib import Path
from urllib.parse import urlsplit

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',type=Path,required=True);p.add_argument('--chromium',default='/usr/bin/chromium');args=p.parse_args();args.output.mkdir(parents=True,exist_ok=False)
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=args.chromium,headless=True,args=['--no-sandbox','--disable-dev-shm-usage'])
        page=browser.new_page(viewport={'width':1440,'height':1000});errors=[];blocked=[]
        page.on('pageerror',lambda e:errors.append(str(e)))
        def guard(route):
            url=urlsplit(route.request.url)
            if url.netloc!='127.0.0.1:5174' or url.path.startswith('/api/'):
                blocked.append(url.path);route.abort()
            else:route.continue_()
        page.route('**/*',guard);page.goto('http://127.0.0.1:5174/preview-writing.html',wait_until='networkidle')
        transformed=page.request.get('http://127.0.0.1:5174/src/writing/WritePage.vue');assert transformed.ok
        router=re.search(r'''from\s*["']([^"']*vue-router[^"']+)["']''',transformed.text());assert router
        host=page.request.get('http://127.0.0.1:5174/src/ui/ConfirmHost.vue');assert host.ok
        confirm_url=re.search(r'''from\s*["']([^"']*/ui/confirm\.ts[^"']*)["']''',host.text());assert confirm_url
        page.evaluate('''async ({routerUrl,confirmUrl})=>{const {createApp,h}=await import('/node_modules/.vite/deps/vue.js');const {createRouter,createMemoryHistory}=await import(routerUrl);const {default:Host}=await import('/src/ui/ConfirmHost.vue');const {confirmAction}=await import(confirmUrl);document.getElementById('app').__vue_app__?.unmount();window.__confirmed=0;window.__declined=0;window.__ask=async()=>{if(await confirmAction('永久删除合成照片：仅历史引用3处，原文件无法恢复；历史文字保留。'))window.__confirmed++;else window.__declined++};window.__confirmRouter=createRouter({history:createMemoryHistory(),routes:[{path:'/:all(.*)*',component:{template:'<div/>'}}]});await window.__confirmRouter.push('/');await window.__confirmRouter.isReady();createApp({render:()=>h('main',{class:'container'},[h('h1','合成资源生命周期确认'),h('button',{onClick:window.__ask},'永久删除合成照片'),h(Host)])}).use(window.__confirmRouter).mount('#app')}''',{'routerUrl':router.group(1),'confirmUrl':confirm_url.group(1)})
        trigger=page.get_by_role('button',name='永久删除合成照片',exact=True);dialog=page.get_by_role('dialog',name='确认操作',exact=True)
        for width in (1440,320):
            page.set_viewport_size({'width':width,'height':1000});trigger.click();dialog.wait_for();assert dialog.locator('input').count()==0
            assert page.evaluate('document.activeElement.textContent')=='取消操作'
            assert '历史文字保留' in dialog.inner_text()
            assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
            page.screenshot(path=str(args.output/f'confirmation-{width}.png'))
            page.keyboard.press('Escape');dialog.wait_for(state='hidden');assert page.evaluate('window.__confirmed')==0
            assert trigger.evaluate('(el)=>document.activeElement===el')
        # Enter starts on the default cancel button, never destructive approval.
        trigger.click();dialog.wait_for();page.keyboard.press('Enter');dialog.wait_for(state='hidden');assert page.evaluate('window.__confirmed')==0
        # Two concurrent identical invocations cannot authorize two mutations.
        page.evaluate('window.__ask();window.__ask()');dialog.wait_for();dialog.get_by_role('button',name='确认操作',exact=True).click();dialog.wait_for(state='hidden')
        assert page.evaluate('window.__confirmed')==1
        trigger.click();dialog.wait_for();page.evaluate("window.__confirmRouter.push('/other')");dialog.wait_for(state='hidden');assert page.evaluate('window.__confirmed')==1
        assert not errors,errors;assert not blocked,blocked
        result={'browser':browser.version,'api_writes':0,'default_cancel':True,'escape_and_enter_cancel':True,'no_text_or_checkbox_challenge':True,'identical_invocations_one_mutation':True,'route_change_cancels':True,'screenshots':sorted(x.name for x in args.output.glob('*.png'))}
        (args.output/'browser-results.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n');print(json.dumps(result));browser.close()
if __name__=='__main__':main()
