// @vitest-environment jsdom
import {createApp,h,nextTick,ref,type App} from 'vue'
import {afterEach,expect,it,vi} from 'vitest'
import HistoryResourceChoices from './HistoryResourceChoices.vue'
const api=vi.hoisted(()=>({request:vi.fn()}));vi.mock('../api',()=>api)
let app:App|undefined,root:HTMLDivElement|undefined
const flush=async()=>{await new Promise(r=>setTimeout(r,0));await nextTick()}
afterEach(()=>{app?.unmount();root?.remove();app=undefined;root=undefined;api.request.mockReset()})
const missing=[{kind:'media',id:'old-media',name:'合成永久删除图片',reason:'purged',note:'原文件不可从历史恢复。'},{kind:'place',id:'old-place',name:'<script>合成旧地点</script>',reason:'deleted',note:'解除关联保留经历文字。'}]
function mount(){const values=ref<any[]>([]),items=ref<any[]>(structuredClone(missing));root=document.createElement('div');document.body.append(root);app=createApp({render:()=>h(HistoryResourceChoices,{items:items.value,modelValue:values.value,'onUpdate:modelValue':value=>{values.value=value}})});app.mount(root);return {values,items}}
it('requires explicit per-resource choices and only stages the selected replacement identity',async()=>{
 const {values}=mount();expect(values.value).toEqual([]);expect(root!.querySelector('script')).toBeNull();expect(root!.textContent).toContain('<script>合成旧地点</script>');
 const actions=root!.querySelectorAll<HTMLSelectElement>('select[aria-labelledby]');actions[0]!.value='skip';actions[0]!.dispatchEvent(new Event('change',{bubbles:true}));await nextTick();
 expect(values.value).toEqual([{kind:'media',id:'old-media',action:'skip'}]);
 actions[1]!.value='replace';actions[1]!.dispatchEvent(new Event('change',{bubbles:true}));await nextTick();
 api.request.mockResolvedValueOnce({items:[{id:'active-target',name:'合成新地点',active:true,city:'甲城',address:'甲街1号'},{id:'inactive-target',name:'停用地点',active:false}]});
 root!.querySelector<HTMLButtonElement>('button')!.click();await flush();
 expect(api.request.mock.calls[0]![0]).toBe('/admin/archive/places?q=&page_size=24');
 const target=root!.querySelectorAll<HTMLSelectElement>('select')[2]!;expect(target.options).toHaveLength(2);target.value='active-target';target.dispatchEvent(new Event('change',{bubbles:true}));await nextTick();
 expect(values.value).toEqual([{kind:'media',id:'old-media',action:'skip'},{kind:'place',id:'old-place',action:'replace',target_id:'active-target'}]);
 expect(api.request.mock.calls.every(([,options])=>!options?.method)).toBe(true);
 actions[1]!.value='';actions[1]!.dispatchEvent(new Event('change',{bubbles:true}));await nextTick();expect(values.value).toHaveLength(1)
})
it('aborts and invalidates a pending search when the missing-resource scope changes',async()=>{
 const {values,items}=mount();const action=root!.querySelector<HTMLSelectElement>('select')!;action.value='replace';action.dispatchEvent(new Event('change',{bubbles:true}));await nextTick();
 let resolve!:(value:any)=>void;api.request.mockImplementationOnce(()=>new Promise(r=>{resolve=r}));root!.querySelector('button')!.click();await nextTick();
 const signal=api.request.mock.calls[0]![1].signal as AbortSignal;items.value=[{...missing[1],id:'different-place'}];await nextTick();expect(signal.aborted).toBe(true);
 resolve({items:[{id:'stale-result',name:'旧搜索结果'}]});await flush();expect(values.value).toEqual([]);expect(root!.textContent).not.toContain('旧搜索结果');expect(root!.querySelector<HTMLInputElement>('input[type=checkbox]')).toBeNull()
})

it('labels deleted tags correctly and searches the canonical tag directory without writes',async()=>{
 const {items,values}=mount();items.value=[{kind:'tag',id:'old-tag',name:'合成旧标签',reason:'deleted',note:'标签不自动复活'}];await nextTick();
 expect(root!.textContent).toContain('标签 · 合成旧标签');const action=root!.querySelector<HTMLSelectElement>('select')!;action.value='replace';action.dispatchEvent(new Event('change',{bubbles:true}));await nextTick();
 api.request.mockResolvedValueOnce({items:[{id:'new-tag',name:'合成新标签'}]});root!.querySelector('button')!.click();await flush();
 expect(api.request.mock.calls[0]![0]).toBe('/admin/tags?q=&page=1');const target=root!.querySelectorAll<HTMLSelectElement>('select')[1]!;target.value='new-tag';target.dispatchEvent(new Event('change',{bubbles:true}));await nextTick();
 expect(values.value).toEqual([{kind:'tag',id:'old-tag',action:'replace',target_id:'new-tag'}]);expect(api.request.mock.calls.every(([,options])=>!options?.method)).toBe(true)
})
