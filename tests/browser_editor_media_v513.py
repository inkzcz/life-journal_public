"""Real inline media component in Chromium with synthetic in-memory API responses.

The browser never contacts a database, NAS or outside service. Separate pytest
coverage exercises the real PostgreSQL/SQLite reference and file lifecycle.
"""
import argparse
import base64
import io
import json
from pathlib import Path
from urllib.parse import urlsplit


SCREENSHOTS = [
    'v513-media-1440-info.png',
    'v513-media-320-dark-shared.png',
    'v513-media-1440-history.png',
    'v513-media-320-dark-trash.png',
    'v513-media-320-dark-failure.png',
    'v513-media-1440-draft-preserved.png',
]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--chromium', default='/usr/bin/chromium')
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    from PIL import Image, ImageDraw
    picture = Image.new('RGB', (320, 180), '#c9e2d4')
    draw = ImageDraw.Draw(picture)
    draw.rectangle((14, 14, 306, 166), outline='#416858', width=3)
    draw.text((38, 70), 'SYNTHETIC TICKET - NO PERSONAL DATA', fill='#233b2f')
    encoded = io.BytesIO()
    picture.save(encoded, format='PNG')
    preview = base64.b64encode(encoded.getvalue()).decode('ascii')
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=args.chromium, headless=True,
                                    args=['--no-sandbox', '--disable-dev-shm-usage'])
        page = browser.new_page(viewport={'width': 1440, 'height': 1000})
        errors, blocked, checks = [], [], []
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
        page.evaluate('''async ({preview}) => {
          const {createApp,h,reactive}=await import('/node_modules/.vite/deps/vue.js');
          const {default:Media}=await import('/src/writing/EditorMediaActions.vue');
          document.getElementById('app').__vue_app__?.unmount();
          const ID='21111111-1111-4111-8111-111111111111';
          window.__mediaCalls=[];
          window.fetch=async(input,options={})=>{
            const path=new URL(typeof input==='string'?input:input.url,location.origin).pathname;
            window.__mediaCalls.push({path,method:options.method||'GET'});
            const scene=window.__mediaScene;
            let data,status=200;
            if(path==='/api/auth/csrf')data={csrf_token:'synthetic-media-browser-token'};
            else if(path.includes('/library-media/')&&path.endsWith('/thumbnail')){
              const bytes=Uint8Array.from(atob(preview),c=>c.charCodeAt(0));return new Response(bytes,{headers:{'Content-Type':'image/png'}});
            }else if(path==='/api/admin/archive/media/'+ID){
              if(options.method==='DELETE'){
                if(JSON.parse(options.body).expected_revision!==7)throw Error('Missing exact media revision');
                if(scene.mode==='failure'){status=409;data={detail:'合成并发保护：图片新增了引用，未删除'};}
                else {scene.serverDeleted=true;data={ok:true};if(scene.mode==='uncertain')throw new TypeError('synthetic response interruption');}
              }else if(scene.serverDeleted){status=404;data={detail:'图片不存在'};}
              else {
                const usage=(category,id='other')=>({id,title:'合成保护文章',kind:scene.mode==='hidden'?'卡片图片':'正文',category,revision:category==='history'?3:undefined});
                const usages=scene.mode==='shared'?[usage('current')]:scene.mode==='history'?[usage('history')]:scene.mode==='trash'?[usage('trash')]:scene.mode==='hidden'?[usage('current','current')]:[];
                data={id:ID,filename:'synthetic-ticket.png',title:'合成交通票据',width:24,height:16,size:1200,alt:'虚构测试图',revision:7,usages};
              }
            }else if(path==='/api/admin/archive/media-trash/'+ID)data={revision:8,purge_operation_id:null};
            else if(path==='/api/admin/archive/media-trash/actions'){
              if(JSON.parse(options.body).action!=='restore')throw Error('Unexpected physical media action');
              scene.serverDeleted=false;data={items:[{state:'restored'}]};
            }else throw Error('Unexpected synthetic media API path '+path);
            return new Response(JSON.stringify(data),{status,headers:{'Content-Type':'application/json'}});
          };
          window.__mountMedia=(mode)=>{
            window.__mediaApp?.unmount();document.getElementById('app').innerHTML='';window.__mediaCalls=[];
            const scene=reactive({mode,title:'尚未保存的合成文章标题',notes:'保留全部未保存备注',body:'合成开头 [selected-image] 合成结尾',locked:false,serverDeleted:false,deletions:0});
            window.__mediaScene=scene;
            const props={mediaId:ID,recordId:'current',captureDraft:()=>JSON.stringify([scene.title,scene.notes,scene.body]),canRemoveReference:()=>scene.body.includes('[selected-image]'),removeReference:()=>{if(mode==='commit-failure')return false;scene.body=scene.body.replace('[selected-image]','');return true},onPending:value=>scene.locked=value,onDeleted:()=>scene.deletions++};
            window.__mediaApp=createApp({render:()=>h('main',{style:'max-width:900px;margin:32px auto;padding:16px;box-sizing:border-box'},[
              h('h1','文章编辑 · 媒体管理合成验收'),h('p','实际生产图片操作组件；API 为合成测试响应，不使用真实文章或照片。'),
              h('label',['文章标题',h('input',{value:scene.title,disabled:scene.locked,onInput:e=>scene.title=e.target.value})]),
              h('label',['未保存备注',h('input',{value:scene.notes,disabled:scene.locked,onInput:e=>scene.notes=e.target.value})]),
              h('label',['当前正文草稿',h('textarea',{rows:5,value:scene.body,disabled:scene.locked,onInput:e=>scene.body=e.target.value})]),
              h('p',mode==='hidden'?'交通卡片图片已隐藏，media_ids 仍然保留。':'当前选中正文图片，仅移除选中位置不会删除原图。'),
              h(Media,{...props,disabled:scene.locked,draftOccurrences:scene.body.includes('[selected-image]')?(mode==='multiple'?3:1):0})
            ])});window.__mediaApp.mount('#app');
          };window.__mountMedia('draft');
        }''', {'preview': preview})

        def scenario(mode, width=1440, dark=False):
            page.set_viewport_size({'width': width, 'height': 1000})
            page.evaluate('''({mode,dark})=>{document.documentElement.dataset.mode=dark?'dark':'light';document.documentElement.style.setProperty('--ui-card',dark?'#202a26':'#ffffff');document.documentElement.style.setProperty('--ui-ink',dark?'#e6efe8':'#233b2f');document.documentElement.style.setProperty('--ui-line',dark?'#65776d':'#b9cbbf');window.__mountMedia(mode)}''', {'mode': mode, 'dark': dark})
            page.get_by_role('button', name='图片操作', exact=True).click()
            page.get_by_role('button', name='图片信息与媒体库删除', exact=True).click()
            page.get_by_role('dialog', name='图片信息与删除确认').wait_for()
            page.get_by_role('heading', name='合成交通票据', exact=True).wait_for()
            page.get_by_role('dialog').locator('img').wait_for()
            page.get_by_role('dialog').locator('img').evaluate('el=>el.decode()')
            assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
            assert page.get_by_role('dialog').evaluate('el=>el.scrollWidth<=el.clientWidth+1')
            assert page.evaluate('window.__mediaScene.body') == '合成开头 [selected-image] 合成结尾'

        def snapshot():
            return page.evaluate('({title:window.__mediaScene.title,notes:window.__mediaScene.notes,body:window.__mediaScene.body})')

        def delete():
            assert page.locator('.editor-media-dialog input[type=checkbox]').count()==0
            assert page.get_by_role('button',name='移入媒体回收站',exact=True).is_enabled()
            page.get_by_role('button', name='移入媒体回收站', exact=True).click()

        scenario('draft')
        page.screenshot(path=str(args.output / SCREENSHOTS[0]), full_page=True)
        assert page.get_by_role('dialog').inner_text().find('软删除，不是永久删除') >= 0
        checks.append('real component information/menu and explicit soft-delete semantics')

        for mode, width, dark, filename in [
            ('shared', 320, True, SCREENSHOTS[1]),
            ('history', 1440, False, SCREENSHOTS[2]),
            ('trash', 320, True, SCREENSHOTS[3]),
            ('hidden', 320, True, None),
            ('multiple', 1440, False, None),
        ]:
            scenario(mode, width, dark)
            assert page.get_by_role('button', name='移入媒体回收站', exact=True).count() == 0
            assert page.evaluate('window.__mediaCalls.every(c=>c.method==="GET")')
            if filename:
                page.screenshot(path=str(args.output / filename), full_page=True)
            checks.append(mode + ': server protection or remaining draft occurrences prevent media deletion')

        scenario('failure', 320, True)
        before = snapshot()
        delete()
        page.get_by_role('alert').filter(has_text='合成并发保护').wait_for()
        assert snapshot() == before
        assert page.evaluate('!window.__mediaScene.serverDeleted && window.__mediaScene.deletions===0 && !window.__mediaScene.locked')
        page.screenshot(path=str(args.output / SCREENSHOTS[4]), full_page=True)
        checks.append('final server conflict preserves all draft fields and reports failure')

        for mode in ('commit-failure', 'uncertain'):
            scenario(mode)
            before = snapshot()
            delete()
            page.get_by_role('dialog').get_by_role('status').filter(has_text='图片已恢复为可用状态').wait_for()
            assert snapshot() == before
            assert page.evaluate('!window.__mediaScene.serverDeleted && window.__mediaScene.deletions===0 && !window.__mediaScene.locked')
            assert page.evaluate('window.__mediaCalls.some(c=>c.path.endsWith("/media-trash/actions") && c.method==="POST")')
            checks.append(mode + ': existing restore route compensates without losing draft')

        scenario('draft')
        before = snapshot()
        delete()
        page.wait_for_function('window.__mediaScene.deletions===1 && !window.__mediaScene.locked')
        after = snapshot()
        assert after['title'] == before['title'] and after['notes'] == before['notes']
        assert after['body'] == '合成开头  合成结尾'
        assert page.evaluate('window.__mediaScene.serverDeleted')
        assert page.evaluate('window.__mediaCalls.filter(c=>c.method==="DELETE").length') == 1
        assert page.evaluate('window.__mediaCalls.every(c=>!c.path.includes("/content/records"))')
        page.screenshot(path=str(args.output / SCREENSHOTS[5]), full_page=True)
        checks.append('successful soft-delete removes only selected reference and preserves other unsaved fields, no article save')

        assert not blocked, blocked
        assert not errors, errors
        result = {'browser': browser.version, 'api': 'synthetic in-memory responses only; real database safety is tested separately',
                  'checks': checks, 'widths': [1440, 320], 'dark_theme': True,
                  'external_or_real_api_requests': 0, 'errors': errors, 'screenshots': SCREENSHOTS}
        (args.output / 'browser-results.json').write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n')
        print(json.dumps(result, ensure_ascii=False, indent=2))
        browser.close()


if __name__ == '__main__':
    main()
