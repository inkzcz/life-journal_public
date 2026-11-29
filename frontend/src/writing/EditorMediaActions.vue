<script setup lang="ts">
import {computed,nextTick,onUnmounted,ref,watch} from 'vue'
import {request} from '../api'
import PrivatePreview from '../admin/PrivatePreview.vue'
import {newId} from '../ids'
import {confirmAction} from '../ui/confirm'
import {mediaProtection,mediaReferenceGroups,type EditorMediaDetail} from './editorMedia'

const props=defineProps<{
 mediaId:string;recordId?:string;draftOccurrences:number;disabled?:boolean
 captureDraft:()=>string;canRemoveReference:()=>boolean;removeReference:()=>boolean
 saveArticle?:()=>Promise<boolean>
}>()
const emit=defineEmits<{(e:'pending',pending:boolean):void;(e:'deleted',id:string):void}>()
const open=ref(false),menu=ref(false),busy=ref(false),detail=ref<EditorMediaDetail|null>(null),error=ref(''),notice=ref(''),dialog=ref<HTMLElement|null>(null)
let alive=true,generation=0,reviewedDraft='',previousFocus:HTMLElement|null=null,originalUrl='',mutationLocked=false
let inspection:AbortController|undefined
const protection=computed(()=>detail.value?mediaProtection(detail.value,props.recordId):null)
const canDeleteHistory=computed(()=>!!detail.value&&protection.value?.historyOnly&&props.draftOccurrences<=1&&props.canRemoveReference()&&!busy.value&&!props.disabled)
const canDelete=computed(()=>!!detail.value&&!protection.value?.protected&&props.draftOccurrences<=1&&props.canRemoveReference()&&!busy.value&&!props.disabled)
function pending(value:boolean,lock=false){busy.value=value;if(value&&lock){mutationLocked=true;emit('pending',true)}else if(!value&&mutationLocked){mutationLocked=false;emit('pending',false)}}
async function inspect(){
 if(busy.value||props.disabled)return
 menu.value=false;open.value=true;error.value='';notice.value='';detail.value=null
 previousFocus=document.activeElement instanceof HTMLElement?document.activeElement:null
 const key=++generation,id=props.mediaId;inspection?.abort();const controller=new AbortController();inspection=controller;pending(true)
 const timeout=setTimeout(()=>controller.abort(),15000)
 try{const result=await request('/admin/archive/media/'+encodeURIComponent(id),{signal:controller.signal});if(alive&&key===generation){detail.value=result;reviewedDraft=props.captureDraft();await nextTick();dialog.value?.querySelector<HTMLButtonElement>('header button')?.focus()}}
 catch(e){if(alive&&key===generation)error.value=controller.signal.aborted?'引用检查已取消或超时，请重新检查。':String(e)}finally{clearTimeout(timeout);if(alive&&key===generation)pending(false)}
}
function close(){if(mutationLocked)return;generation++;inspection?.abort();busy.value=false;open.value=false;detail.value=null;previousFocus?.focus()}
function changed(){return reviewedDraft!==props.captureDraft()||!props.canRemoveReference()}
function invalidate(id:string){window.dispatchEvent(new CustomEvent('media-library-changed',{detail:{id}}))}
async function removeOnly(){
 if(busy.value||props.disabled||!props.canRemoveReference())return
 const draft=props.captureDraft(),id=props.mediaId
 if(!await confirmAction('仅从当前选中的正文或卡片位置移除这张图片？原图、其他位置和历史版本保持不变。'))return
 if(id!==props.mediaId||draft!==props.captureDraft()||!props.canRemoveReference()){error.value='当前内容已变化，请重新选择图片。';return}
 if(props.removeReference()){notice.value='已移除当前引用，媒体库原图保留；文章仍需按正常流程保存。';menu.value=false;close()}
 else error.value='当前内容已变化，未移除图片。请重新选择。'
}
async function restore(id:string){
 const trashed=await request('/admin/archive/media-trash/'+encodeURIComponent(id))
 if(trashed.purge_operation_id)throw new Error('图片已有其他删除操作，请核对媒体回收站日志。')
 const result=await request('/admin/archive/media-trash/actions',{method:'POST',body:JSON.stringify({action:'restore',request_key:newId(),confirmation:true,confirm_count:1,items:[{id,expected_revision:trashed.revision}]})})
 if(!['restored','already_active'].includes(result.items?.[0]?.state))throw new Error('图片恢复未确认，请核对媒体回收站；本页草稿仍保留。')
 invalidate(id)
}
async function removeAsset(allowHistory=false){
 if(!(allowHistory?canDeleteHistory.value:canDelete.value)||!detail.value)return
 const id=props.mediaId;error.value='';notice.value='';pending(true,true)
 let deleted=false,deleteAttempted=false
 try{
  if(changed())throw new Error('当前草稿已变化，请重新检查引用后操作。')
  // A preview never grants deletion permission. Refresh immediately and let
  // DELETE recheck every protecting source under the existing database lock.
  const fresh:EditorMediaDetail=await request('/admin/archive/media/'+encodeURIComponent(id))
  if(mediaProtection(fresh,props.recordId).protected&&!(allowHistory&&mediaProtection(fresh,props.recordId).historyOnly)){detail.value=fresh;throw new Error('引用已变化，图片仍受保护，未执行删除。')}
  if(changed()||props.draftOccurrences>1)throw new Error('当前草稿引用已变化，未执行删除。')
  deleteAttempted=true
  await request('/admin/archive/media/'+encodeURIComponent(id),{method:'DELETE',body:JSON.stringify({expected_revision:fresh.revision,...(allowHistory?{allow_history:true}:{})})})
  deleted=true
  if(!alive||id!==props.mediaId||changed())throw new Error('编辑会话或草稿已变化，正在恢复图片。')
  if(!props.removeReference())throw new Error('图片引用提交失败')
  detail.value=null;open.value=false;menu.value=false
  notice.value='图片已移入媒体回收站，原始文件保留；当前草稿引用已移除，其他输入保持不变。'
  emit('deleted',id);invalidate(id);previousFocus?.focus()
 }catch(e){
  // No unprotected physical unlink is introduced here. If the local synchronous
  // commit fails, compensate using the existing version-checked restore route.
  // An ambiguous network result is also checked before telling the user to retry.
  if(deleteAttempted){
   try{
    if(!deleted){try{await request('/admin/archive/media/'+encodeURIComponent(id))}catch(probe:any){if(probe?.status===404)deleted=true;else throw probe}}
    if(deleted){await restore(id);notice.value='图片已恢复为可用状态，草稿保留；请重新检查后操作。'}
   }catch(recovery){error.value='删除结果或恢复结果未确认：'+String(recovery)+' 请勿重复操作，先在媒体回收站核对。';return}
  }
  error.value=String(e)
 }finally{if(alive)pending(false)}
}
async function saveAndInspect(){
 if(!props.saveArticle||busy.value||props.disabled)return
 if(!await confirmAction('将按正常保存流程保存整篇当前文章（含全部未保存修改），再重新检查图片引用。保存可能新增历史保护引用，不保证能够删除图片。继续吗？'))return
 pending(true);error.value=''
 try{if(!await props.saveArticle())throw new Error('文章未保存，图片未删除，草稿保留。')}
 catch(e){error.value=String(e);return}finally{if(alive)pending(false)}
 if(alive)await inspect()
}
async function original(){
 if(busy.value||props.disabled||!await confirmAction('原图可能包含 EXIF、GPS 等私人元数据。确认下载原图？'))return
 menu.value=false;pending(true);error.value=''
 try{const blob=await request('/library-media/'+encodeURIComponent(props.mediaId)+'/original') as Blob;if(!alive)return;if(originalUrl)URL.revokeObjectURL(originalUrl);originalUrl=URL.createObjectURL(blob);const a=document.createElement('a');a.href=originalUrl;a.download='original.'+({'image/jpeg':'jpg','image/png':'png','image/webp':'webp'}[blob.type]||'image');a.click()}
 catch(e){if(alive)error.value=String(e)}finally{if(alive)pending(false)}
}
function keys(e:KeyboardEvent){
 if(e.key==='Escape'){e.preventDefault();e.stopPropagation();close();return}
 if(e.key!=='Tab'||!dialog.value)return
 const buttons=Array.from(dialog.value.querySelectorAll<HTMLElement>('button:not(:disabled),input:not(:disabled),a[href]'))
 if(!buttons.length){e.preventDefault();return}
 const first=buttons[0]!,last=buttons.at(-1)!
 if(e.shiftKey&&(document.activeElement===first||document.activeElement===dialog.value)){e.preventDefault();last.focus()}
 else if(!e.shiftKey&&document.activeElement===last){e.preventDefault();first.focus()}
}
watch(()=>props.mediaId,()=>{generation++;inspection?.abort();menu.value=false;open.value=false;detail.value=null;if(!mutationLocked)busy.value=false})
onUnmounted(()=>{alive=false;generation++;inspection?.abort();if(originalUrl)URL.revokeObjectURL(originalUrl);if(mutationLocked)emit('pending',false)})
</script>
<template><span class="editor-media-actions" @mousedown.stop @click.stop @keydown.stop>
 <button type="button" class="quiet media-action-trigger" :disabled="disabled||busy" aria-label="图片操作" :aria-expanded="menu" @click="menu=!menu">⋯</button>
 <span v-if="menu" class="media-action-menu" role="group" aria-label="图片操作菜单"><button type="button" :disabled="busy||disabled" @click="original">下载原图</button><button type="button" :disabled="busy||disabled" @click="inspect">图片信息与媒体库删除</button><button type="button" :disabled="busy||disabled||!canRemoveReference()" @click="removeOnly">从当前内容移除</button><button type="button" class="quiet" @click="menu=false">收起</button></span>
 <span v-if="notice" role="status" class="media-action-notice">{{notice}}</span><span v-if="error&&!open" role="alert" class="error">{{error}}</span>
 <Teleport to="body"><div v-if="open" class="editor-media-backdrop" @click.self="close"><section ref="dialog" role="dialog" aria-modal="true" aria-label="图片信息与删除确认" tabindex="-1" class="editor-media-dialog card" @keydown="keys">
  <header><h3>图片信息与删除确认</h3><button type="button" class="quiet" :disabled="mutationLocked" @click="close">关闭图片信息</button></header>
  <p v-if="busy" role="status">正在核对或处理图片，请勿关闭页面…</p><p v-if="error" role="alert" class="error">{{error}}</p><p v-if="notice" role="status">{{notice}}</p>
  <template v-if="detail&&protection"><PrivatePreview :id="mediaId" :alt="detail.alt||''" :eager="true"/><h4>{{detail.title||detail.filename}}</h4><p>{{detail.filename}} · {{detail.width}}×{{detail.height}} · {{Math.ceil(detail.size/1024)}} KB</p>
   <p>当前未保存草稿：{{draftOccurrences}} 处；当前已保存文章：{{protection.ownSaved}} 条关联；其他有效文章：{{protection.otherSaved}} 篇；历史版本：{{protection.counts.history}}；回收站：{{protection.counts.trash}}；失效索引：{{protection.counts.inactive}}；其他保护：{{protection.counts.system}}。</p>
   <details v-for="[category,label] in mediaReferenceGroups" :key="category"><summary>{{label}}（{{protection.counts[category]}}）</summary><p v-for="(row,i) in protection.rows.filter(r=>(r.category||'system')===category)" :key="category+i">{{row.title}} · {{row.kind}}{{row.revision?' · 修订 '+row.revision:''}}</p></details>
   <p v-if="protection.protected&&!protection.historyOnly" class="notice">图片仍被保存内容、历史、回收站或其他保留身份引用，不能从媒体库删除。隐藏图片也属于有效引用。可仅移除当前选中引用；其他文章和历史版本不会被修改。失效索引须经现有只读预览及明确安全维护后重新检查。</p>
   <p v-if="draftOccurrences>1" class="notice">当前草稿多处使用此图片，默认只移除选中位置；其他位置未解除前不能删除媒体资源。</p>
   <p>从当前内容移除只修改本页草稿。移入媒体回收站会停用图片并保留原始文件，属于软删除，不是永久删除。永久删除仅在现有媒体回收站的独立确认、引用审计和可恢复文件日志流程中执行。</p>
   <div class="actions"><button type="button" class="quiet" :disabled="busy||disabled||!canRemoveReference()" @click="removeOnly">仅移除当前引用（保留原图）</button><button v-if="saveArticle&&protection.ownSaved" type="button" class="quiet" :disabled="busy||disabled" @click="saveAndInspect">确认保存整篇文章并重新检查</button><button type="button" class="quiet" :disabled="busy||disabled" @click="inspect">重新检查引用</button></div>
   <template v-if="!protection.protected&&draftOccurrences<=1"><p>点击下方按钮即明确移除本页选中引用并将这张图片移入媒体回收站；磁盘文件保留。</p><button type="button" class="danger" :disabled="!canDelete" @click="removeAsset(false)">移入媒体回收站</button></template><template v-else-if="protection.historyOnly&&draftOccurrences<=1"><p>仅历史修订引用：点击下方按钮明确授权停用此图片并移除本页选中引用，原历史保留；以后恢复须跳过、替换或单独恢复图片。磁盘文件暂时保留。</p><button type="button" class="danger" :disabled="!canDeleteHistory" @click="removeAsset(true)">仅历史引用：移入媒体回收站</button></template>
  </template>
 </section></div></Teleport>
