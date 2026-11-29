<script setup lang="ts">
import {ref,onMounted,watch,onUnmounted} from 'vue'
import {useRoute} from 'vue-router'
import {request} from '../api'
import {confirmAction} from '../ui/confirm'
import ResourceReferences from './ResourceReferences.vue'
import type {RecordRef} from './archive'
type Inspection={kind:string;resource:{id:string;name:string;state:string;revision:number|null};references:RecordRef[];usage_counts:Record<string,number>;owned_metadata:Record<string,number>;digest:string;actions:{delete:boolean;disable:boolean;history_confirmation:boolean;cleanup_stale:boolean};reason:string}
const route=useRoute(),info=ref<Inspection|null>(null),error=ref(''),notice=ref(''),busy=ref(false)
let generation=0,alive=true
function path(){return '/admin/resources/'+encodeURIComponent(String(route.params.kind))+'/'+encodeURIComponent(String(route.params.id))}
async function load(){const mine=++generation;info.value=null;error.value='';try{const value=await request(path());if(alive&&mine===generation)info.value=value}catch(e){if(alive&&mine===generation)error.value=String(e)}}
async function act(action:'delete'|'disable'){
 if(busy.value||!info.value)return
 busy.value=true;error.value='';notice.value=''
 const source=path(),mine=++generation
 try{
  const fresh=await request(source) as Inspection
  if(!alive||mine!==generation||source!==path())return
  info.value=fresh
  if(!fresh.actions[action])throw Error(fresh.reason)
  const message=action==='disable'?`停用「${fresh.resource.name}」？历史结构、内容及共享资源保留；停用不会伪装成物理删除。`:`删除「${fresh.resource.name}」？${fresh.kind==='media'?'图片只移入回收站，磁盘文件仍保留。':''}${fresh.actions.history_confirmation?'存在历史引用：原历史保持不变，恢复时必须明确处理不可用资源。':''}${fresh.actions.cleanup_stale?'仅清理已证明失效的派生关联，并重新核验。':''}只处理本资源及其专属元数据，不删除其他文章或共享媒体。`
  if(!await confirmAction(message)||!alive||mine!==generation||source!==path())return
  const value=await request(source+'/'+action,{method:'POST',body:JSON.stringify({expected_digest:fresh.digest,confirmation:true,...(action==='delete'?{allow_history:fresh.actions.history_confirmation,cleanup_stale:fresh.actions.cleanup_stale}:{})})})
  if(alive&&mine===generation){notice.value=action==='disable'?'已停用；旧内容和历史仍保留。':value.state==='trashed'?'图片已移入回收站；文件保留。':'已删除本资源；共享内容和原历史未改写。';info.value=null}
 }catch(e){if(alive&&mine===generation)error.value=String(e)}finally{if(alive)busy.value=false}
}
function record(id:string){window.location.assign('/write/'+encodeURIComponent(id))}
onMounted(load);watch(()=>route.fullPath,()=>{notice.value='';void load()});onUnmounted(()=>{alive=false;generation++})
</script>
<template><main class="content card"><h1>资源依赖与生命周期</h1><p>先核验真实依赖；删除、停用和解除引用是不同操作。历史版本不会被改写。</p><p v-if="error" role="alert" class="error">{{error}}</p><p v-if="notice" role="status">{{notice}}</p><template v-if="info"><h2>{{info.resource.name}}</h2><p>状态：{{info.resource.state}} · 身份：{{info.resource.id}}</p><p>{{info.reason}}</p><ResourceReferences :references="info.references" :disabled="busy" @record="record"/><details v-if="Object.keys(info.owned_metadata).length"><summary>仅本资源拥有的元数据</summary><p v-for="(count,key) in info.owned_metadata" :key="key">{{key}}：{{count}}</p></details><div class="actions"><button class="danger" :disabled="busy||!info.actions.delete" @click="act('delete')">{{info.kind==='media'?'移入图片回收站':'删除此资源'}}</button><button v-if="info.actions.disable" :disabled="busy" @click="act('disable')">停用并保留历史</button></div></template><button class="quiet" :disabled="busy" @click="load">重新核验依赖</button></main></template>
