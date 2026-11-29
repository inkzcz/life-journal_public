"""Real BodyEditor navigation/performance checks, synthetic content, loopback Vite only."""
import argparse
import base64
import io
import json
import platform
import time
from pathlib import Path
from urllib.parse import urlsplit


def fixture(chars, count):
    chunks, hidden_ids = [], []
    kinds = 'lfmsgth'
    paragraph = ('成都 合成旅行段落；只使用虚构测试内容。英文 SEARCH 同段成都。' * 40)
    for i in range(count):
        kind = kinds[i % len(kinds)]
        image_id = f'41000000-0000-4000-8000-{i+1:012x}'
        fields = {'description': '合成卡片备注 成都 SEARCH', 'review': '合成评价，不含真实生活信息'}
        media_id = image_id
        if kind == 't':
            media_id = f'42000000-0000-4000-8000-{i+1:012x}'
            hidden_ids.append(media_id)
            fields.update(image_display='hidden', transport_type='高铁／动车',
                          departure='重庆', destination='成都', departure_at='2026-11-28T15:43+08:00',
                          arrival_at='2026-11-28T17:36+08:00')
        else:
            fields['image_display'] = 'thumbnail' if i % 3 == 0 else 'full'
        entry = {'id': f'43000000-0000-4000-8000-{i+1:012x}', 'kind': kind,
                 'name': ('G8533' if kind == 't' else '合成卡片') + f' {i+1}',
                 'fields': fields, 'media_ids': [media_id]}
        image = {'id': image_id, 'alt': '合成色块图片', 'caption': f'合成图片 {i+1}',
                 'width': 480, 'align': 'center'}
        chunks.extend([
            ('# ' if i % 5 == 0 else '## ') + ('重复章节' if i % 5 == 0 else f'合成段落 {i+1}'),
            paragraph[:max(1, chars // count)],
            ':::lj-media-v1\n' + json.dumps(image, ensure_ascii=False) + '\n:::',
            ':::lj-entry-v1\n' + json.dumps(entry, ensure_ascii=False) + '\n:::',
        ])
    return {'body': '\n\n'.join(chunks), 'prose_chars': chars,
            'ordinary_images': count, 'cards': count, 'hidden_image_ids': hidden_ids}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--chromium', default='/usr/bin/chromium')
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    from PIL import Image
    png = io.BytesIO()
    Image.new('RGB', (64, 40), '#87b99b').save(png, format='PNG')
    image64 = base64.b64encode(png.getvalue()).decode('ascii')
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=args.chromium, headless=True,
                                    args=['--no-sandbox', '--disable-dev-shm-usage'])
        page = browser.new_page(viewport={'width': 1440, 'height': 1000}, has_touch=True)
        errors, blocked, checks, performance = [], [], [], []
        page.on('pageerror', lambda e: errors.append(str(e)))
        page.on('dialog', lambda d: d.accept())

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
        page.evaluate('''async ({image64})=>{
          const {createApp,h,reactive,nextTick}=await import('/node_modules/.vite/deps/vue.js');
          const {default:BodyEditor}=await import('/src/writing/BodyEditor.vue');
          const {blankSite}=await import('/src/blog/types.ts');
          document.getElementById('app').__vue_app__?.unmount();
          window.__navVueErrors=[];window.__navRequests=[];window.__navUpdates=0;
          window.fetch=async(input,options={})=>{
            const path=new URL(typeof input==='string'?input:input.url,location.origin).pathname;
            window.__navRequests.push({path,method:options.method||'GET'});
            let data;
            if(path==='/api/auth/csrf')data={csrf_token:'synthetic-navigation-token'};
            else if(path==='/api/auth/me')data={username:'synthetic-navigation-user'};
            else if(path==='/api/blog/site')data=blankSite();
            else if(/\\/library-media\\/[0-9a-f-]+\\/(thumbnail|preview)$/.test(path)||/\\/media\\/[0-9a-f-]+$/.test(path)){
              const bytes=Uint8Array.from(atob(image64),c=>c.charCodeAt(0));
              return new Response(bytes,{headers:{'Content-Type':'image/png'}});
            }else throw Error('Unexpected navigation synthetic API path '+path);
            return new Response(JSON.stringify(data),{headers:{'Content-Type':'application/json'}});
          };
          window.__mountNavigation=async(fixture)=>{
            window.__navApp?.unmount();await nextTick();document.getElementById('app').innerHTML='';
            window.__navRequests=[];window.__navUpdates=0;
            const state=reactive({body:fixture.body,format:2,theme:'light',recordId:'44000000-0000-4000-8000-000000000001'});
            window.__navState=state;
            window.__navApp=createApp({render:()=>h('main',{class:'blog lj-theme', 'data-mode':state.theme,
              style:'max-width:1600px;margin:20px auto;padding:12px;box-sizing:border-box;--bg:#fff;--paper:#fff;--surface:#fff;--ink:#20372a;--muted:#567363;--line:#a8c6b4;--accent:#286d4a'},[
              h('h1','合成旅行长文 · 真实正文编辑器导航验收'),
              h('p','仅合成文字及色块图片；导航不保存文章、不调用外部服务。'),
              h(BodyEditor,{modelValue:state.body,format:state.format,recordId:state.recordId,recordDate:'2026-11-28',
                'onUpdate:modelValue':value=>{state.body=value;window.__navUpdates++},
                'onUpdate:format':value=>state.format=value})
            ])});
            window.__navApp.config.errorHandler=(error,instance,info)=>window.__navVueErrors.push({message:String(error),component:instance?.$?.type?.__file,info});
            window.__navApp.mount('#app');await nextTick();
          };
        }''', {'image64': image64})
        cdp = page.context.new_cdp_session(page)
        cdp.send('Performance.enable')

        def metrics():
            values = {r['name']: r['value'] for r in cdp.send('Performance.getMetrics')['metrics']}
            dom = cdp.send('Memory.getDOMCounters')
            return {'js_heap_used_bytes': values.get('JSHeapUsedSize'),
                    'nodes': dom['nodes'], 'event_listeners': dom['jsEventListeners'],
                    'documents': dom['documents'], 'layout_count': values.get('LayoutCount')}

        def settle():
            page.evaluate('()=>new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)))')

        def panel(name, opened):
            button = page.get_by_role('button', name=name, exact=True)
            if (button.get_attribute('aria-expanded') == 'true') != opened:
                button.click()
                settle()

        def mount(data):
            start = time.perf_counter()
            page.evaluate('fixture=>window.__mountNavigation(fixture)', data)
            page.locator('.tiptap').wait_for()
            page.wait_for_function('(n)=>document.querySelectorAll(".tiptap .life-entry-card").length===n', arg=data['cards'])
            page.wait_for_function('document.querySelector(".body-navigation")')
            settle()
            return round((time.perf_counter()-start)*1000, 2)

        def input_sample(label):
            editor = page.locator('.tiptap')
            editor.click(position={'x': 8, 'y': 10})
            editor.press('Control+End')
            # The fixture ends in an atomic card. Start a real editable paragraph
            # before measuring ordinary text entry, as a user does with Enter.
            editor.press('Enter')
            start = time.perf_counter()
            editor.press_sequentially(label)
            page.wait_for_function('(label)=>window.__navState.body.includes(label)', arg=label)
            settle()
            return round((time.perf_counter()-start)*1000, 2)

        ordinary = fixture(5000, 20)
        initial_ms = mount(ordinary)
        assert page.locator('.tiptap .life-entry-card').count() == 20
        panel('正文大纲', True)
        panel('全文缩略图', True)
        page.locator('.minimap-surface g[data-entry-kind]').first.wait_for()
        original = page.evaluate('window.__navState.body')
        before_updates = page.evaluate('window.__navUpdates')
        assert page.locator('.body-outline .outline-target').count() >= 40
        duplicated = page.locator('.body-outline .outline-target').filter(has_text='重复章节')
        assert duplicated.count() == 4
        duplicated.nth(1).click()
        page.wait_for_function('Number(document.querySelector(".minimap-surface").getAttribute("aria-valuenow"))>0')
        first_current = page.locator('.body-outline [aria-current=location]').get_attribute('title')
        checks.append({'duplicate_heading_independent_position': True, 'current': first_current})
        page.get_by_role('button', name='收起全部', exact=True).click()
        assert page.locator('.body-outline .outline-target').count() < 40
        page.screenshot(path=str(args.output/'17-outline-collapse-1440.png'))
        page.get_by_role('button', name='展开全部', exact=True).click()
        page.locator('.body-outline .outline-target').filter(has_text='G8533').first.click()
        assert page.locator('.body-outline [aria-current=location]').count() == 1
        page.screenshot(path=str(args.output/'18-card-navigation-1440.png'))

        # Search actual rendered text and fields, never UUID or internal JSON keys.
        page.get_by_role('button', name='搜索正文', exact=True).click()
        search = page.get_by_role('searchbox', name='正文关键词', exact=True)
        search.fill('成都')
        page.wait_for_function('Number(document.querySelector(".body-search output").textContent.split("/")[1])>0')
        page.locator('.navigation-current-match').first.wait_for()
        page.locator('.map-result,.map-current-result').first.wait_for(state='attached')
        assert page.locator('.map-current-result').evaluate('el=>parseFloat(getComputedStyle(el).strokeWidth)>0')
        page.screenshot(path=str(args.output/'19-search-highlight-minimap-1440.png'))
        results = int(page.locator('.body-search output').inner_text().split('/')[1])
        assert results > 20
        page.get_by_role('button', name='下一处', exact=True).click()
        assert page.locator('.body-search output').inner_text().startswith('2 /')
        search.fill('image_display')
        page.wait_for_function('document.querySelector(".body-search output").textContent.trim()==="0 / 0"')
        search.fill('43000000-0000-4000-8000-000000000001')
        page.wait_for_function('document.querySelector(".body-search output").textContent.trim()==="0 / 0"')
        page.get_by_role('button', name='关闭搜索', exact=True).click()
        assert page.locator('.navigation-current-match,.map-result,.map-current-result').count() == 0
        assert page.evaluate('window.__navState.body') == original
        assert page.evaluate('window.__navUpdates') == before_updates

        # Click, mouse drag, keyboard and touch-pointer cancellation on real geometry.
        surface = page.locator('.minimap-surface')
        surface.scroll_into_view_if_needed()
        box = surface.bounding_box()
        surface.click(position={'x': box['width']/2, 'y': box['height']*.8})
        settle()
        clicked = int(surface.get_attribute('aria-valuenow'))
        assert clicked > 50
        page.mouse.move(box['x']+box['width']/2, box['y']+box['height']*.8)
        page.mouse.down()
        page.mouse.move(box['x']+box['width']/2, box['y']+box['height']*.25, steps=5)
        page.mouse.up()
        settle()
        dragged = int(surface.get_attribute('aria-valuenow'))
        assert dragged < clicked
        page.screenshot(path=str(args.output/'23-minimap-drag-1440.png'))
        surface.focus()
        surface.press('End')
        assert int(surface.get_attribute('aria-valuenow')) >= 95
        surface.press('Home')
        assert int(surface.get_attribute('aria-valuenow')) <= 5
        cdp.send('Input.dispatchTouchEvent', {'type':'touchStart','touchPoints':[{'x':box['x']+10,'y':box['y']+30}]})
        cdp.send('Input.dispatchTouchEvent', {'type':'touchMove','touchPoints':[{'x':box['x']+10,'y':box['y']+60}]})
        cdp.send('Input.dispatchTouchEvent', {'type':'touchCancel','touchPoints':[]})
        checks.append({'mouse_click_percent':clicked,'mouse_drag_percent':dragged,'keyboard_home_end':True,'touch_pointer_cancel':True})
        assert page.evaluate('window.__navState.body') == original
        assert page.evaluate('window.__navUpdates') == before_updates
        assert page.locator('.body-minimap g[data-entry-kind=t] image').count() == 0
        requests = page.evaluate('window.__navRequests')
        assert not any(mid in r['path'] for mid in ordinary['hidden_image_ids'] for r in requests)

        # Six viewport widths with independently controllable side panels.
        for width in (1920,1440,1024,768,390,320):
            page.set_viewport_size({'width':width,'height':1000})
            panel('正文大纲', True)
            panel('全文缩略图', True)
            settle()
            assert page.evaluate('document.documentElement.scrollWidth<=innerWidth'), width
            assert page.locator('.minimap-viewport').evaluate('el=>{const r=el.getBoundingClientRect(),p=el.parentElement.getBoundingClientRect();return r.height>=16&&r.top>=p.top-1&&r.bottom<=p.bottom+3}'), width
            page.screenshot(path=str(args.output/f'20-navigation-layout-{width}.png'))
            panel('正文大纲', False)
            assert page.locator('.body-outline').count() == 0
            assert page.locator('.body-minimap').count() == 1
            panel('全文缩略图', False)
            assert page.locator('.body-minimap').count() == 0
            checks.append({'width':width,'no_horizontal_overflow':True,'independent_panels':True})

        # Source layout uses real textarea wrapping and temporary overlay highlights.
        page.set_viewport_size({'width':1440,'height':1000})
        page.get_by_role('button',name='Markdown 源码',exact=True).click()
        source=page.get_by_label('记录正文（Markdown）',exact=True)
        source.wait_for()
        panel('正文大纲', True)
        panel('全文缩略图', True)
        page.get_by_role('button',name='搜索正文',exact=True).click()
        page.get_by_role('searchbox',name='正文关键词',exact=True).fill('SEARCH')
        page.locator('.source-search-overlay mark').first.wait_for()
        assert '源码实际换行映射' in page.inner_text('body')
        assert source.input_value() == original
        page.screenshot(path=str(args.output/'27-markdown-navigation-1440.png'))
        page.get_by_role('button',name='关闭搜索',exact=True).click()
        page.get_by_role('button',name='可视化编辑',exact=True).click()
        page.locator('.tiptap').wait_for()
        assert page.evaluate('window.__navState.body') == original
        checks.append({'source_visual_switch_no_body_mutation':True,'source_search_overlay':True})

        for theme,width,palette in (
            ('dark',1440,{'--bg':'#16231d','--paper':'#1d3026','--surface':'#223b2e','--ink':'#e4f1e9','--muted':'#aacbb8','--line':'#547563','--accent':'#a7dfb8'}),
            ('custom',320,{'--bg':'#fff7e8','--paper':'#fffaf0','--surface':'#fff3dd','--ink':'#49301d','--muted':'#806244','--line':'#c4a17b','--accent':'#9a551f'}),
        ):
            page.set_viewport_size({'width':width,'height':1000})
            panel('正文大纲',True)
            panel('全文缩略图',True)
            page.evaluate('''({theme,palette})=>{
              const root=document.querySelector('main.blog');root.dataset.mode=theme==='dark'?'dark':'light';
              for(const [key,value]of Object.entries(palette))root.style.setProperty(key,value);
            }''',{'theme':theme,'palette':palette})
            settle()
            assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
            page.screenshot(path=str(args.output/f'32-navigation-{theme}-{width}.png'))
        page.set_viewport_size({'width':1440,'height':1000})

        # Actual timings and CDP memory/listener counts, not estimated FPS.
        for chars,count in ((5000,20),(20000,100),(50000,200)):
            print(f'Performance fixture: {chars} prose characters, {count} images/cards',flush=True)
            data=fixture(chars,count)
            open_ms=mount(data)
            panel('正文大纲',False)
            panel('全文缩略图',False)
            before=metrics()
            off_ms=input_sample('关闭缩略图输入校验')
            panel('全文缩略图',True)
            page.locator('.minimap-surface g[data-entry-kind]').first.wait_for()
            on_ms=input_sample('开启缩略图输入校验')
            start=time.perf_counter()
            page.get_by_role('button',name='搜索正文',exact=True).click()
            page.get_by_role('searchbox',name='正文关键词',exact=True).fill('成都')
            page.wait_for_function('Number(document.querySelector(".body-search output").textContent.split("/")[1])>0')
            search_ms=round((time.perf_counter()-start)*1000,2)
            page.get_by_role('button',name='关闭搜索',exact=True).click()
            for _ in range(10):
                panel('全文缩略图',False)
                panel('全文缩略图',True)
            cdp.send('HeapProfiler.collectGarbage')
            settle()
            after=metrics()
            assert after['event_listeners'] <= before['event_listeners']+30,(before,after)
            assert not page.evaluate('window.__navVueErrors'),page.evaluate('window.__navVueErrors')
            performance.append({**{k:v for k,v in data.items() if k not in ('body','hidden_image_ids')},
                'source_characters':len(data['body']),'warm_module_initial_open_ms':open_ms,
                'input_ack_two_frames_minimap_off_ms':off_ms,'input_ack_two_frames_minimap_on_ms':on_ms,
                'search_visible_results_ms':search_ms,'before':before,'after_10_panel_cycles_and_gc':after,
                'panel_listener_growth_bounded':True})
            if chars==50000:
                panel('正文大纲',True)
                page.screenshot(path=str(args.output/'31-long-travel-50000-200-1440.png'))
        assert not errors,errors
        assert not blocked,blocked
        assert not page.evaluate('window.__navVueErrors'),page.evaluate('window.__navVueErrors')
        result={'browser':browser.version,'platform':platform.platform(),'processor':platform.machine(),
            'fixture_is_synthetic':True,'real_api_calls':0,'external_services':0,'checks':checks,
            'ordinary_warm_initial_open_ms':initial_ms,'performance':performance,
            'performance_boundary':'Warm module cache, headless Chromium; input timings include Playwright scheduling and two animation frames, not human device latency or FPS.',
            'errors':errors,'blocked_requests':blocked,'screenshots':sorted(f.name for f in args.output.glob('*.png'))}
        (args.output/'performance.json').write_text(json.dumps({'browser':browser.version,'platform':platform.platform(),'measurements':performance,'boundary':result['performance_boundary']},ensure_ascii=False,indent=2)+'\n')
        (args.output/'browser-results.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
        print(json.dumps(result,ensure_ascii=False,indent=2))
        browser.close()


if __name__=='__main__':
    main()
