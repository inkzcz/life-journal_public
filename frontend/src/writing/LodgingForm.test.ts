// @vitest-environment jsdom
import {createApp,h,nextTick,reactive,type App} from 'vue'
import {afterEach,beforeEach,expect,it,vi} from 'vitest'
import EntryForm from './EntryForm.vue'
import {blankEntry} from './entries'
const api=vi.hoisted(()=>({request:vi.fn(),uploadImage:vi.fn()}));vi.mock('../api',()=>api)
let app:App,root:HTMLDivElement
const settle=async()=>{await new Promise(r=>setTimeout(r,0));await nextTick()}
beforeEach(()=>{root=document.createElement('div');document.body.append(root);api.request.mockReset().mockResolvedValue({items:[{id:'51000000-0000-4000-8000-000000000001',name:'合成酒店',city:'甲城',region:'合成地区',address:'甲街1号',category:'酒店'}]})})
afterEach(()=>{app?.unmount();root.remove();vi.restoreAllMocks()})
it('lodging offers reverse place choice, fills only base facts, and stages new identity without a POST',async()=>{
 const entry=reactive(blankEntry('h'));entry.name='原草稿名称';Object.assign(entry.fields,{check_in:'2026-12-30',check_out:'2027-01-02',room_type:'保留房型',rating:'4',review:'保留体验'})
 const identity=entry.id;app=createApp({render:()=>h(EntryForm,{value:entry})});app.mount(root)
 const button=Array.from(root.querySelectorAll('button')).find(b=>b.textContent==='查找地点')!;expect(button).toBeTruthy();button.click();await settle()
 const select=root.querySelector<HTMLSelectElement>('[aria-label="关联地点"]')!;select.value='51000000-0000-4000-8000-000000000001';select.dispatchEvent(new Event('change',{bubbles:true}));await settle()
 expect(entry.name).toBe('合成酒店');expect(entry.fields).toMatchObject({city:'甲城',region:'合成地区',address:'甲街1号',check_in:'2026-12-30',check_out:'2027-01-02',room_type:'保留房型',rating:'4',review:'保留体验',place_resolution:'selected'});expect(entry.id).toBe(identity)
 Array.from(root.querySelectorAll('button')).find(b=>b.textContent==='明确创建新地点身份')!.click();await settle()
 expect(entry.fields.place_id).toBe('');expect(entry.fields.place_resolution).toBe('new');expect(api.request.mock.calls.every(([,options])=>!options?.method||options.method==='GET')).toBe(true)
})
it('rejects inverted natural dates without changing draft fields or requesting a place',async()=>{
 const entry=reactive(blankEntry('h'));entry.name='原输入';entry.fields.check_in='2026-01-02';entry.fields.check_out='2026-01-01';const validity=vi.fn()
 app=createApp({render:()=>h(EntryForm,{value:entry,onValidity:validity})});app.mount(root);await settle()
 expect(root.textContent).toContain('退房日期不能早于入住日期');expect(validity).toHaveBeenCalledWith(false);expect(entry.name).toBe('原输入');expect(api.request).not.toHaveBeenCalled()
})
it('normalizes missing lodging type without overwriting an explicit picture choice on mount',async()=>{
 const entry=reactive(blankEntry('h'));delete entry.fields.lodging_type;entry.fields.image_display='thumbnail'
 app=createApp({render:()=>h(EntryForm,{value:entry,creating:true})});app.mount(root);await settle()
 expect(entry.fields.lodging_type).toBe('酒店');expect(entry.fields.image_display).toBe('thumbnail')
})
