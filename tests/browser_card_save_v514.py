"""CARD-020 real WritePage, seven cards and actual save controller; synthetic loopback API only."""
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
        page.evaluate(r'''async (routerUrl) => {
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
          window.__holdSave=false;window.__releaseSave=null;
          const canvas=document.createElement('canvas');canvas.width=64;canvas.height=48;const ctx=canvas.getContext('2d');ctx.fillStyle='#80b7a1';ctx.fillRect(0,0,64,48);const imageBlob=await new Promise(r=>canvas.toBlob(r,'image/png'));
          const canonical=payload=>({...payload,body:payload.body.replace(/:::lj-entry-v1\n([^\n]+)\n:::/g,(_,raw)=>{const e=JSON.parse(raw);if(['l','f','h'].includes(e.kind)&&!e.fields.place_id)e.fields.place_id='4'+e.id.slice(1);return ':::lj-entry-v1\n'+JSON.stringify(e)+'\n:::'})});
          window.fetch=async(input,options={})=>{
            const url=new URL(typeof input==='string'?input:input.url,location.origin),path=url.pathname;
            let data,status=200;
            const type={id:'10000000-0000-4000-8000-000000000001',name:'合成文章类型',slug:'life-journal-article',active:true,version:1,revision:1,fields:[]};
            if(path==='/api/auth/csrf')data={csrf_token:'synthetic-browser-token'};
            else if(path==='/api/auth/me')data={username:'synthetic-editor'};
            else if(path==='/api/blog/site')data={...blankSite(),timezone:'Asia/Shanghai'};
            else if(path.startsWith('/api/library-media/'))return new Response(imageBlob,{headers:{'Content-Type':'image/png'}});
            else if(path==='/api/blog/card-image-defaults'){const {defaultCardImages}=await import('/src/writing/imagePreferences.ts');data={values:defaultCardImages(),revision:0};}
            else if(path==='/api/admin/status')data={is_admin:true};
            else if(path==='/api/blog/typography'){const {defaults}=await import('/src/presentation/typography.ts');data={...defaults(),revision:0};}
            else if(path==='/api/blog/records/20000000-0000-4000-8000-000000000002')data={...window.__articleStored,status:'published',template:null,media:[],links:[],places:[],sections:[],tags:[],experiences:[]};
            else if(path==='/api/admin/calendar/notification')data={timezone:'Asia/Shanghai'};
            else if(path==='/api/admin/archive/media'||path==='/api/admin/archive/places')data={items:[],total:0};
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
                if(window.__nextIdentityConflict){status=422;data={detail:window.__nextIdentityConflict};window.__nextIdentityConflict=null;}
                else if(window.__articleUpdateFailure){status=window.__articleUpdateFailure;data={detail:status===404?'记录不存在':'记录版本冲突'};}
                else{if(window.__holdSave)await new Promise(resolve=>window.__releaseSave=resolve);data={...window.__articleStored,...canonical(payload),updated_at:new Date(Date.UTC(2026,10,29,10,window.__articleStored.revision)).toISOString(),revision:window.__articleStored.revision+1};window.__articleStored=structuredClone(data);}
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

        fixtures=page.evaluate(r"""async()=>{
          const {blankEntry,serializeEntry}=await import('/src/writing/entries.ts');
          const {emptyLife}=await import('/src/life/types.ts');
          const values=['l','f','m','s','g','t','h'].map(kind=>{const e=blankEntry(kind);e.name='合成稳定卡片-'+kind;e.media_ids=['30000000-0000-4000-8000-000000000003'];e.fields.image_display='full';e.fields.review='合成原有体验';if(kind==='t')Object.assign(e.fields,{transport_type:'高铁／动车',departure:'合成甲城',destination:'合成乙城',departure_at:'2026-11-29T10:00:00+08:00',arrival_at:'2026-11-29T12:00:00+08:00',departure_zone:'Asia/Shanghai',arrival_zone:'Asia/Shanghai'});return e});
          const body='# 合成长文章\n\n'+('合成正文与稳定滚动。'.repeat(3000))+'\n\n'+values.map(serializeEntry).join('\n\n')+'\n\n末尾保留';
          window.__articleStored={id:'20000000-0000-4000-8000-000000000002',type_id:'10000000-0000-4000-8000-000000000001',type_name:'合成文章类型',type_active:true,schema_version:1,current_type_version:1,title:'合成七卡保存验收',body,body_format:2,marker_version:2,status:'draft',display_date:'2020-01-02',created_at:'2026-11-29T10:00:00Z',updated_at:'2026-11-29T10:00:00Z',revision:1,fields:[],values:{},tags:[],life:emptyLife(),connections:{media:[],places:[],links:[],incoming:[]},article:{travel_enabled:false,end_date:null}};
          window.__fixtures=values;
          await window.__articleRouter.push('/write/'+window.__articleStored.id);return values;
        }""")
        page.get_by_role('button',name='正文编辑',exact=True).click()
        cards=page.locator('.ProseMirror .entry-card')
        cards.first.wait_for();assert cards.count()==7
        page.evaluate(r"""()=>{window.__minimumCardCount=7;window.__watchCards=true;const tick=()=>{if(!window.__watchCards)return;window.__minimumCardCount=Math.min(window.__minimumCardCount,document.querySelectorAll('.ProseMirror .entry-card').length);requestAnimationFrame(tick)};requestAnimationFrame(tick)}""")
        checks=[]
        for index,entry in enumerate(fixtures):
            card=page.locator('.ProseMirror [id="entry-'+entry['id']+'"]')
            for step,display in enumerate(['thumbnail','hidden','full','hidden','thumbnail','full']):
                card.get_by_role('button',name='卡片操作',exact=True).click()
                page.get_by_role('menuitem',name='编辑卡片',exact=True).click()
                card.get_by_label('卡片图片展示方式',exact=True).select_option(display)
                card.get_by_role('button',name='保存卡片',exact=True).click()
                card.locator('[data-image-display="'+display+'"]').first.wait_for()
                revision=page.evaluate('window.__articleStored.revision')
                before=card.bounding_box()['y']
                if step%2==0:page.keyboard.press('Control+s')
                page.wait_for_function('(n)=>window.__articleStored.revision>n',arg=revision)
                page.wait_for_function('document.querySelectorAll(".ProseMirror .entry-card").length===7')
                assert cards.count()==7
                assert abs(card.bounding_box()['y']-before)<6,('scroll jump',entry['kind'],display)
                saved=page.evaluate(r"""id=>{const rows=Array.from(window.__articleStored.body.matchAll(/:::lj-entry-v1\n([^\n]+)\n:::/g),m=>JSON.parse(m[1]));return {entry:rows.find(e=>e.id===id),ids:rows.map(e=>e.id)}}""",entry['id'])
                assert saved['ids']==[e['id'] for e in fixtures]
                assert saved['entry']['fields']['image_display']==display and saved['entry']['media_ids']==entry['media_ids']
                checks.append({'kind':entry['kind'],'display':display,'save':'manual' if step%2==0 else 'auto'})
                if index==0 and step in (0,1):page.screenshot(path=str(args.output/('card-save-'+display+'-1440.png')))
        assert page.evaluate('window.__minimumCardCount')==7
        # A genuine in-flight save, then a different NodeView's uncommitted form.
        first=page.locator('.ProseMirror [id="entry-'+fixtures[0]['id']+'"]')
        first.get_by_role('button',name='卡片操作',exact=True).click();page.get_by_role('menuitem',name='编辑卡片',exact=True).click()
        first.get_by_label('卡片图片展示方式',exact=True).select_option('thumbnail');first.get_by_role('button',name='保存卡片',exact=True).click()
        page.evaluate('window.__holdSave=true');page.keyboard.press('Control+s');page.wait_for_function('typeof window.__releaseSave==="function"')
        last=page.locator('.ProseMirror [id="entry-'+fixtures[-1]['id']+'"]')
        last.get_by_role('button',name='卡片操作',exact=True).click();page.get_by_role('menuitem',name='编辑卡片',exact=True).click()
        experience=last.get_by_label('入住体验',exact=True);experience.fill('在途响应期间未提交的合成新体验')
        revision=page.evaluate('window.__articleStored.revision')
        page.evaluate('window.__holdSave=false;window.__releaseSave();window.__releaseSave=null')
        page.wait_for_function('(n)=>window.__articleStored.revision>n',arg=revision)
        assert experience.input_value()=='在途响应期间未提交的合成新体验'
        last.get_by_role('button',name='保存卡片',exact=True).click();page.keyboard.press('Control+s')
        page.wait_for_function('window.__articleStored.body.includes("在途响应期间未提交的合成新体验")')
        for width in (1440,390,320):
            page.set_viewport_size({'width':width,'height':1000});last.scroll_into_view_if_needed()
            assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
            page.screenshot(path=str(args.output/f'card-save-stable-{width}.png'))
        page.evaluate('window.__watchCards=false')
        assert page.evaluate('window.__minimumCardCount')==7
        page.set_viewport_size({'width':1440,'height':1000})
        page.get_by_role('button',name='发布设置',exact=True).click()
        page.locator('.writing-publication > summary').click()
        times=page.locator('[data-workspace-module="publish"] .article-times')
        times.wait_for();assert '2026-11-29 18:00' in times.inner_text()
        assert page.get_by_label('展示日期',exact=True).input_value()=='2020-01-02'
        page.screenshot(path=str(args.output/'article-publish-times-1440.png'))
        page.get_by_role('button',name='正文编辑',exact=True).click()
        last.get_by_role('button',name='卡片操作',exact=True).click();page.get_by_role('menuitem',name='编辑卡片',exact=True).click()
        last.get_by_label('城市',exact=True).fill('合成新城市');last.get_by_role('button',name='保存卡片',exact=True).click()
        before_failure=page.evaluate('window.__articleStored.revision')
        page.evaluate(r"""entry=>{window.__nextIdentityConflict={code:'card-place-identity',message:'合成真实身份变化拒绝，草稿保留',entry_id:entry.id,entry_name:entry.name,entry_kind:'h',entry_kind_name:'住宿',original_place:{id:'4'+entry.id.slice(1),name:entry.name,city:'原城市',address:'原地址'},changed_fields:[{field:'city',before:'原城市',after:'合成新城市'}],actions:['locate','select_existing','create_new']}}""",fixtures[-1])
        page.keyboard.press('Control+s')
        panel=page.get_by_label('地点身份冲突',exact=True);panel.wait_for()
        assert fixtures[-1]['name'] in panel.inner_text() and '原关联地点' in panel.inner_text() and '合成新城市' in panel.inner_text()
        panel.get_by_role('button',name='定位卡片',exact=True).click()
        assert page.evaluate('document.activeElement.id')=='entry-'+fixtures[-1]['id']
        assert page.evaluate('window.__articleStored.revision')==before_failure
        panel.scroll_into_view_if_needed();page.screenshot(path=str(args.output/'card-identity-conflict-1440.png'))
        page.get_by_role('button',name='Markdown 源码',exact=True).click();panel.get_by_role('button',name='定位卡片',exact=True).click()
        textarea=page.get_by_label('记录正文（Markdown）',exact=True)
        assert '合成新城市' in textarea.input_value()
        assert fixtures[-1]['id'] in textarea.evaluate('(el)=>el.value.slice(el.selectionStart,el.selectionEnd)')
        # Mount a second isolated reader fixture, leaving the failed editor's
        # source and draft intact; it is not a claim of real backend publication.
        page.evaluate(r"""async()=>{const {createApp}=await import('/node_modules/.vite/deps/vue.js');const {default:Blog}=await import('/src/blog/BlogView.vue');const target=document.createElement('div');target.id='reader-fixture';document.body.append(target);window.__readerApp=createApp(Blog,{embedded:true,target:'/posts/'+window.__articleStored.id}).use(window.__articleRouter);window.__readerApp.mount(target)}""")
        reader=page.locator('#reader-fixture');footer=reader.locator('.article-times');footer.wait_for();assert '2026-11-29 18:00' in footer.inner_text()
        assert footer.locator('input,button').count()==0
        for width in (1440,320):
            page.set_viewport_size({'width':width,'height':1000});footer.scroll_into_view_if_needed()
            assert reader.evaluate('(el)=>el.scrollWidth<=innerWidth')
            page.screenshot(path=str(args.output/f'article-bottom-times-{width}.png'))
        assert '合成新城市' in textarea.input_value() and page.evaluate('window.__articleStored.revision')==before_failure
        assert not blocked,blocked;assert not errors,errors;assert not page.evaluate('window.__articleVueErrors'),page.evaluate('window.__articleVueErrors')
        report={'checks':checks,'seven_card_all_six_directed_mode_transitions':True,'manual_and_real_auto_save':True,'inflight_other_card_form_preserved':True,'identity_conflict_visual_and_source_location':True,'failed_save_draft_retained':True,'readonly_article_times':True,'minimum_rendered_cards':7,'api':'synthetic in-memory API, actual WritePage/AdminContent/BodyEditor/NodeView/SaveSession','original_field_issue_root_cause_confirmed':False,'browser':browser.version,'screenshots':sorted(p.name for p in args.output.glob('*.png'))}
        (args.output/'browser-results.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n');print(json.dumps(report,ensure_ascii=False));browser.close()


if __name__=='__main__':main()
