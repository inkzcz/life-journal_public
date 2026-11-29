import type {Asset,RecordRef} from '../admin/archive'

export type EditorMediaDetail=Asset & {usages?:RecordRef[];usage_counts?:Record<string,number>;purge_operation_id?:string|null}
export const mediaReferenceGroups=[['current','当前有效引用'],['history','历史版本引用'],['inactive','已失效索引'],['trash','回收站引用'],['system','其他保护引用']] as const

// The server's full conservative usage list is authoritative. Never infer that
// hidden images or inactive derived rows are disposable from their appearance.
export function mediaProtection(detail:EditorMediaDetail,recordId?:string){
 const rows=detail.usages??detail.references??[]
 const unique=(category:string)=>new Set(rows.filter(r=>(r.category||'system')===category).map(r=>r.id+':'+(r.revision??''))).size
 return {rows,counts:Object.fromEntries(mediaReferenceGroups.map(([key])=>[key,unique(key)])),
  ownSaved:rows.filter(r=>r.category==='current'&&r.id===recordId).length,
  otherSaved:new Set(rows.filter(r=>r.category==='current'&&r.id!==recordId).map(r=>r.id)).size,
  historyOnly:rows.length>0&&rows.every(r=>r.category==='history'),
  protected:rows.length>0}
}
