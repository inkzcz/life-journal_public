// @vitest-environment jsdom
import {createApp,h,nextTick,reactive,type App} from 'vue'
import {afterEach,beforeEach,expect,it,vi} from 'vitest'
import EntryCard from './EntryCard.vue'
import EntryForm from './EntryForm.vue'
import {blankEntry,entryNames,serializeEntry,readEntry,type EntryKind} from './entries'
import {cardImageDefaults,defaultCardImages,imageDisplay,loadCardImageDefaults} from './imagePreferences'
vi.mock('../api',()=>({request:vi.fn(async()=>({is_admin:false})),uploadImage:vi.fn()}))
vi.mock('../admin/PrivatePreview.vue',()=>({default:{props:['id','variant'],setup:(p:any)=>()=>h('img',{'data-private-id':p.id,'data-variant':p.variant})}}))
let app:App|undefined,root:HTMLElement|undefined
const ids=['11111111-1111-4111-8111-111111111111','22222222-2222-4222-8222-222222222222','33333333-3333-4333-8333-333333333333']
beforeEach(()=>{cardImageDefaults.value={values:defaultCardImages(),revision:0};HTMLDialogElement.prototype.showModal=function(){this.open=true};HTMLDialogElement.prototype.close=function(){this.open=false}})
afterEach(()=>{app?.unmount();app=undefined;root?.remove();root=undefined;vi.clearAllMocks()})
function mount(kind:EntryKind,mode:string,count:number){const entry=blankEntry(kind);entry.name='合成卡片';entry.fields.image_display=mode;entry.fields.review='第一行\n第二行';entry.media_ids=ids.slice(0,count);root=document.createElement('div');document.body.append(root);app=createApp({render:()=>h(EntryCard,{entry},{media:()=>h('img',{'data-full-slot':'yes'})})});app.mount(root);return entry}
for(const kind of Object.keys(entryNames) as EntryKind[])for(const mode of ['full','thumbnail','hidden'])for(const count of [0,1,3])it(`${kind} ${mode} ${count} photos preserves body and uses the selected display`,async()=>{
 const entry=mount(kind,mode,count),before=serializeEntry(entry);await nextTick()
 expect(root!.textContent).toContain('第一行\n第二行')
 expect(root!.textContent).not.toContain('image_display')
 if(!count){expect(root!.querySelector('.entry-visuals')).toBeNull();expect(root!.textContent).not.toContain('查看图片（0）')}
 else if(mode==='full'){expect(root!.querySelector('[data-full-slot]')).not.toBeNull();expect(root!.querySelector('.entry-view-images')).toBeNull()}
 else if(mode==='thumbnail'){expect(root!.querySelectorAll('.inline-media-thumbnail figure')).toHaveLength(count);expect(root!.querySelector('[data-full-slot]')).toBeNull()}
 else{expect(root!.querySelector('img')).toBeNull();expect(root!.textContent).toContain(`查看图片（${count}）`);expect(root!.querySelector('[data-full-slot]')).toBeNull();(root!.querySelector('.entry-view-images') as HTMLButtonElement).click();await nextTick();await nextTick();expect(root!.querySelector('dialog[open]')).not.toBeNull();expect(root!.querySelector('img')?.getAttribute('data-private-id')).toBe(ids[0]);expect(root!.textContent).toContain(`1 / ${count}`)}
 expect(serializeEntry(entry)).toBe(before);expect(readEntry(before+'\n')?.attrs).toEqual(entry)
 if(count&&mode!=='full'&&['f','m','g'].includes(kind))expect(root!.querySelector('.card-split.no-media')).not.toBeNull()
})
it('legacy missing or unknown values render full without applying changed global defaults',()=>{
 const value=blankEntry('t');delete value.fields.image_display;expect(imageDisplay(value)).toBe('full');cardImageDefaults.value.values.t='thumbnail';expect(imageDisplay(value)).toBe('full');value.fields.image_display='future-mode';expect(imageDisplay(value)).toBe('full')
})
it('new defaults are copied per card, while copies/serialization keep explicit display and unknown fields',()=>{
 expect(blankEntry('t').fields.image_display).toBe('hidden');for(const kind of ['l','f','m','s','g','h'] as const)expect(blankEntry(kind).fields.image_display).toBe('full')
 cardImageDefaults.value.values.m='thumbnail';const entry=blankEntry('m');entry.name='合成电影';entry.fields.future='保留';cardImageDefaults.value.values.m='hidden';expect(entry.fields.image_display).toBe('thumbnail');expect(readEntry(serializeEntry(entry)+'\n')?.attrs.fields).toEqual(entry.fields)
})
it('loads and validates current site defaults without overwriting historical cards and retains safe defaults on failure',async()=>{
 const {request}=await import('../api');const historical=blankEntry('t');delete historical.fields.image_display
 vi.mocked(request).mockResolvedValueOnce({values:{...defaultCardImages(),t:'thumbnail',f:'hidden'},revision:9});await loadCardImageDefaults();expect(blankEntry('t').fields.image_display).toBe('thumbnail');expect(blankEntry('f').fields.image_display).toBe('hidden');expect(imageDisplay(historical)).toBe('full')
 vi.mocked(request).mockRejectedValueOnce(new Error('synthetic offline'));expect(await loadCardImageDefaults()).toBe(false);expect(cardImageDefaults.value.revision).toBe(9)
})

for(const creating of [true,false])it(`type selection applies defaults only to new cards: ${creating}`,async()=>{
 const entry=reactive(blankEntry('l'));entry.name='合成名称';entry.fields.review='保留备注';entry.media_ids=[ids[0]!]
 root=document.createElement('div');document.body.append(root);app=createApp({render:()=>h(EntryForm,{value:entry,creating})});app.mount(root)
 const select=root.querySelector<HTMLSelectElement>('select[aria-label="记录类型"]')!;select.value='t';select.dispatchEvent(new Event('change',{bubbles:true}));await nextTick()
 expect(entry.fields.image_display).toBe(creating?'hidden':'full');expect(entry.name).toBe('合成名称');expect(entry.fields.review).toBe('保留备注');expect(entry.media_ids).toEqual([ids[0]])
 if(creating){const display=root.querySelector<HTMLSelectElement>('select[aria-label="卡片图片展示方式"]')!;display.value='thumbnail';display.dispatchEvent(new Event('change',{bubbles:true}));await nextTick();select.value='m';select.dispatchEvent(new Event('change',{bubbles:true}));await nextTick();expect(entry.fields.image_display).toBe('thumbnail')}
})
