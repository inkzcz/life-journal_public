<script setup lang="ts">
import {ref,onMounted,onBeforeUnmount} from 'vue'
import {request} from '../api'
import {entryNames,type EntryKind} from '../writing/entries'
import {cardImageDefaults,defaultCardImages,loadCardImageDefaults,imageDisplayNames,type CardImageDefaults} from '../writing/imagePreferences'
const draft=ref<CardImageDefaults>(defaultCardImages()),revision=ref(0),busy=ref(false),ready=ref(false),error=ref(''),notice=ref('')
let alive=true
onMounted(async()=>{const loaded=await loadCardImageDefaults();if(alive&&loaded){draft.value={...cardImageDefaults.value.values};revision.value=cardImageDefaults.value.revision;ready.value=true}else if(alive)error.value='无法读取卡片图片默认值，未启用修改；请重新打开页面重试'})
onBeforeUnmount(()=>alive=false)
async function save(){busy.value=true;error.value='';try{const result=await request('/admin/blog/card-image-defaults',{method:'PUT',body:JSON.stringify({values:draft.value,expected_revision:revision.value})});cardImageDefaults.value={values:{...result.values},revision:result.revision};if(alive){revision.value=result.revision;notice.value='新建卡片的默认方式已保存；已有正文、卡片及历史版本不变'}}catch(e){if(alive)error.value=String(e)}finally{if(alive)busy.value=false}}
function cancel(){draft.value={...cardImageDefaults.value.values};revision.value=cardImageDefaults.value.revision;error.value='';notice.value='已取消未保存修改'}
</script>
<template><section class="card-image-defaults" aria-label="生活卡片图片默认展示方式"><h3>生活卡片图片默认展示方式</h3><p>仅用于此后新建卡片；每张卡片可以单独调整。历史卡片缺少配置时继续原有完整展示，不批量改写正文。</p><fieldset :disabled="busy||!ready"><label v-for="(name,kind) in entryNames" :key="kind">{{name}}<select :aria-label="name+'卡片默认图片展示'" v-model="draft[kind as EntryKind]"><option v-for="(label,value) in imageDisplayNames" :key="value" :value="value">{{label}}</option></select></label></fieldset><div class="actions"><button type="button" :disabled="busy||!ready" @click="save">保存卡片图片默认值</button><button type="button" class="quiet" :disabled="busy||!ready" @click="cancel">取消卡片图片默认值修改</button></div><p role="status">{{notice}}</p><p v-if="error" role="alert">{{error}}；输入已保留，请核对配置版本后重试。</p></section></template>
<style scoped>.card-image-defaults{margin-top:16px;border-top:1px solid var(--line,var(--ui-line));padding-top:12px}fieldset{border:0;padding:0;display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:8px}label{display:block;min-width:0}select{width:100%;max-width:100%}.actions{display:flex;flex-wrap:wrap;gap:8px;margin-top:8px}</style>
