"""Production Vue -> real loopback FastAPI -> disposable synthetic SQLite only.

The private credentials file must come from this task's synthetic bootstrap and
must never be committed, included in screenshots, logs or exported evidence.
"""
import argparse,io,json,re,uuid
from pathlib import Path
from urllib.parse import urlsplit


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--credentials',type=Path,required=True);parser.add_argument('--output',type=Path,required=True);parser.add_argument('--chromium',default='/usr/bin/chromium');args=parser.parse_args()
    credentials=json.loads(args.credentials.read_text())
    assert credentials.get('synthetic_fixture') is True and credentials['username'].startswith('synthetic-v514-')
    origin=credentials['origin'];assert origin=='http://127.0.0.1:5174'
    assert args.credentials.resolve().parent.name.startswith('lj-v514-real-browser-')
    args.output.mkdir(parents=True,exist_ok=False)
    from PIL import Image
    picture=io.BytesIO();Image.new('RGB',(48,32),'#7db9a5').save(picture,'PNG')
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=args.chromium,headless=True,args=['--no-sandbox','--disable-dev-shm-usage'])
        page=browser.new_page(viewport={'width':1440,'height':1000});errors=[];blocked=[]
        page.on('pageerror',lambda error:errors.append(str(error)))
        def guard(route):
            parsed=urlsplit(route.request.url)
            if parsed.netloc!='127.0.0.1:5174':blocked.append(parsed.hostname);route.abort()
            else:route.continue_()
        page.route('**/*',guard)
        csrf=page.request.get(origin+'/api/auth/csrf');assert csrf.status==200
        headers={'x-csrf-token':csrf.json()['csrf_token']}
        login=page.request.post(origin+'/api/auth/login',headers=headers,data={'username':credentials['username'],'password':credentials['password']});assert login.status==200,'Synthetic authentication failed'
        def api(path,data=None,method=None,expected=200):
            response=page.request.fetch(origin+'/api'+path,method=method or ('POST' if data is not None else 'GET'),headers=headers,data=data)
            assert response.status==expected,('Synthetic API status',path,response.status)
            return response.json()
        type_=api('/admin/content/types',{'name':'合成资源生命周期类型','slug':'synthetic-resource-'+uuid.uuid4().hex,'fields':[]})
        uploaded=page.request.post(origin+'/api/admin/archive/media',headers=headers,multipart={'file':{'name':'synthetic-v514-resource-'+uuid.uuid4().hex[:8]+'.png','mimeType':'image/png','buffer':picture.getvalue()}});assert uploaded.status==200
        media=uploaded.json();entry={'id':str(uuid.uuid4()),'kind':'h','name':'合成历史酒店-'+uuid.uuid4().hex[:6],'fields':{'city':'合成城市','address':'合成街1号','check_in':'2026-12-30','check_out':'2027-01-02','review':'合成入住体验，不含真实私人数据'},'media_ids':[media['id']]}
        body='合成前文\n\n:::lj-entry-v1\n'+json.dumps(entry,ensure_ascii=False)+'\n:::\n\n合成后文'
        first=api('/admin/content/records',{'type_id':type_['id'],'schema_version':type_['revision'],'title':'合成历史资源恢复浏览器验收','body':body,'body_format':2,'marker_version':2,'display_date':'2026-12-30','status':'draft','values':{}})
        canonical=json.loads(re.search(r':::lj-entry-v1\n([^\n]+)',first['body'])[1]);pid=canonical['fields']['place_id']
        original_snapshot=api('/admin/recovery/history/'+first['id']+'/1')['snapshot']
        current=api('/admin/content/records/'+first['id'],{**{k:first[k] for k in ['schema_version','title','body','display_date','status','values']},'body':'合成当前正文，旧经历保留于历史','expected_revision':first['revision']},'PUT')
        # The dev preview intentionally installs a fetch fixture; use the actual
        # application shell so every component request remains real HTTP.
        page.goto(origin+'/admin/help',wait_until='networkidle')
        transformed=page.request.get(origin+'/src/writing/WritePage.vue');assert transformed.ok
        router_url=re.search(r'''from\s*["']([^"']*vue-router[^"']+)["']''',transformed.text());assert router_url
        page.evaluate('''async routerUrl=>{const {createApp,h,reactive}=await import('/node_modules/.vite/deps/vue.js');const {createRouter,createMemoryHistory}=await import(routerUrl);const {default:Host}=await import('/src/ui/ConfirmHost.vue');document.getElementById('app').__vue_app__?.unmount();window.__mountResource=async(path,props,route)=>{window.__resourceApp?.unmount();const {default:Component}=await import(path);const router=createRouter({history:createMemoryHistory(),routes:[{path:'/experiences/:kind',component:{template:'<div/>'}},{path:'/admin/resources/:kind/:id',component:{template:'<div/>'}},{path:'/admin/history/:id',component:{template:'<div/>'}},{path:'/:all(.*)*',component:{template:'<div/>'}}]});await router.push(route);await router.isReady();props=reactive(props);window.__resourceApp=createApp({render:()=>h('main',{class:'container'},[h(Component,props),h(Host)])}).use(router);window.__resourceApp.mount('#app')}}''',router_url.group(1))
        def mount(component,props=None,route='/admin/content'):
            page.evaluate('([path,props,route])=>window.__mountResource(path,props,route)',[component,props or {},route])
        def approve():
            dialog=page.get_by_role('dialog',name='确认操作',exact=True);dialog.wait_for()
            assert dialog.locator('input').count()==0 and page.evaluate('document.activeElement.textContent')=='取消操作'
            dialog.get_by_role('button',name='确认操作',exact=True).click();dialog.wait_for(state='hidden')
        unused=api('/admin/content/types',{'name':'合成无引用类型','slug':'synthetic-unused-'+uuid.uuid4().hex,'fields':[]})
        mount('/src/admin/ResourceLifecyclePage.vue',route='/admin/resources/type/'+unused['id'])
        page.get_by_role('heading',name=unused['name'],exact=True).wait_for()
        page.get_by_role('button',name='删除此资源',exact=True).click()
        dialog=page.get_by_role('dialog',name='确认操作',exact=True);dialog.wait_for()
        dialog.get_by_role('button',name='取消操作',exact=True).click()
        assert api('/admin/resources/type/'+unused['id'])['actions']['delete']
        page.get_by_role('button',name='删除此资源',exact=True).click();approve()
        page.get_by_text('已删除本资源；共享内容和原历史未改写。',exact=True).wait_for()
        api('/admin/resources/type/'+unused['id'],expected=404)
        mount('/src/admin/ResourceLifecyclePage.vue',route='/admin/resources/type/'+type_['id'])
        page.get_by_role('heading',name=type_['name'],exact=True).wait_for()
        assert page.get_by_role('button',name='删除此资源',exact=True).is_disabled()
        for width in (1440,390):
            page.set_viewport_size({'width':width,'height':1000})
            assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
            page.screenshot(path=str(args.output/f'resource-structural-dependencies-{width}.png'))
        page.set_viewport_size({'width':1440,'height':1000})
        brand='合成浏览器连锁-'+uuid.uuid4().hex[:6]
        meals='合成浏览器餐厅-'+uuid.uuid4().hex[:6]
        cards=[]
        for number in range(3):
            for kind,name in [('h',brand),('f',meals)]:
                fields={'branch_name':'合成东店' if number<2 else '合成西店','city':'合成城','address':'合成街1号' if number<2 else '合成街2号'}
                fields.update({'check_in':'2026-12-30','check_out':'2027-01-02'} if kind=='h' else {'date':'2026-11-29'})
                cards.append({'id':str(uuid.uuid4()),'kind':kind,'name':name,'fields':fields,'media_ids':[]})
        aggregation=api('/admin/content/records',{'type_id':type_['id'],'schema_version':type_['revision'],'title':'合成分店聚合浏览器验收','body':'\n\n'.join(':::lj-entry-v1\n'+json.dumps(card,ensure_ascii=False)+'\n:::' for card in cards),'body_format':2,'marker_version':2,'display_date':'2026-12-30','status':'published','values':{}})
        before_place_count=api('/admin/archive/places')['total']
        for kind in ('l','f','h'):
            known=api('/admin/archive/places?q='+str(meals if kind=='f' else brand))['items'][0]
            fields={'review':'合成当前独立体验','date':'2026-01-02'}
            if kind=='f':fields.update(rating='3',rating_scale='5')
            if kind=='h':fields.update(check_in='2026-01-02',check_out='2026-01-05',room_type='合成当前房型',rating='3',rating_scale='5')
            value={'id':str(uuid.uuid4()),'kind':kind,'name':'未绑定合成卡片','fields':fields,'media_ids':[media['id']]}
            mount('/src/writing/EntryForm.vue',{'value':value})
            page.get_by_label('搜索已有地点',exact=True).fill(known['name'])
            page.get_by_role('button',name='查找地点',exact=True).click()
            page.get_by_label('关联地点',exact=True).select_option(known['id'])
            assert page.get_by_label('名称',exact=True).input_value()==known['name']
            assert page.get_by_label('分店名称',exact=True).input_value()==known['branch_name']
            assert page.get_by_label('城市',exact=True).input_value()==known['city']
            assert page.get_by_label('详细地址' if kind in ('f','h') else '地址',exact=True).input_value()==known['address']
            assert page.get_by_label({'l':'个人感受','f':'美食评价','h':'入住体验'}[kind],exact=True).input_value()=='合成当前独立体验'
            assert page.locator('.entry-selected').count()==1
            if kind in ('f','h'):assert page.get_by_label('评分',exact=True).input_value()=='3'
            if kind=='h':
                assert page.get_by_label('入住日期',exact=True).input_value()=='2026-01-02'
                assert page.get_by_label('退房日期',exact=True).input_value()=='2026-01-05'
                assert page.get_by_label('房型',exact=True).input_value()=='合成当前房型'
            else:assert page.get_by_label('用餐日期' if kind=='f' else '到访日期',exact=True).input_value()=='2026-01-02'
            for width in (1440,390):
                page.set_viewport_size({'width':width,'height':1000})
                assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
                page.screenshot(path=str(args.output/f'place-branch-form-{kind}-{width}.png'))
        assert api('/admin/archive/places')['total']==before_place_count
        page.set_viewport_size({'width':1440,'height':1000})
        mount('/src/life/ExperiencePage.vue',route='/experiences/h')
        page.get_by_label('住宿、分店或文章',exact=True).fill(brand)
        page.get_by_role('button',name='筛选',exact=True).click()
        page.get_by_label('展示方式',exact=True).select_option('names')
        group=page.locator('.place-group').filter(has_text=brand);group.wait_for()
        assert '3 次入住' in group.inner_text() and '9 晚' in group.inner_text()
        for width in (1440,390):
            page.set_viewport_size({'width':width,'height':1000});group.scroll_into_view_if_needed()
            assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
            page.screenshot(path=str(args.output/f'lodging-name-aggregation-{width}.png'))
        group.get_by_role('button',name='查看各次经历及来源',exact=True).click()
        page.wait_for_function('document.querySelectorAll(".life-entry-card").length===3')
        mount('/src/life/FoodPage.vue',route='/food')
        page.get_by_label('美食 / 餐厅 / 故事',exact=True).fill(meals)
        page.get_by_role('button',name='筛选',exact=True).click()
        page.get_by_label('展示方式',exact=True).select_option('names')
        group=page.locator('.place-group').filter(has_text=meals);group.wait_for()
        assert '3 次用餐' in group.inner_text() and '2 个实际地点' in group.inner_text()
        page.screenshot(path=str(args.output/'food-name-aggregation-390.png'))
        page.get_by_label('展示方式',exact=True).select_option('branches')
        page.wait_for_function('document.querySelectorAll(".place-group").length===2')
        page.screenshot(path=str(args.output/'food-branch-aggregation-390.png'))
        assert api('/admin/content/records/'+aggregation['id'])['body']==aggregation['body']
        page.set_viewport_size({'width':1440,'height':1000})
        mount('/src/admin/ResourceManager.vue',{'mode':'media'})
        page.locator('button.resource-item').filter(has_text=media['filename']).first.click()
        page.locator('summary').filter(has_text='历史版本引用：1').wait_for()
        page.get_by_role('button',name='软删除图片',exact=True).click()
        confirm=page.get_by_role('dialog',name='确认操作',exact=True);confirm.wait_for();assert '历史' in confirm.inner_text()
        page.screenshot(path=str(args.output/'resource-history-only-delete-1440.png'))
        confirm.get_by_role('button',name='取消操作',exact=True).click();confirm.wait_for(state='hidden')
        assert api('/admin/archive/media/'+media['id'])['revision']==media['revision']
        page.get_by_role('button',name='软删除图片',exact=True).click();approve()
        page.get_by_text('图片已移入回收站，文件保留；历史未改写',exact=True).wait_for()
        mount('/src/admin/ResourceManager.vue',{'mode':'places'})
        page.locator('button.resource-item').filter(has_text=entry['name']).first.click()
        page.get_by_role('button',name='直接删除未引用地点',exact=True).click();approve()
        page.wait_for_function('(name)=>!Array.from(document.querySelectorAll("button.resource-item")).some(e=>e.textContent.includes(name))',arg=entry['name'])
        api('/admin/archive/places/'+pid,expected=404)
        mount('/src/admin/MediaTrash.vue')
        page.locator('.trash-grid input[type=checkbox]').first.check()
        page.get_by_role('button',name='永久删除所选图片',exact=True).click();approve()
        page.wait_for_function('document.querySelector(".media-trash")?.textContent.includes("completed")')
        assert not (args.credentials.parent/'media'/'library-v1'/media['id']).exists()
        mount('/src/recovery/HistoryView.vue',route='/admin/history/'+first['id'])
        page.get_by_role('button',name=re.compile(r'^修订 1')).click()
        choices=page.get_by_label('恢复时处理不可用资源',exact=True);choices.wait_for()
        assert choices.locator('article').count()==2
        restore=page.get_by_role('button',name='恢复此版本为新草稿',exact=True);assert restore.is_disabled()
        for article in choices.locator('article').all():article.locator('select').first.select_option('skip')
        assert restore.is_enabled()
        for width in (1440,390):
            page.set_viewport_size({'width':width,'height':1000});choices.scroll_into_view_if_needed()
            assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
            page.screenshot(path=str(args.output/f'history-missing-resource-choices-{width}.png'))
        restore.click();approve();page.get_by_text(re.compile('历史已恢复为新的草稿修订')).wait_for()
        restored=api('/admin/content/records/'+first['id']);saved_entry=json.loads(re.search(r':::lj-entry-v1\n([^\n]+)',restored['body'])[1])
        assert restored['status']=='draft' and saved_entry['id']==entry['id'] and saved_entry['media_ids']==[] and saved_entry['fields']['place_unlinked']=='true'
        assert saved_entry['fields']['check_in']==entry['fields']['check_in'] and saved_entry['fields']['review']==entry['fields']['review']
        assert api('/admin/recovery/history/'+first['id']+'/1')['snapshot']==original_snapshot
        again=api('/admin/content/records/'+first['id'],{**{k:restored[k] for k in ['schema_version','title','body','display_date','status','values']},'expected_revision':restored['revision']},'PUT');assert again['body']==restored['body']
        assert api('/admin/archive/places?q='+entry['name'])['total']==0
        assert not errors,errors;assert not blocked,blocked
        result={'browser':browser.version,'api':'actual loopback FastAPI, real disposable synthetic SQLite schema0023','synthetic_only':True,'three_card_branch_reverse_fill_keeps_own_experience':True,'cancelled_forms_create_no_places':True,'lodging_food_branch_and_name_full_dataset_views':True,'generic_resource_cas_delete_cancel_and_structural_protection':True,'history_only_click_cancel_and_delete':True,'physical_media_purge':True,'place_tombstone_not_revived':True,'explicit_recovery_choices':True,'draft_resave_and_card_identity':True,'original_snapshot_unchanged':True,'screenshots':sorted(p.name for p in args.output.glob('*.png'))}
        (args.output/'browser-results.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n');print(json.dumps(result));browser.close()
if __name__=='__main__':main()
