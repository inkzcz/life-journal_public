// @vitest-environment jsdom
import { createApp,nextTick,type App } from 'vue'
import { beforeEach,afterEach,expect,it,vi } from 'vitest'
import ResourceManager from './ResourceManager.vue'
import ConnectionsEditor from './ConnectionsEditor.vue'
import PrivatePreview from './PrivatePreview.vue'
import { emptyConnections,connectionsPayload } from './archive'
const api=vi.hoisted(()=>({request:vi.fn()}));vi.mock('../api',()=>api)
let app:App|undefined,root:HTMLDivElement
const flush=async()=>{await new Promise(r=>setTimeout(r,0));await nextTick()}
function button(text:string){const e=Array.from(root.querySelectorAll('button')).find(e=>e.textContent?.trim()===text);if(!e)throw Error(text);return e}
async function input(label:string,value:string){const e=Array.from(root.querySelectorAll('label')).find(e=>e.childNodes[0]?.textContent?.trim()===label)?.querySelector('input,textarea') as HTMLInputElement;e.value=value;e.dispatchEvent(new Event('input',{bubbles:true}));await nextTick()}
beforeEach(()=>{root=document.createElement('div');document.body.append(root);URL.createObjectURL=vi.fn(()=> 'blob:synthetic');URL.revokeObjectURL=vi.fn();vi.spyOn(window,'confirm').mockReturnValue(true);api.request.mockReset().mockImplementation(async(path:string,options?:RequestInit)=>path.includes('/library-media/')?new Blob():options?{id:'place-1',revision:1,...JSON.parse(String(options.body))}:{items:[],total:0})})
afterEach(()=>{app?.unmount();app=undefined;root.remove();vi.restoreAllMocks()})
it('creates provider-neutral places with a normal form and paired nullable coordinates',async()=>{app=createApp(ResourceManager,{mode:'places'});app.mount(root);await flush();button('新建地点').click();await flush();await input('地点名称','自由地点');await input('地点类别','自定义类别');await input('纬度（可选）','0');await input('经度（可选）','0');root.querySelector('.resource-detail form')!.dispatchEvent(new Event('submit',{bubbles:true,cancelable:true}));await flush();const call=api.request.mock.calls.find(([,o])=>o?.method==='POST')!;expect(JSON.parse(call[1].body)).toMatchObject({name:'自由地点',category:'自定义类别',latitude:'0',longitude:'0'})})
it('retains unsaved resource metadata when a conflict is returned',async()=>{app=createApp(ResourceManager,{mode:'places'});app.mount(root);await flush();button('新建地点').click();await flush();await input('地点名称','保留输入');api.request.mockRejectedValueOnce(Error('数据已被其他页面修改'));root.querySelector('.resource-detail form')!.dispatchEvent(new Event('submit',{bubbles:true,cancelable:true}));await flush();expect(root.querySelector('[role=alert]')?.textContent).toContain('其他页面');expect(root.querySelector<HTMLInputElement>('.resource-detail input')?.value).toBe('保留输入')})
it('keeps media ordering, one cover and stable IDs when serializing connections',async()=>{const value=emptyConnections();value.media=[{id:'a',cover:true,caption:'甲',asset:{id:'a',title:'图甲',alt:''} as any},{id:'b',cover:false,caption:'乙',asset:{id:'b',title:'图乙',alt:''} as any}];app=createApp(ConnectionsEditor,{value,disabled:false});app.mount(root);await flush();button('图片下移').click();await nextTick();button('设为封面').click();await nextTick();const p=connectionsPayload(value);expect(p.media.map(m=>m.id)).toEqual(['b','a']);expect(p.media.filter(m=>m.cover)).toHaveLength(1);button('解除图片关联').click();await nextTick();expect(value.media).toHaveLength(1);expect(api.request.mock.calls.every(([,o])=>!o?.method||o.method==='GET')).toBe(true)})
it('searches generic records and stages a directed relationship without writing immediately',async()=>{api.request.mockResolvedValue({items:[{id:'target',title:'任意类型记录',type_id:'type'}],total:1});const value=emptyConnections();app=createApp(ConnectionsEditor,{value,recordId:'source',disabled:false});app.mount(root);button('选择关联记录').click();await flush();button('任意类型记录添加关联').click();await nextTick();expect(connectionsPayload(value).links).toEqual([{id:'target',label:'相关内容'}]);expect(api.request).toHaveBeenCalledWith('/admin/content/records?q=&page=1&page_size=12')})
it('loads only authenticated preview blobs and releases their object URLs',async()=>{app=createApp(PrivatePreview,{id:'image-id',alt:'私人图片'});app.mount(root);await flush();expect(api.request).toHaveBeenCalledWith('/library-media/image-id/thumbnail',{signal:expect.any(AbortSignal)});expect(root.querySelector('img')?.alt).toBe('私人图片');app.unmount();app=undefined;expect(URL.revokeObjectURL).toHaveBeenCalledWith('blob:synthetic')})

it('renders the complete usage list instead of the legacy per-record summary',async()=>{
 const place={id:'synthetic-place',name:'合成完整引用地点',city:'',country:'',region:'',address:'',category:'地点',notes:'',latitude:null,longitude:null,active:true,revision:1};
 const current={id:'same-record',title:'合成同一来源文章',type_id:'type',deleted:false,kind:'正文卡片',category:'current'};
 const history={...current,kind:'历史修订',category:'history',revision:1};
 api.request.mockImplementation(async(path:string)=>path==='/admin/archive/places/synthetic-place'?{...place,references:[history],usages:[current,history]}:path.startsWith('/admin/archive/places?')?{items:[place],total:1}:{items:[],total:0});
 app=createApp(ResourceManager,{mode:'places'});app.mount(root);await flush();
 Array.from(root.querySelectorAll('button')).find(b=>b.textContent?.includes(place.name))!.click();await flush();
 expect(root.textContent).toContain('当前有效引用：1');expect(root.textContent).toContain('历史版本引用：1');
 expect(root.querySelector('a[href="/admin/history/same-record"]')?.textContent).toContain('修订1')
})
