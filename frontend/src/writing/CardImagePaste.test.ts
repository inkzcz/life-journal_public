// @vitest-environment jsdom
import {createApp,h,nextTick,reactive,type App} from 'vue'
import {afterEach,beforeEach,expect,it,vi} from 'vitest'
import EntryForm from './EntryForm.vue'
import {blankEntry,entryNames,type EntryKind} from './entries'
import {entryImageContextKey} from './entryImageContext'
import {entryDraftStateKey} from './entryTransfer'
vi.mock('../api',()=>({request:vi.fn(async()=>({timezone:'Asia/Shanghai'})),uploadImage:vi.fn(async()=>({id:'11111111-1111-4111-8111-111111111111'}))}))
vi.mock('../admin/PrivatePreview.vue',()=>({default:{props:['id'],setup:(p:any)=>()=>h('img',{'data-private-id':p.id})}}))
let app:App|undefined,root:HTMLElement|undefined
const mid='11111111-1111-4111-8111-111111111111',second='22222222-2222-4222-8222-222222222222'
const pending=vi.fn(),uploaded=vi.fn(),record=reactive({id:'record-a'})
beforeEach(()=>{vi.clearAllMocks();record.id='record-a';HTMLDialogElement.prototype.showModal=function(){this.open=true};HTMLDialogElement.prototype.close=function(){this.open=false}})
afterEach(()=>{app?.unmount();app=undefined;root?.remove();root=undefined})
const tick=async()=>{await nextTick();await new Promise(r=>setTimeout(r,0));await nextTick()}
function mount(kind:EntryKind='m'){const entry=reactive(blankEntry(kind));entry.name='已有合成名称';entry.fields.custom='保留字段';root=document.createElement('div');document.body.append(root);app=createApp({render:()=>h(EntryForm,{value:entry})});app.provide(entryImageContextKey,{recordIdentity:()=>record.id,folderId:()=>undefined,uploaded});app.provide(entryDraftStateKey,pending);app.mount(root);return entry}
function paste(files:File[],text=''){const target=root!.querySelector('textarea,input') as HTMLInputElement;target.focus();const event=new Event('paste',{bubbles:true,cancelable:true}) as ClipboardEvent;Object.defineProperty(event,'clipboardData',{value:{files,getData:(type:string)=>type==='text/plain'?text:''}});target.dispatchEvent(event);return event}
const png=(name='synthetic.png')=>new File(['synthetic bytes'],name,{type:'image/png'})
it.each(Object.keys(entryNames) as EntryKind[])('pastes images into active %s form only and keeps all fields',async kind=>{
 const entry=mount(kind);const spy=vi.fn();root!.addEventListener('paste',spy);const event=paste([png()]);await tick();const {uploadImage}=await import('../api');expect(vi.mocked(uploadImage)).toHaveBeenCalledTimes(1);expect(event.defaultPrevented).toBe(true);expect(spy).not.toHaveBeenCalled();expect(entry.media_ids).toEqual([mid]);expect(entry.name).toBe('已有合成名称');expect(entry.fields.custom).toBe('保留字段');expect(uploaded).toHaveBeenCalledWith(mid);expect(pending.mock.calls.some(call=>call[1]===true)).toBe(true);expect(pending.mock.calls.at(-1)?.[1]).toBe(false)
})
it('leaves ordinary text paste native and preserves mixed clipboard text while uploading image once',async()=>{
 mount();const plain=paste([],'ordinary text');expect(plain.defaultPrevented).toBe(false);const {uploadImage}=await import('../api');expect(uploadImage).not.toHaveBeenCalled();const mixed=paste([png()],'mixed text');await tick();expect(mixed.defaultPrevented).toBe(false);expect(uploadImage).toHaveBeenCalledTimes(1)
})
it('supports multiple and successive images, retains successes, reports failure, and retries the same upload key',async()=>{
 const entry=mount();const {uploadImage}=await import('../api');vi.mocked(uploadImage).mockResolvedValueOnce({id:mid}).mockRejectedValueOnce(new Error('合成上传失败')).mockResolvedValueOnce({id:second});paste([png('first.png'),png('second.png')]);await tick();expect(entry.media_ids).toEqual([mid]);expect(root!.textContent).toContain('合成上传失败');const failedKey=vi.mocked(uploadImage).mock.calls[1]![2];Array.from(root!.querySelectorAll('button')).find(b=>b.textContent==='重试此图片')!.click();await tick();expect(vi.mocked(uploadImage).mock.calls[2]![2]).toBe(failedKey);expect(entry.media_ids).toEqual([mid,second]);expect(entry.name).toBe('已有合成名称')
})
it('rejects unsupported images and oversize before a network request, including retry',async()=>{
 mount();const large=png();Object.defineProperty(large,'size',{value:11*1024*1024});paste([new File(['x'],'synthetic.svg',{type:'image/svg+xml'}),large]);await tick();const {uploadImage}=await import('../api');expect(uploadImage).not.toHaveBeenCalled();expect(root!.textContent).toContain('10MB');Array.from(root!.querySelectorAll('button')).find(b=>b.textContent==='重试此图片')!.click();await tick();expect(uploadImage).not.toHaveBeenCalled()
})
it('does not associate late upload completions after changing article or unmounting a cancelled card',async()=>{
 let resolve!:(v:any)=>void;const {uploadImage}=await import('../api');vi.mocked(uploadImage).mockImplementationOnce(()=>new Promise(r=>resolve=r));const entry=mount();paste([png()]);await nextTick();record.id='record-b';await nextTick();resolve({id:mid});await tick();expect(entry.media_ids).toEqual([]);expect(uploaded).not.toHaveBeenCalled()
 vi.mocked(uploadImage).mockImplementationOnce(()=>new Promise(r=>resolve=r));paste([png()]);await nextTick();app!.unmount();app=undefined;resolve({id:second});await tick();expect(entry.media_ids).toEqual([]);expect(uploaded).not.toHaveBeenCalled()
})
it('unregisters the paste listener on close and does not steal paste into another input',async()=>{
 mount();const other=document.createElement('input');document.body.append(other);other.focus();const event=new Event('paste',{bubbles:true,cancelable:true});Object.defineProperty(event,'clipboardData',{value:{files:[png()],getData:()=>''}});other.dispatchEvent(event);const {uploadImage}=await import('../api');expect(uploadImage).not.toHaveBeenCalled();other.remove();app!.unmount();app=undefined;expect(pending.mock.calls.at(-1)?.[1]).toBe(false)
})
it('changes image display without dropping existing media or unknown field values and sorts without changing IDs',async()=>{
 const entry=mount('t');entry.media_ids=[mid,second];await nextTick();const select=root!.querySelector('[aria-label="卡片图片展示方式"]') as HTMLSelectElement;select.value='thumbnail';select.dispatchEvent(new Event('change',{bubbles:true}));await nextTick();expect(entry.fields.image_display).toBe('thumbnail');expect(entry.media_ids).toEqual([mid,second]);Array.from(root!.querySelectorAll('button')).find(b=>b.textContent==='向后排序')!.click();await nextTick();expect(entry.media_ids).toEqual([second,mid]);expect(entry.fields.custom).toBe('保留字段')
})
