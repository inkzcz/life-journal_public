<script setup lang="ts">
import {imageInputAccept,imageUploadHint,supportedImageFile} from '../imageUploads'
import {computed,ref,reactive,watch,onMounted,onBeforeUnmount,inject} from 'vue'
import {newId} from '../ids'
import {entryImageContextKey} from './entryImageContext'
import {editorMediaContextKey} from './editorMediaContext'
import EditorMediaActions from './EditorMediaActions.vue'
import {entryDraftStateKey} from './entryTransfer'
import {imageDisplay,imageDisplayNames,cardImageDefaults,type ImageDisplay} from './imagePreferences'
import InlineMedia from '../reading/InlineMedia.vue'
import {lodgingDateError,lodgingNights,lodgingTypes} from './lodging'
import TransportTimeFields from './TransportTimeFields.vue'
import {entryFields,entryNames,transportTypes,transportType,transportSpecific,type Entry,type TransportType} from './entries'
import PrivatePreview from '../admin/PrivatePreview.vue'
import {request,uploadImage} from '../api'
import type {Asset} from '../admin/archive'
const props=defineProps<{value:Entry;disabled?:boolean;recordDate?:string;creating?:boolean}>()
const emit=defineEmits<{(e:'validity',value:boolean):void}>()
const formRoot=ref<HTMLElement>(),fileInput=ref<HTMLInputElement>(),lightbox=ref<InstanceType<typeof InlineMedia>>()
const mediaContext=inject(editorMediaContextKey,undefined),mediaBusy=ref(false),mediaOwner=Symbol('card-media-mutation')
function mediaPending(value:boolean){mediaBusy.value=value;mediaContext?.setPending(mediaOwner,value)}
function captureMediaDraft(){return (mediaContext?.captureDraft()||'')+'|'+JSON.stringify(props.value)}
function photoOccurrences(id:string){return mediaContext?.occurrences(id,props.value)??props.value.media_ids.filter(value=>value===id).length}
function removePhoto(id:string){const at=props.value.media_ids.indexOf(id);if(at<0)return false;props.value.media_ids.splice(at,1);return true}
function mediaDeleted(id:string){photos.value=photos.value.filter(p=>p.id!==id)}
const imageContext=inject(entryImageContextKey,undefined),reportPending=inject(entryDraftStateKey,undefined),uploadOwner=Symbol('card-image-upload')
const displayTouched=ref(false)
const display=computed({get:()=>imageDisplay(props.value),set:(value:ImageDisplay)=>{displayTouched.value=true;props.value.fields.image_display=value}})
watch(()=>props.value.id,()=>{displayTouched.value=false})
watch(()=>props.value.kind,kind=>{if(kind==='h'&&!props.value.fields.lodging_type)props.value.fields.lodging_type='酒店'},{immediate:true})
watch(()=>props.value.kind,kind=>{if(props.creating&&!displayTouched.value)props.value.fields.image_display=cardImageDefaults.value.values[kind]})
type UploadJob={key:string;file?:File;filename:string;folderId?:string;autoArchive:boolean;status:'uploading'|'error'|'done';message:string;progress:number;generation:number;entryId:string;recordId?:string}
const jobs=ref<UploadJob[]>([]),controllers=new Map<string,AbortController>();let uploadGeneration=0
const uploadBusy=computed(()=>jobs.value.some(j=>j.status==='uploading'))
watch(uploadBusy,value=>reportPending?.(uploadOwner,value),{flush:'sync'})
watch(()=>[props.value.id,imageContext?.recordIdentity()],()=>{uploadGeneration++;for(const c of controllers.values())c.abort();controllers.clear();jobs.value=[];reportPending?.(uploadOwner,false)})
const selectedPhotos=computed(()=>props.value.media_ids.map(id=>({id,alt:props.value.name||'关联照片',caption:'',width:960,align:'center' as const})))
function preview(id:string){const photo=selectedPhotos.value.find(p=>p.id===id);if(photo)void lightbox.value?.open(photo)}
function sortPhoto(index:number,direction:number){const next=index+direction;if(next<0||next>=props.value.media_ids.length)return;[props.value.media_ids[index],props.value.media_ids[next]]=[props.value.media_ids[next]!,props.value.media_ids[index]!]}
const siteZone=ref('');let alive=true,zoneRequested=false
watch(()=>props.value.kind,async kind=>{emit('validity',true);if(kind!=='t'||zoneRequested)return;zoneRequested=true;try{const result=await request('/admin/calendar/notification');if(alive&&typeof result?.timezone==='string')siteZone.value=result.timezone}catch{/* User may select an explicit zone; never guess browser timezone. */}},{immediate:true})
onMounted(()=>document.addEventListener('paste',pasteImages,true))
onBeforeUnmount(()=>{alive=false;uploadGeneration++;document.removeEventListener('paste',pasteImages,true);for(const controller of controllers.values())controller.abort();controllers.clear();reportPending?.(uploadOwner,false);mediaContext?.setPending(mediaOwner,false)})
const vehicle=computed({get:()=>transportType(props.value.fields.transport_type||'高铁／动车'),set:(v:TransportType)=>{const old=props.value.fields.transport_type;if(old&&!transportTypes.includes(old as TransportType)&&!props.value.fields.legacy_transport_type)props.value.fields.legacy_transport_type=old;props.value.fields.transport_type=v}})
const customVehicle=computed({get:()=>props.value.fields.vehicle_name||(vehicle.value==='其他'&&props.value.fields.transport_type!=='其他'?props.value.fields.transport_type||'':''),set:(name:string)=>{props.value.fields.vehicle_name=name}})
const nameLabel=computed(()=>props.value.kind!=='t'?'名称':['高铁／动车','普通列车'].includes(vehicle.value)?'车次':vehicle.value==='飞机'?'航班号':vehicle.value==='轮船'?'航次':'名称或标题')
const lodgingError=computed(()=>props.value.kind==='h'?lodgingDateError(props.value.fields.check_in,props.value.fields.check_out):'')
watch(lodgingError,value=>{if(props.value.kind==='h')emit('validity',!value)},{immediate:true})
const nights=computed(()=>props.value.kind==='h'?lodgingNights(props.value.fields.check_in,props.value.fields.check_out):null)
const common=computed(()=>props.value.kind==='t'?[['departure','出发地'],['destination','目的地'],['description','备注'],...(props.value.fields.review?[['review','个人感受']]:[])]:entryFields[props.value.kind])
const optional=computed(()=>props.value.kind==='t'?transportSpecific[vehicle.value]:[])
const legacy=computed(()=>{const known=new Set([...common.value,...optional.value].map(f=>f[0]));for(const k of ['place_id','transport_type','departure_at','arrival_at','departure_zone','arrival_zone','independent_zones','image_display','place_resolution','place_category','place_request_id','place_unlinked'])known.add(k);return Object.keys(props.value.fields).filter(k=>!known.has(k)&&!!props.value.fields[k]?.trim())})
const suggestions:Record<string,string[]>={meal_period:['早餐','午餐','晚餐','下午茶','夜宵','其他'],show_type:['演唱会','音乐节','音乐会','音乐剧','话剧','其他'],direction:['收到礼物','赠送礼物'],occasion:['生日','纪念日','节日','旅行','日常','其他']}
function fieldLabel(key:string,label:string){return props.value.kind==='g'&&key==='person'?/赠送|送出|送给/.test(props.value.fields.direction||'')?'收礼人':/收到|收下/.test(props.value.fields.direction||'')?'赠送人':'相关人物':label}
const places=ref<any[]>([]),placeSearch=ref('')
async function findPlaces(){try{places.value=(await request('/admin/archive/places?q='+encodeURIComponent(placeSearch.value)+'&page_size=50')).items}catch{error.value='读取地点失败'}}
function choosePlace(){const p=places.value.find(p=>p.id===props.value.fields.place_id);if(!p)return;delete props.value.fields.place_unlinked;props.value.name=p.name;props.value.fields.place_category=p.category||'';for(const key of ['branch_name','city','region','address'])props.value.fields[key]=p[key]||'';if(props.value.kind==='h'&&lodgingTypes.includes(p.category))props.value.fields.lodging_type=p.category;delete props.value.fields.place_request_id;props.value.fields.place_resolution='selected'}
function newPlaceIdentity(){delete props.value.fields.place_unlinked;props.value.fields.place_id='';props.value.fields.place_resolution='new';props.value.fields.place_request_id=newId()}
const photos=ref<Asset[]>([]),search=ref(''),error=ref('')
async function load(){try{photos.value=(await request('/admin/archive/media?q='+encodeURIComponent(search.value)+'&page_size=24')).items;error.value=''}catch{error.value='无法读取媒体，请重试'}}
function toggle(id:string){const i=props.value.media_ids.indexOf(id);if(i>=0)props.value.media_ids.splice(i,1);else if(props.value.media_ids.length<100)props.value.media_ids.push(id)}

