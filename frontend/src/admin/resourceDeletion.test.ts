import {expect,it} from 'vitest'
import {deletionPlan} from './resourceDeletion'
const ref=(category:any)=>({id:'synthetic',title:'合成来源',category,revision:2,deleted:false,type_id:'type'})
it('allows unreferenced resources without granting history or cleanup consent',()=>{
 const plan=deletionPlan([],'media','合成照片');expect(plan.allowed).toBe(true);expect(plan.allow_history).toBe(false);expect(plan.cleanup_stale).toBe(false);expect(plan.message).toContain('原文件仍保留')
})
it('requires an explicit history-only action and counts distinct revisions',()=>{
 const rows=[ref('history'),ref('history'),{...ref('history'),revision:3},ref('inactive')];const plan=deletionPlan(rows,'place','合成地点');expect(plan.allowed).toBe(true);expect(plan.history).toBe(2);expect(plan.allow_history).toBe(true);expect(plan.cleanup_stale).toBe(true);expect(plan.message).toContain('原历史正文不会改写')
})
it.each(['current','trash','system',undefined])('never treats %s as a cleanup or historical exception',category=>{
 const plan=deletionPlan([ref('history'),ref(category)],'media','合成照片');expect(plan.allowed).toBe(false);expect(plan.blockers).toHaveLength(1)
})
