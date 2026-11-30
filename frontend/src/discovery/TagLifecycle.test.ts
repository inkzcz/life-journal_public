// @vitest-environment jsdom
import {createApp,nextTick} from 'vue'
import {beforeEach,afterEach,it,expect,vi} from 'vitest'
import TagAdmin from './TagAdmin.vue'
const api=vi.hoisted(()=>({request:vi.fn(),confirm:vi.fn()}))
vi.mock('../api',()=>({request:api.request}))
vi.mock('../ui/confirm',()=>({confirmAction:api.confirm}))
let root:HTMLDivElement,app:ReturnType<typeof createApp>
const state={resource:{name:'合成历史标签'},actions:{delete:true},usage_counts:{history:2},digest:'a'.repeat(64)}
async function flush(){for(let i=0;i<10;i++){await Promise.resolve();await nextTick()}}
function remove(){Array.from(root.querySelectorAll('button')).find(b=>b.textContent==='删除未使用标签')!.click()}
beforeEach(async()=>{api.request.mockReset().mockImplementation((path:string)=>Promise.resolve(path.startsWith('/admin/tags?')?{items:[{id:'synthetic-tag',name:'合成历史标签',records:0,journals:0}],total:1}:state));api.confirm.mockReset().mockResolvedValue(true);root=document.createElement('div');document.body.append(root);app=createApp(TagAdmin);app.mount(root);await flush()})
afterEach(()=>{app.unmount();root.remove()})
it('counts historical references and sends explicit consent with fresh CAS',async()=>{remove();await flush();expect(api.confirm.mock.calls[0]?.[0]).toContain('2份历史引用');expect(api.request.mock.calls.find(([p])=>p.endsWith('/delete'))).toEqual(['/admin/resources/tag/synthetic-tag/delete',{method:'POST',body:JSON.stringify({expected_digest:state.digest,confirmation:true,allow_history:true})}])})
it('cancels without mutation and refuses new live dependencies before confirming',async()=>{api.confirm.mockResolvedValueOnce(false);remove();await flush();expect(api.request.mock.calls.every(([,options])=>!options)).toBe(true);api.request.mockImplementation((path:string)=>Promise.resolve(path.startsWith('/admin/tags?')?{items:[],total:0}:{...state,actions:{delete:false},reason:'存在其他保护引用'}));api.confirm.mockClear();remove();await flush();expect(api.confirm).not.toHaveBeenCalled();expect(root.querySelector('[role=alert]')?.textContent).toContain('其他保护引用')})

it('global deletion explicitly includes historical and trash effects in its one-click consent',async()=>{
 api.request.mockImplementation((path:string)=>Promise.resolve(path.startsWith('/admin/tags?')?{items:[{id:'synthetic-tag',name:'合成历史标签',records:0,journals:0}],total:1}:{count:1,records:[{deleted:true}],can_delete_everywhere:true,usage_counts:{history:2},confirmation_token:'b'.repeat(64)}))
 Array.from(root.querySelectorAll('button')).find(b=>b.textContent==='全局删除并解除当前关联')!.click();await flush()
 expect(api.confirm.mock.calls[0]?.[0]).toContain('回收站1篇');expect(api.confirm.mock.calls[0]?.[0]).toContain('2份历史身份')
 expect(api.request.mock.calls.find(([path])=>path.endsWith('/delete-everywhere'))).toEqual(['/admin/tags/synthetic-tag/delete-everywhere',{method:'POST',body:JSON.stringify({name:'合成历史标签',confirmation_token:'b'.repeat(64),allow_history:true})}])
})
it('global deletion cannot bypass a merged identity or unknown independent reference',async()=>{
 api.request.mockResolvedValue({can_delete_everywhere:false,usage_counts:{system:1}})
 Array.from(root.querySelectorAll('button')).find(b=>b.textContent==='全局删除并解除当前关联')!.click();await flush()
 expect(api.confirm).not.toHaveBeenCalled();expect(api.request.mock.calls.every(([,options])=>!options)).toBe(true);expect(root.querySelector('[role=alert]')?.textContent).toContain('合并别名')
})