async function sendImage(job:UploadJob){
 if(!job.file||!alive||props.disabled||job.generation!==uploadGeneration||job.entryId!==props.value.id||!jobs.value.includes(job))return
 if(!supportedImageFile(job.file)||job.file.size>10*1024*1024){job.status='error';job.message=imageUploadHint;return}
 job.status='uploading';job.message='';const controller=new AbortController();controllers.set(job.key,controller)
 const timeout=setTimeout(()=>controller.abort(),120000),folder=job.folderId
 try{
  const form=new FormData();form.append('file',job.file);form.append('auto_archive',job.autoArchive?'true':'false');if(folder)form.append('folder_id',folder)
  const asset=await uploadImage('/admin/archive/media',form,job.key,controller.signal,value=>job.progress=value) as Asset
  if(!alive||job.generation!==uploadGeneration||job.entryId!==props.value.id||job.recordId!==imageContext?.recordIdentity()||!jobs.value.includes(job))return
  if(!props.value.media_ids.includes(asset.id)){if(props.value.media_ids.length>=100)throw new Error('每张卡片最多关联100张图片；此图片已上传至媒体库，尚未关联');props.value.media_ids.push(asset.id)}
  if(!folder)imageContext?.uploaded(asset.id)
  job.status='done';job.progress=100;job.file=undefined
 }catch(e){if(alive&&job.generation===uploadGeneration&&jobs.value.includes(job)){job.status='error';job.message=String((e as Error).message||e)}}finally{clearTimeout(timeout);controllers.delete(job.key)}
}
function receiveImages(files:File[]){
 if(props.disabled)return
 for(const file of files){
  const job=reactive<UploadJob>({key:newId(),file,filename:file.name,folderId:imageContext?.folderId(),autoArchive:imageContext?.autoArchive?.()!==false,status:'uploading',message:'',progress:0,generation:uploadGeneration,entryId:props.value.id,recordId:imageContext?.recordIdentity()})
  if(props.value.media_ids.length+jobs.value.filter(j=>j.status==='uploading').length>=100){error.value='每张卡片最多关联100张图片';break}
  jobs.value.push(job)
  if(!supportedImageFile(file)||file.size>10*1024*1024){job.status='error';job.message=imageUploadHint;continue}
  void sendImage(job)
 }
}
function pasteImages(event:ClipboardEvent){
 const root=formRoot.value,target=event.target as Node|null
 if(!root||props.disabled||!(target&&root.contains(target)||document.activeElement&&root.contains(document.activeElement)))return
 const files=Array.from(event.clipboardData?.files||[]).filter(file=>supportedImageFile(file)||file.type.startsWith('image/'))
 if(!files.length)return
 // Native text insertion remains available for a mixed clipboard inside text controls.
 const mixed=!!event.clipboardData?.getData('text/plain'),textControl=target instanceof HTMLElement&&!!target.closest('input:not([type=file]),textarea,[contenteditable=true]')
 event.stopImmediatePropagation();if(!mixed||!textControl)event.preventDefault()
 receiveImages(files)
}
function chooseImages(event:Event){const input=event.target as HTMLInputElement;receiveImages(Array.from(input.files||[]));input.value=''}
function discard(job:UploadJob){controllers.get(job.key)?.abort();jobs.value=jobs.value.filter(item=>item!==job)}
</script>
<template><div ref="formRoot" class="entry-form"><fieldset class="entry-fields" :disabled="disabled||mediaBusy"><label>记录类型<select aria-label="记录类型" v-model="value.kind" :disabled="disabled"><option v-for="(name,k) in entryNames" :value="k">{{name}}</option></select></label><label>{{nameLabel}}<input v-model="value.name" maxlength="200" required :disabled="disabled"/></label><template v-if="['l','f','h'].includes(value.kind)"><label>搜索已有地点<input v-model="placeSearch"/></label><button type="button" @click="findPlaces">查找地点</button><label>关联地点<select aria-label="关联地点" v-model="value.fields.place_id" @change="choosePlace"><option value="">{{value.fields.place_unlinked==='true'?'已解除，不自动创建地点':'保存时安全匹配地点'}}</option><option v-if="value.fields.place_id&&!places.some(p=>p.id===value.fields.place_id)" :value="value.fields.place_id">当前已关联地点</option><option v-for="p in places" :key="p.id" :value="p.id">{{p.name}}{{p.branch_name?' · '+p.branch_name:''}} · {{p.region||p.city}}</option></select></label><button type="button" class="quiet" @click="newPlaceIdentity">明确创建新地点身份</button><p v-if="value.fields.place_unlinked==='true'" class="muted">此卡片已明确解除地点关联，保留经历文字；选择具体地点或明确创建新身份后才重新关联。</p><p class="muted">保存文章时才创建或匹配地点；地点资料不会覆盖其他经历。匹配不明确时请选择具体门店。</p></template><label v-if="value.kind==='t'">交通类型<select aria-label="交通类型" v-model="vehicle" :disabled="disabled"><option v-for="type in transportTypes" :key="type">{{type}}</option></select></label><label v-for="[key,label,type] in common" :key="key">{{fieldLabel(key!,label!)}}<select v-if="key==='lodging_type'" v-model="value.fields.lodging_type"><option v-for="type in lodgingTypes" :key="type">{{type}}</option></select><textarea v-else-if="key==='review'||key==='description'" v-model="value.fields[key]" rows="3" maxlength="4000" :disabled="disabled"/><input v-else v-model="value.fields[key!]" :type="type||'text'" :list="suggestions[key!]?'entry-options-'+value.id+'-'+key:undefined" maxlength="4000" :disabled="disabled"/><datalist v-if="suggestions[key!]" :id="'entry-options-'+value.id+'-'+key"><option v-for="option in suggestions[key!]" :key="option" :value="option"/></datalist></label><p v-if="value.kind==='h'&&nights!==null" role="status">住宿 {{nights}} 晚（自然日期差）</p><p v-if="lodgingError" role="alert">{{lodgingError}}</p><TransportTimeFields v-if="value.kind==='t'" :value="value" :site-zone="siteZone" :record-date="recordDate" :disabled="disabled" @validity="emit('validity',$event)"/><details v-if="optional.length" :open="optional.some(([key])=>!!value.fields[key])"><summary>更多信息（选填）</summary><label v-for="[key,label] in optional" :key="key">{{label}}<input v-if="key==='vehicle_name'" v-model="customVehicle" maxlength="4000" :disabled="disabled"/><input v-else v-model="value.fields[key]" maxlength="4000" :disabled="disabled"/></label></details><details v-if="legacy.length" open><summary>历史兼容信息（已保留）</summary><label v-for="key in legacy" :key="key">{{entryFields[value.kind].find(f=>f[0]===key)?.[1]||key}}<textarea v-model="value.fields[key]" rows="2" maxlength="4000" :disabled="disabled"/></label></details><details open><summary>票据和相关照片（已选 {{value.media_ids.length}} 张）</summary><label>图片展示方式<select aria-label="卡片图片展示方式" v-model="display" :disabled="disabled"><option v-for="(label,value) in imageDisplayNames" :key="value" :value="value">{{label}}</option></select></label><p class="muted">隐藏仅影响阅读展示，图片及其引用仍保留。可在此直接粘贴截图，或选择文件上传。</p><p class="muted">{{imageUploadHint}}</p><button type="button" class="quiet" :disabled="disabled" @click="fileInput?.click()">上传卡片图片</button><input ref="fileInput" type="file" :accept="imageInputAccept" multiple hidden @change="chooseImages"/><ul v-if="jobs.length" aria-label="卡片图片上传状态"><li v-for="job in jobs" :key="job.key">{{job.filename}} · {{job.status==='done'?'已上传并关联当前卡片':job.status==='uploading'?'正在上传 '+job.progress+'%':job.message}}<button v-if="job.status==='error'" type="button" class="quiet" :disabled="disabled" @click="sendImage(job)">重试此图片</button><button v-if="job.status!=='done'" type="button" class="quiet" @click="discard(job)">取消此上传</button></li></ul><label>搜索媒体<input v-model="search" :disabled="disabled"/></label><button type="button" :disabled="disabled" @click="load">选择已有照片</button><p role="status">{{error}}</p><div class="entry-media"><button v-for="p in photos" :key="p.id" type="button" :aria-pressed="value.media_ids.includes(p.id)" :disabled="disabled" @click="toggle(p.id)"><PrivatePreview :id="p.id" :alt="p.alt"/>{{p.title||p.filename}}</button></div><div v-for="(id,index) in value.media_ids" :key="id" class="entry-selected"><button type="button" class="quiet entry-photo-preview" :aria-label="'查看卡片图片 '+(index+1)" @click="preview(id)"><PrivatePreview :id="id" alt="关联照片"/></button><button type="button" class="quiet" :disabled="disabled||index===0" @click="sortPhoto(index,-1)">向前排序</button><button type="button" class="quiet" :disabled="disabled||index===value.media_ids.length-1" @click="sortPhoto(index,1)">向后排序</button><EditorMediaActions :media-id="id" :record-id="mediaContext?.recordIdentity()||imageContext?.recordIdentity()" :draft-occurrences="photoOccurrences(id)" :capture-draft="captureMediaDraft" :can-remove-reference="()=>value.media_ids.includes(id)" :remove-reference="()=>removePhoto(id)" :save-article="mediaContext?.saveArticle" :disabled="disabled||uploadBusy||mediaBusy" @pending="mediaPending" @deleted="mediaDeleted"/></div><InlineMedia ref="lightbox" :images="[]" :photos="selectedPhotos"/></details></fieldset></div></template>
<style scoped>.entry-form{min-width:0}.entry-fields{border:0;margin:0;padding:0;min-width:0}.entry-form label{display:block}.entry-form input,.entry-form select,.entry-form textarea{width:100%;max-width:100%;box-sizing:border-box}.entry-media{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:8px}.entry-media img,.entry-selected img{max-width:100%;max-height:120px}.entry-media button[aria-pressed=true]{outline:2px solid var(--accent)}.entry-selected{display:inline-flex;flex-direction:column;gap:4px;vertical-align:top;width:45%;margin:2%;min-width:0}.entry-selected button{max-width:100%;white-space:normal;overflow-wrap:anywhere}.entry-photo-preview{padding:0;min-height:0}.body-editor .entry-form textarea{min-height:6em;height:auto}
</style>
