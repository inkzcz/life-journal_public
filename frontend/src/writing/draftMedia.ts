import {marked} from 'marked'
import {bodyMedia} from './body'
import {entryLocations, type Entry} from './entries'
const uuid='[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}'
const validId=new RegExp('^'+uuid+'$')
const privateImage=new RegExp('^(?:/api)?/(?:library-media|media)/('+uuid+')(?:/(?:preview|thumbnail))?$')
function indexMedia(source:string,format:number){
 const counts=new Map<string,number>(),cards=new Map<string,Entry>()
 const add=(id:string)=>counts.set(id,(counts.get(id)||0)+1)
 for(const item of bodyMedia(source,format))add(item.id)
 for(const card of entryLocations(source)){cards.set(card.entry.id,card.entry);for(const id of card.entry.media_ids)add(id)}
 marked.walkTokens(marked.lexer(source),token=>{if(token.type==='image'){const match=privateImage.exec(token.href.split(/[?#]/,1)[0]||'');if(match)add(match[1]!)}})
 return {counts,cards}
}
function count(index:ReturnType<typeof indexMedia>,id:string,replacement?:Entry){
 if(!validId.test(id))return 0
 let value=index.counts.get(id)||0
 if(replacement)value+=replacement.media_ids.filter(v=>v===id).length-(index.cards.get(replacement.id)?.media_ids.filter(v=>v===id).length||0)
 return Math.max(0,value)
}
// Per-article, one-snapshot cache: hundreds of NodeViews must not each parse the
// entire private article on every keypress. No global retention or persistence.
export function createDraftMediaCounter(){
 let previousSource:string|undefined,previousFormat:number|undefined,index:ReturnType<typeof indexMedia>|undefined
 return (source:string,format:number,id:string,replacement?:Entry)=>{
  if(!index||source!==previousSource||format!==previousFormat){index=indexMedia(source,format);previousSource=source;previousFormat=format}
  return count(index,id,replacement)
 }
}
// Local preview only. The backend always performs its own locked final check.
export function draftMediaOccurrences(source:string,format:number,id:string,replacement?:Entry){return count(indexMedia(source,format),id,replacement)}