</span></template>
<style scoped>
.editor-media-actions{position:relative;display:inline-flex;align-items:center;gap:4px;max-width:100%;flex-wrap:wrap}.media-action-trigger{padding:2px 9px;font-size:1.2rem}.media-action-menu{display:flex;gap:6px;flex-wrap:wrap;padding:6px;border:1px solid var(--ui-line);border-radius:var(--radius,8px);background:var(--ui-card)}.media-action-menu button{font-size:.8rem}.media-action-notice{font-size:.8rem;overflow-wrap:anywhere}.editor-media-backdrop{position:fixed;inset:0;background:#0007;z-index:1500;display:flex;align-items:center;justify-content:center;padding:12px}.editor-media-dialog{width:min(640px,100%);max-height:90dvh;overflow:auto;overflow-wrap:anywhere;background:var(--ui-card);color:var(--ui-ink);padding:20px;border-radius:var(--radius,12px);box-sizing:border-box}.editor-media-dialog header{display:flex;justify-content:space-between;align-items:center;gap:12px}.editor-media-dialog header h3{margin:0}.editor-media-dialog :deep(img){max-width:100%;max-height:220px;object-fit:contain}.media-delete-confirm{display:flex;align-items:flex-start;gap:8px;margin-block:16px}.media-delete-confirm input{width:auto;flex:none}.editor-media-dialog button{max-width:100%;white-space:normal}@media(max-width:420px){.editor-media-dialog{padding:12px}.editor-media-dialog header{align-items:flex-start}.editor-media-dialog .actions{flex-direction:column}}
</style>
