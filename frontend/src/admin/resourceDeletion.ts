import type {RecordRef} from './archive'
export function deletionPlan(rows:RecordRef[],kind:'media'|'place',name:string){
 const categories=rows.map(row=>row.category||'system')
 const blockers=rows.filter((_,index)=>!['history','inactive'].includes(categories[index]!))
 const history=new Set(rows.filter(row=>row.category==='history').map(row=>row.id+':'+(row.revision??''))).size
 const stale=rows.filter(row=>row.category==='inactive').length
 const action=kind==='media'?'移入媒体回收站（磁盘原文件仍保留）':'从地点库删除'
 return {allowed:blockers.length===0,allow_history:history>0,cleanup_stale:stale>0,history,stale,blockers,
  message:`将「${name}」${action}？${history?`有${history}份历史修订，仅保留历史身份，恢复时须明确处理不可用资源。`:''}${stale?`同时仅清理${stale}项已证明失效的派生关联，再复核引用。`:''}当前文章、回收站及其他独立依赖始终受保护；原历史正文不会改写。`,
  blockedMessage:'仍有当前文章、回收站或其他独立保护依赖，请先解除/替换真实引用，再刷新。不会修改原文或历史。'}
}
