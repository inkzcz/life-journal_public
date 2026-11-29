// @vitest-environment jsdom
import {createApp,nextTick,reactive} from 'vue'
import {afterEach,beforeEach,it,expect,vi} from 'vitest'
import ResourceLifecyclePage from './ResourceLifecyclePage.vue'
const api=vi.hoisted(()=>({request:vi.fn(),confirm:vi.fn()}))
vi.mock('../api',()=>({request:api.request}))
vi.mock('../ui/confirm',()=>({confirmAction:api.confirm}))
const route=reactive({params:{kind:'type',id:'synthetic-id'},fullPath:'/admin/resources/type/synthetic-id'})
vi.mock('vue-router',()=>({useRoute:()=>route}))
const info=()=>({kind:'type',resource:{id:'synthetic-id',name:'合成类型',state:'active',revision:1},references:[],usage_counts:{},owned_metadata:{schema_versions:1},digest:'a'.repeat(64),actions:{delete:true,disable:true,history_confirmation:false,cleanup_stale:false},reason:'无外部引用'})
let root:HTMLDivElement,app:ReturnType<typeof createApp>
async function flush(){for(let i=0;i<8;i++){await Promise.resolve();await nextTick()}}
function button(text:string){return Array.from(root.querySelectorAll('button')).find(b=>b.textContent===text)!}
beforeEach(async()=>{api.request.mockReset().mockResolvedValue(info());api.confirm.mockReset().mockResolvedValue(true);root=document.createElement('div');document.body.append(root);app=createApp(ResourceLifecyclePage);app.mount(root);await flush()})
afterEach(()=>{app.unmount();root.remove()})
it('rechecks fresh digest and disables structural metadata without authorizing deletion scope',async()=>{api.request.mockResolvedValueOnce({...info(),digest:'b'.repeat(64)}).mockResolvedValueOnce({state:'disabled'});button('停用并保留历史').click();await flush();expect(api.request.mock.calls.at(-1)).toEqual(['/admin/resources/type/synthetic-id/disable',{method:'POST',body:JSON.stringify({expected_digest:'b'.repeat(64),confirmation:true})}]);expect(root.textContent).toContain('已停用')})
it('cancellation never mutates and keeps inspection',async()=>{api.confirm.mockResolvedValue(false);button('删除此资源').click();await flush();expect(api.request.mock.calls.every(([,options])=>!options)).toBe(true);expect(root.textContent).toContain('合成类型')})
it('a newly discovered reference blocks deletion before confirmation',async()=>{api.request.mockResolvedValueOnce({...info(),actions:{...info().actions,delete:false},reason:'存在不可变版本依赖'});button('删除此资源').click();await flush();expect(api.confirm).not.toHaveBeenCalled();expect(root.querySelector('[role=alert]')?.textContent).toContain('不可变版本依赖');expect(button('删除此资源').disabled).toBe(true)})
it('one click cannot duplicate an in-flight mutation',async()=>{let resolve!:(v:unknown)=>void;api.request.mockReturnValueOnce(new Promise(r=>{resolve=r}));button('删除此资源').click();button('删除此资源').click();await flush();expect(api.request).toHaveBeenCalledTimes(2);resolve(info());await flush();expect(api.request.mock.calls.filter(([,options])=>options)).toHaveLength(1)})
