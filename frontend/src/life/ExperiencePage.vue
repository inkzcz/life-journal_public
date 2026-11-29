<script setup lang="ts">
import {ref,watch,onUnmounted} from 'vue'
import {useRoute} from 'vue-router'
import {request} from '../api'
import {entryNames,type EntryKind} from '../writing/entries'
import PlaceGroupList from './PlaceGroupList.vue'
import EntryCard from '../writing/EntryCard.vue'
import PrivatePreview from '../admin/PrivatePreview.vue'
const route=useRoute(),data=ref<any>({items:[],total:0}),page=ref(1),filter=ref(''),error=ref('')
const view=ref('experiences'),groupBy=ref('names'),groupKey=ref(''),search=ref(''),city=ref(''),sort=ref('newest'),busy=ref(false);let generation=0,alive=true
function reset(){page.value=1;groupKey.value='';void load()}
function openGroup(key:string){groupBy.value=view.value;view.value='experiences';groupKey.value=key;page.value=1;void load()}
onUnmounted(()=>{alive=false;generation++})
const kind=()=>route.params.kind as EntryKind
async function load(){const mine=++generation;busy.value=true;try{const params=new URLSearchParams({kind:kind(),page:String(page.value),transport_type:filter.value,view:view.value,group_by:groupBy.value,group_key:groupKey.value,search:search.value,city:city.value,sort:sort.value});const value=await request('/experiences?'+params);if(alive&&mine===generation){data.value=value;error.value=''}}catch{if(alive&&mine===generation)error.value='无法读取专题，请重试'}finally{if(alive&&mine===generation)busy.value=false}}
watch(()=>route.params.kind,()=>{page.value=1;filter.value='';view.value='experiences';groupKey.value='';search.value='';city.value='';void load()},{immediate:true})
</script>
<template><main class="experience-page"><RouterLink to="/">返回首页</RouterLink><h1>{{entryNames[kind()]||'经历'}}记录</h1><p>来自文章正文的记录，照片复用原媒体。</p><form v-if="kind()==='t'" @submit.prevent="page=1;load()"><label>交通类型筛选<input v-model="filter" maxlength="100"/></label><button>筛选</button></form><form v-if="kind()==='h'" @submit.prevent="reset"><label>住宿、分店或文章<input v-model="search" maxlength="200" /></label><label>城市<input v-model="city" maxlength="100" /></label><label>展示方式<select aria-label="展示方式" v-model="view" @change="reset"><option value="experiences">按经历</option><option value="branches">按分店（地点 UUID）</option><option value="names">按名称（仅展示聚合）</option></select></label><label>排序<select v-model="sort"><option value="newest">日期由近到远</option><option value="oldest">日期由远到近</option><option value="name">名称</option></select></label><button :disabled="busy">筛选</button></form><p v-if="groupKey">当前限定聚合组 <button class="quiet" :disabled="busy" @click="reset">清除组限定</button></p><p v-if="data.summary">完整筛选结果：{{data.summary.experience_count}} 次经历 · {{data.summary.place_count}} 个已明确地点</p><PlaceGroupList v-if="view!=='experiences'" :groups="data.groups||[]" :lodging="kind()==='h'" :disabled="busy" @open="openGroup"/><p role="status">{{error}}</p><EntryCard v-for="e in data.items" :key="e.record_id+e.id" :entry="e" heading="h2"><template #media><div class="entry-thumbnails"><PrivatePreview v-for="id in e.media_ids" :key="id" :id="id" :alt="e.name"/></div></template><template #footer><RouterLink :to="'/posts/'+e.record_id+'#'+e.anchor">来源：{{e.record_title}}</RouterLink></template></EntryCard><p v-if="!data.total">暂无已发布记录。</p><div class="actions"><button :disabled="busy||page<=1" @click="page--;load()">上一页</button><span>{{page}}</span><button :disabled="busy||page*24>=data.total" @click="page++;load()">下一页</button></div></main></template>
<style scoped>.experience-page{max-width:900px;margin:auto;padding:24px;min-width:0}.experience-topic{padding:20px 0;border-bottom:1px solid var(--line);overflow-wrap:anywhere}.experience-topic dd{margin:0 0 8px}.topic-photos{display:flex;flex-wrap:wrap;gap:8px}.topic-photos img{width:min(200px,100%);height:auto;object-fit:contain}</style>
