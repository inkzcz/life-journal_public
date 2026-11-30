<script setup lang="ts">
import {computed} from 'vue'
const props=defineProps<{detail?:unknown}>()
const emit=defineEmits<{(e:'locate',id:string):void}>()
const labels:Record<string,string>={name:'名称',country:'国家',city:'城市',region:'地区',address:'地址',branch_name:'分店'}
const conflict=computed(()=>{
 const d=props.detail as any
 if(d?.code!=='card-place-identity'||typeof d.entry_id!=='string'||!/^[0-9a-f-]{36}$/i.test(d.entry_id))return null
 return {...d,changes:Array.isArray(d.changed_fields)?d.changed_fields.filter((c:any)=>c&&typeof c.field==='string'&&labels[c.field]&&typeof c.before==='string'&&typeof c.after==='string'):[]}
})
</script>
<template><aside v-if="conflict" class="place-identity-conflict" aria-label="地点身份冲突"><strong>{{conflict.entry_kind_name||'卡片'}}：{{conflict.entry_name||'未命名卡片'}}</strong><small>卡片 {{conflict.entry_id}}</small><p v-if="conflict.original_place">原关联地点：{{conflict.original_place.name}}{{conflict.original_place.branch_name?' · '+conflict.original_place.branch_name:''}} · {{conflict.original_place.city}} {{conflict.original_place.address}}</p><ul v-if="conflict.changes.length"><li v-for="c in conflict.changes" :key="c.field">{{labels[c.field]}}：{{c.before||'未填写'}} → {{c.after||'未填写'}}</li></ul><p>当前草稿保留。定位后打开“编辑卡片”，选择具体地点，或明确创建新地点；不会自动改写共享地点。</p><button type="button" class="quiet" @click="emit('locate',conflict.entry_id)">定位卡片</button></aside></template>
<style scoped>.place-identity-conflict{margin:10px 0;padding:12px;border:1px solid var(--ui-danger,#b53030);border-radius:var(--ui-radius,10px);color:var(--ui-ink);background:var(--ui-card);font-size:13px;overflow-wrap:anywhere}.place-identity-conflict small{display:block;color:var(--ui-muted);margin-top:5px}.place-identity-conflict p{margin:7px 0}.place-identity-conflict ul{padding-left:20px}</style>
