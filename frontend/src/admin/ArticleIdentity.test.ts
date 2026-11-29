// @vitest-environment jsdom
import {createApp,h,nextTick,type App} from 'vue'
import {createMemoryHistory,createRouter,RouterView,type Router} from 'vue-router'
import {afterEach,beforeEach,expect,it,vi} from 'vitest'
import WritePage from '../writing/WritePage.vue'
import {blankSite} from '../blog/types'
import {emptyLife} from '../life/types'
import {emptyConnections} from './archive'
import {serializeEntry} from '../writing/entries'

const api=vi.hoisted(()=>({request:vi.fn()}));vi.mock('../api',()=>api)
const type={id:'article-type',name:'文章',slug:'life-journal-article',active:true,version:1,revision:1,fields:[]}
let app:App,root:HTMLDivElement,router:Router,stored:any,failCreate:number,failUpdate:number
let releaseCreate:(()=>void)|undefined,releaseUpdate:(()=>void)|undefined,holdCreate=false,holdUpdate=false
const flush=async()=>{await new Promise(r=>setTimeout(r,0));await nextTick()}
function button(text:string){const found=Array.from(root.querySelectorAll('button')).find(b=>b.textContent?.trim()===text);if(!found)throw Error(text);return found}
function labelled(text:string){const found=Array.from(root.querySelectorAll('label')).find(l=>l.childNodes[0]?.textContent?.trim()===text);if(!found)throw Error(text);return found.querySelector('input,textarea,select') as HTMLInputElement}
async function text(label:string,value:string){const el=labelled(label);el.value=value;el.dispatchEvent(new Event('input',{bubbles:true}));await nextTick()}
async function mode(value:'daily'|'travel'){const el=root.querySelector<HTMLInputElement>('.article-mode input[value="'+value+'"]')!;el.checked=true;el.dispatchEvent(new Event('change',{bubbles:true}));await nextTick()}
async function start(){button('新建记录').click();await flush();await vi.dynamicImportSettled();await flush();await text('记录标题','合成新文章');button('正文编辑').click();await nextTick();button('Markdown 源码').click();await nextTick()}
async function save(){button('保存记录').click();await flush();await flush()}
function writes(){return api.request.mock.calls.filter(([p,o])=>p.startsWith('/admin/content/records')&&['POST','PUT'].includes(o?.method||''))}
beforeEach(async()=>{
 failCreate=0;failUpdate=0;holdCreate=false;holdUpdate=false;releaseCreate=undefined;releaseUpdate=undefined;stored=undefined
 vi.spyOn(window,'confirm').mockReturnValue(true)
 Object.defineProperty(window,'matchMedia',{configurable:true,value:()=>({matches:false,addEventListener(){},removeEventListener(){}})})
 Object.defineProperty(HTMLDialogElement.prototype,'showModal',{configurable:true,value:function(){this.open=true}})
 Object.defineProperty(HTMLDialogElement.prototype,'close',{configurable:true,value:function(){this.open=false;this.dispatchEvent(new Event('close'))}})
 api.request.mockReset().mockImplementation(async(path:string,options?:RequestInit)=>{
  if(path==='/blog/site')return blankSite()
  if(path==='/admin/content/types')return [structuredClone(type)]
  if(path==='/admin/content/types/default-article')return structuredClone(type)
  if(path==='/admin/templates')return []
  if(path.startsWith('/admin/content/records?'))return {items:stored?[structuredClone(stored)]:[],total:stored?1:0}
  if(path==='/admin/content/records'&&options?.method==='POST'){
   if(holdCreate)await new Promise<void>(resolve=>{releaseCreate=resolve})
   if(failCreate)throw Object.assign(new Error('内容类型不存在'),{status:failCreate})
   if(stored)throw Error('Unexpected duplicate create')
   const payload=JSON.parse(String(options.body));expect(payload.type_id).toBe(type.id);expect(payload).not.toHaveProperty('expected_revision')
   stored={...payload,id:'created-record',revision:1,type_name:type.name,type_active:true,current_type_version:1,fields:[],life:payload.life||emptyLife(),connections:{...emptyConnections(),...payload.connections}}
   return structuredClone(stored)
  }
  if(path==='/admin/content/records/created-record'){
   if(!options)return structuredClone(stored)
   if(holdUpdate)await new Promise<void>(resolve=>{releaseUpdate=resolve})
   if(failUpdate)throw Object.assign(new Error(failUpdate===404?'记录不存在':'记录版本冲突'),{status:failUpdate})
   const payload=JSON.parse(String(options.body));expect(payload.expected_revision).toBe(stored.revision);expect(payload).not.toHaveProperty('type_id')
   stored={...stored,...payload,revision:stored.revision+1};return structuredClone(stored)
  }
  if(path.startsWith('/admin/tags'))return {items:[],total:0}
  throw Error('Unexpected request: '+path)
 })
 root=document.createElement('div');document.body.append(root)
 router=createRouter({history:createMemoryHistory(),routes:[{path:'/write/:id?',component:WritePage}]})
 await router.push('/write');await router.isReady();app=createApp({render:()=>h(RouterView)}).use(router);app.mount(root);await flush();await flush()
})
afterEach(()=>{app.unmount();root.remove();vi.restoreAllMocks();vi.useRealTimers()})

