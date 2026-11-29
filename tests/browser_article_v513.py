"""Synthetic real WritePage acceptance; loopback Vite only, no real API/model/data."""
import argparse
import json
import re
from pathlib import Path
from urllib.parse import urlsplit


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--chromium', default='/usr/bin/chromium')
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=args.chromium, headless=True,
                                    args=['--no-sandbox', '--disable-dev-shm-usage'])
        page = browser.new_page(viewport={'width': 1440, 'height': 1000})
        errors, blocked = [], []
        page.on('pageerror', lambda error: errors.append(str(error)))
        page.on('dialog', lambda dialog: dialog.accept())

        def guard(route):
            url = urlsplit(route.request.url)
            if url.netloc != '127.0.0.1:5174' or url.path.startswith('/api/'):
                blocked.append(url.path)
                route.abort()
            else:
                route.continue_()
        page.route('**/*', guard)
        page.goto('http://127.0.0.1:5174/preview-writing.html', wait_until='networkidle')
        page.locator('.life-entry-card').first.wait_for()
        transformed = page.request.get('http://127.0.0.1:5174/src/writing/WritePage.vue')
        assert transformed.ok
        router_match = re.search(r"""from\s*["']([^"']*vue-router[^"']+)["']""", transformed.text())
        assert router_match
        page.evaluate('''async (routerUrl) => {
          const {createApp,h}=await import('/node_modules/.vite/deps/vue.js');
          // Use Vite's exact resolved URL: an unversioned duplicate module would
          // create different router injection Symbols from the real component.
          const {createRouter,createMemoryHistory,RouterView}=await import(routerUrl);
          const {default:WritePage}=await import('/src/writing/WritePage.vue');
          const {blankSite}=await import('/src/blog/types.ts');
          document.getElementById('app').__vue_app__?.unmount();
          window.__articleWrites=[]; window.__articleStored=null;
          window.__articleVueErrors=[];
          window.__articleCreateFailure=0;window.__articleUpdateFailure=0;
          window.fetch=async(input,options={})=>{
            const url=new URL(typeof input==='string'?input:input.url,location.origin),path=url.pathname;
            let data,status=200;
            const type={id:'10000000-0000-4000-8000-000000000001',name:'合成文章类型',slug:'life-journal-article',active:true,version:1,revision:1,fields:[]};
            if(path==='/api/auth/csrf')data={csrf_token:'synthetic-browser-token'};
            else if(path==='/api/auth/me')data={username:'synthetic-editor'};
            else if(path==='/api/blog/site')data=blankSite();
            else if(path==='/api/admin/content/types')data=[type];
            else if(path==='/api/admin/content/types/default-article')data=type;
            else if(path==='/api/admin/templates')data=[];
            else if(path==='/api/admin/tags')data={items:[],total:0};
            else if(path==='/api/admin/content/records'&&options.method==='POST'){
              const payload=JSON.parse(options.body);window.__articleWrites.push({method:'POST',payload});
              if(payload.type_id!==type.id||'expected_revision' in payload)throw Error('Invalid creation identity');
              if(window.__articleCreateFailure){status=window.__articleCreateFailure;data={detail:'内容类型不存在'};}
              else{
                if(window.__articleStored)throw Error('Unexpected duplicate creation');
                data={...payload,id:'20000000-0000-4000-8000-000000000002',type_name:type.name,type_active:true,current_type_version:1,fields:[],revision:1,connections:{...payload.connections,incoming:[]}};
                window.__articleStored=structuredClone(data);
              }
            }else if(path==='/api/admin/content/records')data={items:window.__articleStored?[window.__articleStored]:[],total:window.__articleStored?1:0};
            else if(path==='/api/admin/content/records/20000000-0000-4000-8000-000000000002'){
              if(options.method==='PUT'){
                const payload=JSON.parse(options.body);window.__articleWrites.push({method:'PUT',payload});
                if(!window.__articleStored||payload.expected_revision!==window.__articleStored.revision||'type_id' in payload)throw Error('Invalid update identity/revision');
                if(window.__articleUpdateFailure){status=window.__articleUpdateFailure;data={detail:status===404?'记录不存在':'记录版本冲突'};}
                else{data={...window.__articleStored,...payload,revision:window.__articleStored.revision+1};window.__articleStored=structuredClone(data);}
              }else data=window.__articleStored;
            }else throw Error('Unexpected synthetic API path: '+path);
            return new Response(JSON.stringify(data),{status,headers:{'Content-Type':'application/json'}});
          };
          window.__mountArticle=async()=>{
            window.__articleApp?.unmount();document.getElementById('app').innerHTML='';
            window.__articleStored=null;window.__articleWrites=[];window.__articleCreateFailure=0;window.__articleUpdateFailure=0;
            const router=createRouter({history:createMemoryHistory(),routes:[{path:'/write/:id?',component:WritePage}]});
            await router.push('/write');await router.isReady();window.__articleRouter=router;
            window.__articleApp=createApp({render:()=>h(RouterView)}).use(router);
            window.__articleApp.config.errorHandler=(error,instance,info)=>{window.__articleVueErrors.push({message:String(error),component:instance?.$?.type?.__file,info});};
            window.__articleApp.mount('#app');
          };
          await window.__mountArticle();
        }''', router_match.group(1))

        def start(body):
            page.get_by_role('button', name='新建记录', exact=True).click()
            page.get_by_label('记录标题', exact=True).fill('合成类型切换验收文章')
            page.get_by_role('button', name='正文编辑', exact=True).click()
            page.locator('.body-editor').wait_for()
            page.get_by_role('button', name='Markdown 源码', exact=True).click()
            page.get_by_label('记录正文（Markdown）', exact=True).fill(body)

        start('合成普通文章；切换模式必须保留这段正文。')
        assert page.get_by_role('link', name='AI 创作新文章', exact=True).count() == 1
        assert page.evaluate('window.__articleWrites.length') == 0
        page.get_by_role('button', name='基本信息', exact=True).click()
        for mode in ('旅行记录', '日常记录', '旅行记录'):
            page.get_by_role('radio', name=mode, exact=True).check()
        page.get_by_role('button', name='发布文章', exact=True).click()
        page.wait_for_function('window.__articleStored?.status==="published"')
        assert page.evaluate('window.__articleWrites.map(x=>x.method)') == ['POST']
        assert page.evaluate('window.__articleStored.article.travel_enabled') is True
        assert page.evaluate('window.__articleStored.body') == '合成普通文章；切换模式必须保留这段正文。'
        assert page.evaluate('window.__articleRouter.currentRoute.value.path') == '/write/20000000-0000-4000-8000-000000000002'
        assert '记录不存在或已进入回收站' not in page.inner_text('body')
        page.get_by_role('button', name='正文编辑', exact=True).click()
        page.screenshot(path=str(args.output/'01-recording-mode-switch-published-1440.png'), full_page=True)

        # A failed creation retains the unsaved draft and new-record route.
        page.evaluate('window.__mountArticle()')
        assert not page.evaluate('window.__articleVueErrors'), page.evaluate('window.__articleVueErrors')
        start('首次创建失败仍完整保留的合成正文。')
        page.evaluate('window.__articleCreateFailure=404')
        page.get_by_role('button', name='保存文章', exact=True).click()
        page.get_by_text('尚未创建文章记录。', exact=False).first.wait_for()
        assert page.evaluate('window.__articleStored') is None
        assert page.evaluate('window.__articleRouter.currentRoute.value.path') == '/write'
        assert page.get_by_label('记录正文（Markdown）', exact=True).input_value() == '首次创建失败仍完整保留的合成正文。'
        assert '已进入回收站' not in page.inner_text('body')
        page.screenshot(path=str(args.output/'01-create-failure-preserves-draft-1440.png'), full_page=True)
        page.evaluate('window.__articleCreateFailure=0')
        page.get_by_role('button', name='保存文章', exact=True).click()
        page.wait_for_function('window.__articleStored?.revision===1')
        assert page.evaluate('window.__articleWrites.map(x=>x.method)') == ['POST', 'POST']

        # Real 404/409 update protections: no hidden recreate or revision rebase.
        for status in (404, 409):
            page.evaluate('window.__mountArticle()')
            start('合成已存草稿')
            page.get_by_role('button', name='保存文章', exact=True).click()
            page.wait_for_function('window.__articleStored?.revision===1')
            page.get_by_label('记录正文（Markdown）', exact=True).fill('失败后保留当前未保存输入。')
            page.evaluate('(status)=>{window.__articleUpdateFailure=status}', status)
            page.get_by_role('button', name='保存文章', exact=True).click()
            page.wait_for_function('window.__articleWrites.length===2')
            page.get_by_text('记录不存在或已进入回收站' if status==404 else '发生编辑冲突', exact=False).first.wait_for()
            assert page.evaluate('window.__articleStored.revision') == 1
            assert page.evaluate('window.__articleWrites.map(x=>x.method)') == ['POST', 'PUT']
            assert page.get_by_label('记录正文（Markdown）', exact=True).input_value() == '失败后保留当前未保存输入。'

        # Responsive production WritePage, not fabricated editor markup.
        page.evaluate('window.__mountArticle()')
        start('移动端合成正文；保存保留内容。')
        page.get_by_role('button', name='基本信息', exact=True).click()
        page.get_by_role('radio', name='旅行记录', exact=True).check()
        page.get_by_role('button', name='发布文章', exact=True).click()
        page.wait_for_function('window.__articleStored?.status==="published"')
        for width in (390, 320):
            page.set_viewport_size({'width': width, 'height': 1000})
            assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
            page.screenshot(path=str(args.output/f'01-recording-mode-switch-published-{width}.png'), full_page=True)
        assert not blocked, blocked
        assert not errors, errors
        assert not page.evaluate('window.__articleVueErrors'), page.evaluate('window.__articleVueErrors')
        result = {'browser':browser.version, 'production_components':['WritePage','AdminContent','BodyEditor'],
                  'create_mode_switch_publish':True, 'creation_404_diagnostic_and_retained_draft':True,
                  'failed_creation_explicit_retry_is_post':True, 'saved_record_404_409_protections':True,
                  'ai_creation_link_not_evidence_of_model_use':True,
                  'historical_report_root_cause_confirmed':False, 'widths':[1440,390,320],
                  'real_api_calls':0, 'real_model_calls':0, 'unexpected_network':blocked, 'page_errors':errors,
                  'screenshots':sorted(f.name for f in args.output.glob('*.png'))}
        (args.output/'browser-results.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
        print(json.dumps(result,ensure_ascii=False,indent=2))
        browser.close()


if __name__ == '__main__':
    main()
