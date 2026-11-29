"""v5.1.13 real card/form Chromium acceptance with synthetic, memory-only media."""
import argparse
import json
import re
from pathlib import Path
from urllib.parse import urlsplit


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--chromium',default='/usr/bin/chromium')
    args=parser.parse_args();args.output.mkdir(parents=True,exist_ok=False)
    from playwright.sync_api import sync_playwright
    checks=[];errors=[];blocked=[]
    with sync_playwright() as p:
        browser=p.chromium.launch(executable_path=args.chromium,headless=True,args=['--no-sandbox','--disable-dev-shm-usage'])
        page=browser.new_page(viewport={'width':1440,'height':1100})
        page.on('pageerror',lambda error:errors.append(str(error)))
        def guard(route):
            target=urlsplit(route.request.url)
            if target.netloc!='127.0.0.1:5174' or target.path.startswith('/api/'):
                blocked.append(target.path);route.abort()
            elif target.path=='/v513-cards-preview.html':
                route.fulfill(status=200,content_type='text/html',body="<!doctype html><html lang='zh-CN'><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'><body><div id='app'></div><script type='module'>import '/src/ui/tokens.css';import '/src/style.css';import '/src/ui/editor.css';import '/src/ui/reader.css';import '/src/blog/themes.css';</script></body></html>")
            else:route.continue_()
        page.route('**/*',guard)
        page.goto('http://127.0.0.1:5174/v513-cards-preview.html',wait_until='networkidle')
        page.evaluate('''async()=>{
          document.documentElement.classList.add('lj-theme');document.documentElement.dataset.theme='modern';
          const {createApp,h,reactive,provide,nextTick}=await import('/node_modules/.vite/deps/vue.js');
          const {default:EntryForm}=await import('/src/writing/EntryForm.vue');
          const {default:EntryCard}=await import('/src/writing/EntryCard.vue');
          const {default:InlineMedia}=await import('/src/reading/InlineMedia.vue');
          const {default:Defaults}=await import('/src/presentation/CardImageDefaultsPanel.vue');
          const {entryImageContextKey}=await import('/src/writing/entryImageContext.ts');
          const {blankEntry,entryNames}=await import('/src/writing/entries.ts');
          const {defaultCardImages,cardImageDefaults}=await import('/src/writing/imagePreferences.ts');
          const canvas=document.createElement('canvas');canvas.width=120;canvas.height=80;
          const ctx=canvas.getContext('2d');ctx.fillStyle='#80b7a1';ctx.fillRect(0,0,120,80);ctx.fillStyle='#faf6df';ctx.fillRect(12,16,42,48);ctx.fillStyle='#375b82';ctx.fillRect(65,25,42,40);
          const blob=await new Promise(resolve=>canvas.toBlob(resolve,'image/png'));
          window.__cardBlob=blob;window.__imageFetches=[];window.__unexpectedCardApi=[];window.__uploadRequests=[];window.__defaultWrites=[];
          window.__cardFailure=false;window.__cardDelay=0;window.__cardUploadCounter=0;
          window.__siteDefaults={values:defaultCardImages(),revision:0};
          window.fetch=async(input,options={})=>{
            const path=new URL(typeof input==='string'?input:input.url,location.origin).pathname;
            let value;
            if(path==='/api/auth/csrf')value={csrf_token:'synthetic-card-csrf'};
            else if(path==='/api/admin/calendar/notification')value={timezone:'Asia/Shanghai'};
            else if(path==='/api/admin/archive/places')value={items:window.__placeChoices||[],total:(window.__placeChoices||[]).length};
            else if(path==='/api/admin/status')value={is_admin:true};
            else if(path==='/api/blog/card-image-defaults')value=window.__siteDefaults;
            else if(path==='/api/admin/blog/card-image-defaults'){
              const payload=JSON.parse(options.body);if(payload.expected_revision!==window.__siteDefaults.revision)throw Error('Synthetic CAS mismatch');
              window.__defaultWrites.push(payload);window.__siteDefaults={values:payload.values,revision:payload.expected_revision+1};value=window.__siteDefaults;
            }else if(path.startsWith('/api/library-media/')){window.__imageFetches.push(path);return new Response(blob,{headers:{'Content-Type':'image/png'}});}
            else {window.__unexpectedCardApi.push(path);throw Error('Unexpected synthetic card API '+path);}
            return new Response(JSON.stringify(value),{headers:{'Content-Type':'application/json'}});
          };
          window.XMLHttpRequest=class {
            upload={};headers={};status=0;responseText='';
            open(method,url){this.method=method;this.url=url}
            setRequestHeader(key,value){this.headers[key]=value}
            send(form){
              const request={url:this.url,key:this.headers['X-Upload-Key'],name:form.get('file').name,folder:form.get('folder_id'),autoArchive:form.get('auto_archive')};
              window.__uploadRequests.push(request);const failure=window.__cardFailure;
              this.timer=setTimeout(()=>{this.status=failure?422:200;this.responseText=JSON.stringify(failure?{detail:'合成图片上传失败'}:{id:'40000000-0000-4000-8000-'+String(++window.__cardUploadCounter).padStart(12,'0'),filename:request.name,width:120,height:80});this.upload.onprogress?.({lengthComputable:true,loaded:1,total:1});this.onload?.()},window.__cardDelay);
            }
            abort(){clearTimeout(this.timer);this.onabort?.()}
          };
          const photos=['11111111-1111-4111-8111-111111111111','22222222-2222-4222-8222-222222222222'];
          function entry(kind){const value=blankEntry(kind);value.name=kind==='t'?'G8533':entryNames[kind]+' · 合成生活片段';value.fields.review='合成第一行\\n合成第二行';value.media_ids=[...photos];if(kind==='h')Object.assign(value.fields,{city:'合成城市',address:'合成街1号',check_in:'2026-12-30',check_out:'2027-01-02',room_type:'合成双床房',rating:'4.5',rating_scale:'5'});if(kind==='t')Object.assign(value.fields,{departure:'重庆',destination:'成都',departure_station:'沙坪坝',departure_at:'2026-11-13T15:43+08:00',arrival_at:'2026-11-13T17:36+08:00'});return value}
          const s=reactive({view:'form',draft:entry('m'),showForm:true,record:'synthetic-card-article',bubbled:0,mode:'full',noImages:false});window.__cards=s;
          s.draft.media_ids=[];window.__setCard=kind=>{s.draft=entry(kind);s.draft.media_ids=[];s.showForm=true;s.view='form'};
          document.getElementById('app').__vue_app__?.unmount();document.getElementById('app').innerHTML='';
          const style=document.createElement('style');style.textContent='body{margin:0;background:var(--ui-page);color:var(--ui-ink);font-family:var(--body)}.card-acceptance{max-width:1180px;padding:16px;margin:auto;min-width:0}.card-form-stage{max-width:760px;margin:auto}.card-acceptance-grid{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:12px}.card-acceptance-grid>section{min-width:0}.card-acceptance h1{font-size:24px}.card-acceptance [role=status]{overflow-wrap:anywhere}@media(max-width:850px){.card-acceptance-grid{grid-template-columns:1fr}.card-acceptance{padding:12px}}';document.head.append(style);
          window.__cardApp=createApp({setup(){provide(entryImageContextKey,{recordIdentity:()=>s.record,folderId:()=>undefined,uploaded:()=>{}});return()=>h('main',{class:'card-acceptance',onPaste:()=>s.bubbled++},[
            h('h1','v5.1.13 · 合成卡片图片验收'),
            s.view==='form'?h('section',{class:'card-form-stage'},[h('h2',entryNames[s.draft.kind]+'卡片编辑'),s.showForm?h(EntryForm,{key:s.draft.id,value:s.draft,recordDate:'2026-11-13'}):h('p','卡片已取消，正文保持不变')]):null,
            s.view==='defaults'?h(Defaults):null,
            s.view==='matrix'?h('div',{class:'card-acceptance-grid'},Object.keys(entryNames).map(kind=>{const value=entry(kind);if(s.noImages)value.media_ids=[];if(s.mode==='legacy')delete value.fields.image_display;else value.fields.image_display=s.mode;return h('section',{key:kind},[h('h2',entryNames[kind]),h(EntryCard,{entry:value},{media:()=>h(InlineMedia,{images:value.media_ids.map(id=>({id,alt:value.name,caption:'',width:960,align:'center'})),photos:value.media_ids.map(id=>({id,alt:value.name,caption:'',width:960,align:'center'}))})})])})):null
          ])}});window.__cardApp.mount('#app');await nextTick();
        }''')
        def paste(count=1,text=''):
            page.locator('.entry-form input').first.focus()
            return page.evaluate('''async({count,text})=>{const transfer=new DataTransfer();for(let i=0;i<count;i++)transfer.items.add(new File([window.__cardBlob],'synthetic-'+i+'.png',{type:'image/png'}));if(text)transfer.setData('text/plain',text);const event=new ClipboardEvent('paste',{bubbles:true,cancelable:true,clipboardData:transfer});document.activeElement.dispatchEvent(event);return {prevented:event.defaultPrevented}}''',{'count':count,'text':text})
        for kind in ('l','f','m','s','g','t','h'):
            page.evaluate('(kind)=>window.__setCard(kind)',kind)
            before=page.evaluate('window.__uploadRequests.length');paste()
            page.wait_for_function('window.__cards.draft.media_ids.length===1')
            assert page.evaluate('window.__uploadRequests.length')==before+1
            assert page.evaluate('window.__cards.bubbled')==0
            assert page.evaluate('window.__cards.draft.name')
            checks.append(f'{kind}: real form clipboard uploads once, fields retained, no body paste')
        paste(2)
        page.wait_for_function('window.__cards.draft.media_ids.length===3')
        page.screenshot(path=str(args.output/'02-card-paste-1440.png'),full_page=True)
        assert page.locator('.entry-selected').count()==3
        mixed=paste(1,'合成混合文字');assert not mixed['prevented']
        page.wait_for_function('window.__cards.draft.media_ids.length===4');checks.append('multiple/continuous/mixed clipboard uploads with native text default retained')
        page.evaluate('window.__cardFailure=true');paste();page.get_by_text('合成图片上传失败',exact=False).first.wait_for()
        assert page.evaluate('window.__cards.draft.media_ids.length')==4
        page.set_viewport_size({'width':320,'height':1000})
        assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
        page.screenshot(path=str(args.output/'04-card-upload-failure-320.png'),full_page=True)
        page.evaluate('window.__cardFailure=false');page.get_by_role('button',name='重试此图片',exact=True).click()
        page.wait_for_function('window.__cards.draft.media_ids.length===5')
        assert page.evaluate('window.__uploadRequests.at(-1).key===window.__uploadRequests.at(-2).key')
        checks.append('one failed upload preserves other media; retry keeps original upload key')
        page.evaluate('window.__cardDelay=1500');paste();page.evaluate('window.__cards.showForm=false')
        page.wait_for_timeout(1600);assert page.evaluate('window.__cards.draft.media_ids.length')==5
        checks.append('cancelled/unmounted card never receives late upload or modifies article')
        page.evaluate('window.__cards.view="matrix";window.__cards.mode="hidden";window.__imageFetches=[]')
        page.locator('.entry-view-images').first.wait_for();page.wait_for_timeout(150)
        assert page.locator('.life-entry-card').count()==7
        assert page.locator('.life-entry-card img').count()==0
        assert page.evaluate('window.__imageFetches.length')==0
        page.locator('.entry-view-images').last.click();page.locator('dialog[open] img').wait_for()
        assert page.evaluate('window.__imageFetches.length')==1
        page.locator('dialog[open]').get_by_role('button',name='下一张',exact=True).click()
        page.wait_for_function('window.__imageFetches.length===2')
        page.locator('dialog[open]').get_by_role('button',name='关闭图片',exact=True).click()
        checks.append('seven hidden cards load no images until explicit lightbox; ordered two-photo lightbox')
        for width in (1440,320):
            page.set_viewport_size({'width':width,'height':1100})
            for theme in ('light','dark','custom'):
                page.evaluate('''theme=>{document.documentElement.dataset.mode=theme==='dark'?'dark':'light';if(theme==='custom'){document.documentElement.style.setProperty('--ui-card','#f3fbf6');document.documentElement.style.setProperty('--ui-accent','#36684b')}else{document.documentElement.style.removeProperty('--ui-card');document.documentElement.style.removeProperty('--ui-accent')}}''',theme)
                for mode in ('full','thumbnail','hidden','legacy'):
                    page.evaluate('mode=>window.__cards.mode=mode',mode);page.wait_for_timeout(80)
                    assert page.evaluate('document.documentElement.scrollWidth<=innerWidth'),(width,theme,mode)
                    for card in page.locator('.life-entry-card').all():assert card.evaluate('el=>el.scrollWidth<=el.clientWidth+1'),(width,theme,mode)
                    if mode=='hidden':assert page.locator('.life-entry-card img').count()==0
                    if mode=='thumbnail':assert page.locator('.inline-media-thumbnail figure').count()==14
                    if mode=='legacy':assert page.locator('[data-image-display="full"]').count()==7
                    checks.append(f'{width}px {theme} {mode}: seven real card layouts, no overflow')
                    if (width,theme,mode)==(1440,'light','thumbnail'):page.screenshot(path=str(args.output/'05-08-image-modes-1440.png'),full_page=True)
                    if (width,theme,mode)==(320,'dark','hidden'):page.screenshot(path=str(args.output/'08-hidden-cards-320-dark.png'),full_page=True)
        page.evaluate('window.__cards.noImages=true;window.__cards.mode="hidden"')
        assert page.locator('.entry-view-images').count()==0
        assert page.locator('.entry-visuals').count()==0
        checks.append('zero-media cards omit empty photo regions and zero-count links')
        page.set_viewport_size({'width':1440,'height':1100});page.evaluate('window.__cards.view="defaults";document.documentElement.dataset.mode="light"')
        defaults=page.get_by_role('region',name='生活卡片图片默认展示方式')
        page.get_by_label('交通卡片默认图片展示',exact=True).wait_for()
        assert page.get_by_label('交通卡片默认图片展示',exact=True).input_value()=='hidden'
        page.get_by_label('交通卡片默认图片展示',exact=True).select_option('thumbnail')
        page.get_by_role('button',name='保存卡片图片默认值',exact=True).click()
        page.wait_for_function('window.__defaultWrites.length===1')
        page.screenshot(path=str(args.output/'09-image-defaults-1440.png'),full_page=True)
        checks.append('seven independent SiteConfig defaults: transport hidden initially, explicit CAS save')
        # Dedicated lodging, reverse place choice and current-history screenshots.
        page.evaluate("window.__setCard('h');window.__cards.mode='full'")
        page.get_by_label('入住日期',exact=True).fill('2026-12-30')
        page.get_by_label('退房日期',exact=True).fill('2027-01-02')
        assert page.get_by_role('status').filter(has_text='住宿 3 晚').count()==1
        page.screenshot(path=str(args.output/'10-lodging-editor-1440.png'),full_page=True)
        page.evaluate("window.__cards.view='matrix';window.__cards.mode='full';window.__cards.noImages=false")
        page.locator('.card-acceptance-grid').evaluate("el=>{el.style.gridTemplateColumns='1fr';el.style.maxWidth='860px'}")
        hotel=page.locator('[data-entry-kind=h]')
        assert hotel.get_by_text('3 晚',exact=True).count()==1
        hotel.screenshot(path=str(args.output/'11-lodging-card-1440.png'))
        page.set_viewport_size({'width':320,'height':1000})
        assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
        hotel.screenshot(path=str(args.output/'12-lodging-card-320.png'))
        page.set_viewport_size({'width':1440,'height':1100})
        page.evaluate("window.__setCard('h');window.__cards.draft.fields={lodging_type:'酒店',review:'保留本人编辑'};window.__placeChoices=[{id:'51000000-0000-4000-8000-000000000001',name:'合成同名酒店',city:'甲城',region:'合成地区',address:'甲街1号',category:'酒店'},{id:'51000000-0000-4000-8000-000000000002',name:'合成同名酒店',city:'甲城',region:'合成地区',address:'乙街2号',category:'酒店'}]")
        page.get_by_role('button',name='查找地点',exact=True).click()
        page.get_by_label('关联地点',exact=True).select_option('51000000-0000-4000-8000-000000000002')
        assert page.evaluate("window.__cards.draft.name==='合成同名酒店'&&window.__cards.draft.fields.address==='乙街2号'&&!window.__cards.draft.fields.check_in&&!window.__cards.draft.fields.rating")
        page.screenshot(path=str(args.output/'13-same-name-place-choice-1440.png'),full_page=True)
        page.evaluate("window.__setCard('f');window.__placeChoices=[{id:'52000000-0000-4000-8000-000000000001',name:'合成餐厅',city:'合成城市',region:'合成地区',address:'餐厅街1号',category:'餐厅'}]")
        page.get_by_role('button',name='查找地点',exact=True).click()
        page.get_by_label('关联地点',exact=True).select_option('52000000-0000-4000-8000-000000000001')
        assert page.evaluate("window.__cards.draft.fields.place_id==='52000000-0000-4000-8000-000000000001'&&window.__cards.draft.fields.city==='合成城市'&&!window.__cards.draft.fields.date&&!window.__cards.draft.fields.rating")
        page.screenshot(path=str(args.output/'14-meal-place-link-1440.png'),full_page=True)
        transformed=page.request.get('http://127.0.0.1:5174/src/admin/PlaceExperiences.vue')
        router_match=re.search(r"from\s*[\"']([^\"']*vue-router[^\"']+)[\"']",transformed.text())
        assert transformed.ok and router_match
        page.evaluate("""async routerUrl=>{
          const {createApp,h}=await import('/node_modules/.vite/deps/vue.js');
          const {createRouter,createMemoryHistory}=await import(routerUrl);
          const {default:History}=await import('/src/admin/PlaceExperiences.vue');
          document.getElementById('app').__vue_app__?.unmount();
          const router=createRouter({history:createMemoryHistory(),routes:[{path:'/:all(.*)*',component:{render:()=>null}}]});await router.push('/');await router.isReady();
          const row={entry_id:'53000000-0000-4000-8000-000000000001',record_id:'54000000-0000-4000-8000-000000000001',article_title:'合成住宿来源文章',name:'合成酒店',status:'published',fields:{check_in:'2026-12-30',check_out:'2027-01-02',room_type:'合成双床房',rating:'4.5',rating_scale:'5',review:'合成体验'+String.fromCharCode(10)+'第二行'},nights:3};
          const history={visits:[],meals:[],stays:[row],stay_count:1,total_nights:3,rating_groups:[{scale:'5',count:1,average:'4.50'}]};
          const app=createApp({render:()=>h('main',{class:'card-acceptance'},[h('h1','合成酒店 · 地点详情'),h(History,{history})])});app.use(router);app.mount('#app');
        }""",router_match[1])
        assert page.get_by_text('入住 1 次',exact=False).count()==1
        assert page.get_by_role('link',name='合成住宿来源文章 · 合成酒店').get_attribute('href').endswith('#entry-53000000-0000-4000-8000-000000000001')
        assert page.get_by_text('用餐记录',exact=True).count()==0
        page.screenshot(path=str(args.output/'15-place-stay-history-1440.png'),full_page=True)
        checks.append('lodging dates/3 nights, full-width card/mobile, explicit same-name branch, meal reverse-fill without experience leakage and real history component')
        assert not page.evaluate('window.__unexpectedCardApi'),page.evaluate('window.__unexpectedCardApi')
        assert not blocked,blocked
        assert not errors,errors
        report={'browser':browser.version,'passed':len(checks),'failed':0,'checks':checks,'actual_external_or_backend_requests':0,'page_errors':errors,'screenshots':sorted(f.name for f in args.output.glob('*.png')),'real_device_clipboard':'pending owner hardware acceptance; browser uses synthetic ClipboardEvent files'}
        (args.output/'browser-results.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n');print(json.dumps(report,ensure_ascii=False));browser.close()


if __name__=='__main__':main()