it.each(([[],['travel'],['travel','daily'],['travel','daily','travel']] as ('daily'|'travel')[][]).map(sequence=>({sequence})))('first save retains creation identity after recording-mode sequence $sequence',async({sequence})=>{
 await start();await text('记录正文（Markdown）','新建文章正文与 AI 候选文字')
 for(const value of sequence)await mode(value)
 await save();expect(writes()).toHaveLength(1);expect(writes()[0]?.[1]?.method).toBe('POST')
 expect(stored).toMatchObject({id:'created-record',title:'合成新文章',body:'新建文章正文与 AI 候选文字',article:{travel_enabled:sequence.at(-1)==='travel'}})
 expect(router.currentRoute.value.path).toBe('/write/created-record')
 expect(root.textContent).not.toContain('记录不存在或已进入回收站')
})

it.each(['daily','travel'] as const)('publishes a new %s record through exactly one POST',async(value)=>{
 await start();await mode(value);await text('记录正文（Markdown）','发布正文')
 button('发布文章').click();await flush();await flush()
 expect(stored).toMatchObject({status:'published',body:'发布正文',article:{travel_enabled:value==='travel'}})
 expect(writes()).toHaveLength(1);expect(writes()[0]?.[1]?.method).toBe('POST')
})

it('mode changes preserve body, card UUID, unknown fields and media references',async()=>{
 await start()
 const entry={id:'11111111-1111-4111-8111-111111111111',kind:'t' as const,name:'G8533',fields:{description:'原始备注',future_field:'保留'},media_ids:['22222222-2222-4222-8222-222222222222']}
 const body='AI 候选正文\n\n'+serializeEntry(entry)
 await text('记录正文（Markdown）',body);await mode('travel');await mode('daily');await save()
 expect(stored.body).toBe(body);expect(stored.body).toContain(entry.id);expect(stored.body).toContain(entry.media_ids[0]);expect(stored.body).toContain('future_field')
})

it('does not autosave an uncreated record and retains server identity after first save',async()=>{
 await start();await mode('travel');vi.useFakeTimers();await vi.advanceTimersByTimeAsync(4000);expect(writes()).toHaveLength(0)
 vi.useRealTimers();await save();vi.useFakeTimers();await mode('daily');await vi.advanceTimersByTimeAsync(3100);await nextTick()
 expect(writes().map(([,o])=>o?.method)).toEqual(['POST','PUT']);expect(stored.id).toBe('created-record');expect(stored.article.travel_enabled).toBe(false)
})

it('retains draft identity when switching mode and publishing after first save',async()=>{
 await start();await save();await mode('travel');await text('记录正文（Markdown）','既有草稿的新正文');button('发布文章').click();await flush();await flush()
 expect(writes().map(([,o])=>o?.method)).toEqual(['POST','PUT']);expect(stored).toMatchObject({id:'created-record',revision:2,status:'published',body:'既有草稿的新正文'})
})

it('keeps edits made during first creation and never issues a second POST',async()=>{
 await start();holdCreate=true;button('保存记录').click();await flush();expect(releaseCreate).toBeTypeOf('function')
 await mode('travel');await text('记录正文（Markdown）','创建请求期间输入');button('保存记录').click();await flush();expect(writes()).toHaveLength(1)
 holdCreate=false;releaseCreate!();await flush();await flush();await save()
 expect(writes().map(([,o])=>o?.method)).toEqual(['POST','PUT']);expect(stored).toMatchObject({id:'created-record',body:'创建请求期间输入',article:{travel_enabled:true}})
})

it.each([404,409,422,500])('failed first creation (%s) preserves inputs and never invents a record identity',async(status)=>{
 await start();await mode('travel');await text('记录正文（Markdown）','失败后完整保留');failCreate=status;await save()
 expect(stored).toBeUndefined();expect(router.currentRoute.value.path).toBe('/write');expect(labelled('记录标题').value).toBe('合成新文章');expect(labelled('记录正文（Markdown）').value).toBe('失败后完整保留')
 expect(writes()).toHaveLength(1)
 if(status===404)expect(root.textContent).toContain('尚未创建文章记录')
 if(status===500){button('保存记录').click();await flush();expect(writes()).toHaveLength(1)}
})

it.each([404,409])('retains real deleted/conflicting record protection (%s)',async(status)=>{
 await start();await save();await mode('travel');await text('记录正文（Markdown）','服务器错误仍保留');failUpdate=status;await save()
 expect(stored.revision).toBe(1);expect(labelled('记录正文（Markdown）').value).toBe('服务器错误仍保留');expect(writes().at(-1)?.[1]?.method).toBe('PUT')
 expect(root.textContent).toContain(status===404?'记录不存在或已进入回收站':'发生编辑冲突')
})

it('explicitly retries a failed creation without losing the retained draft or inventing an update id',async()=>{
 await start();await mode('travel');await text('记录正文（Markdown）','重试仍然保留的 AI 文字与草稿');failCreate=404;await save()
 expect(root.textContent).toContain('内容类型不存在');expect(stored).toBeUndefined()
 failCreate=0;await save()
 expect(writes().map(([,o])=>o?.method)).toEqual(['POST','POST']);expect(stored).toMatchObject({id:'created-record',body:'重试仍然保留的 AI 文字与草稿',article:{travel_enabled:true}})
 expect(router.currentRoute.value.path).toBe('/write/created-record')
})

it('keeps confirmed identity through rapid repeated mode changes',async()=>{
 await start();await save();await text('记录正文（Markdown）','多次切换后保留')
 for(let i=0;i<20;i++)await mode(i%2?'daily':'travel')
 await mode('travel');await save()
 expect(writes().map(([,o])=>o?.method)).toEqual(['POST','PUT']);expect(stored).toMatchObject({id:'created-record',revision:2,body:'多次切换后保留',article:{travel_enabled:true}})
})
