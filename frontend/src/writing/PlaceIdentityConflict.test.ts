// @vitest-environment jsdom
import {createApp,h,type App} from 'vue'
import {afterEach,expect,it,vi} from 'vitest'
import PlaceIdentityConflict from './PlaceIdentityConflict.vue'
let app:App|undefined,root:HTMLElement|undefined
afterEach(()=>{app?.unmount();root?.remove()})
it('escapes names, identifies the exact card and original place, and locates without modifying a resource',()=>{
 const id='10000000-0000-4000-8000-000000000001',locate=vi.fn()
 root=document.createElement('div');document.body.append(root);app=createApp({render:()=>h(PlaceIdentityConflict,{detail:{code:'card-place-identity',entry_id:id,entry_name:'<img onerror=alert(1)>',entry_kind_name:'住宿',original_place:{name:'合成旧地点',city:'旧城',address:'1号'},changed_fields:[{field:'city',before:'旧城',after:'新城'}]},onLocate:locate})});app.mount(root)
 expect(root.textContent).toContain('住宿：<img onerror=alert(1)>');expect(root.querySelector('img')).toBeNull()
 expect(root.textContent).toContain('原关联地点：合成旧地点');expect(root.textContent).toContain('城市：旧城 → 新城')
 root.querySelector('button')!.click();expect(locate).toHaveBeenCalledExactlyOnceWith(id)
})
it('does not misinterpret a generic validation error or unsafe locator as a card action',()=>{
 root=document.createElement('div');document.body.append(root);app=createApp({render:()=>h(PlaceIdentityConflict,{detail:{code:'card-place-identity',entry_id:'" onclick="unsafe'}})});app.mount(root)
 expect(root.querySelector('aside')).toBeNull()
})
