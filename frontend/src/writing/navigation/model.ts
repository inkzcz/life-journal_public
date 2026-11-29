import {Marked} from 'marked'
import {readEntry,entryNames,entryFields,transportSpecific,type Entry} from '../entries'
import {readMedia,type MediaBlock} from '../body'

export type NavigationKind='heading'|'text'|'code'|'media'|'entry'|'space'|'rule'
export type NavigationSegment={text:string;positions:number[];field?:string;fieldLabel?:string}
export type NavigationBlock={key:string;kind:NavigationKind;at:number;to:number;text:string;label:string;level?:number;entry?:Entry;media?:MediaBlock;mediaId?:string;segments:NavigationSegment[]}
export type NavigationDocument={source:string;blocks:NavigationBlock[];outline:NavigationBlock[]}
export type SearchMatch={key:string;blockKey:string;at:number;to:number;sourceAt:number;sourceTo:number;text:string;renderedText:string;field?:string;fieldLabel?:string;offset:number;length:number}

const parser=new Marked({extensions:[
 {name:'lifeEntry',level:'block',start:s=>s.indexOf(':::lj-entry-v1'),tokenizer(src){const b=readEntry(src);if(b)return {type:'lifeEntry',raw:b.raw,attrs:b.attrs}}},
 {name:'privateMedia',level:'block',start:s=>s.indexOf(':::lj-media-v1'),tokenizer(src){const b=readMedia(src);if(b)return {type:'privateMedia',raw:b.raw,attrs:b.attrs}}}
]})
const uuid=/^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$/i
const hiddenField=/^(?:_.*|.*(?:_id|_ids)|place_id|image_display|.*(?:zone|timezone).*|legacy_transport_type|.*(?:mode|version|uuid|offset|enabled))$/i
const labels=new Map([...Object.values(entryFields).flat(),...Object.values(transportSpecific).flat()].map(([key,label])=>[key,label]))

// Non-cryptographic identifiers only: no content/secret is put in persisted navigation metadata.
// A content fingerprint with occurrence distinguishes repeated headings and survives edits before it.
function fingerprint(value:string){let hash=2166136261;for(let i=0;i<value.length;i++)hash=Math.imul(hash^value.charCodeAt(i),16777619);return (hash>>>0).toString(36)}
function originalOffsets(source:string){let normalized='';const positions:number[]=[];for(let i=0;i<source.length;i++){positions.push(i);if(source[i]==='\r'&&source[i+1]==='\n'){normalized+='\n';i++}else normalized+=source[i]}positions.push(source.length);return {normalized,positions}}

// Keep a source map for visible inline text; links search their label, never their target URL.
// This is a derived model, not Markdown serialization. It never writes markers into the body.
function inline(raw:string,at:number):NavigationSegment{
 let text='';const positions:number[]=[]
 function append(value:string,start:number){for(let i=0;i<value.length;i++){text+=value[i];positions.push(start+i)}}
 function walk(tokens:any[],base:number){let cursor=base;for(const token of tokens){const tokenRaw=String(token.raw||''),found=raw.indexOf(tokenRaw,cursor-at),start=found>=0?at+found:cursor
   if(token.type==='image'){const alt=String(token.text||''),i=tokenRaw.indexOf(alt);if(alt)append(alt,start+Math.max(0,i))}
   else if(token.type==='br'){append('\n',start)}
   else if(Array.isArray(token.tokens)){walk(token.tokens,start)}
   else if(token.type==='html'){/* HTML attributes/tags are not readable search fields. */}
   else {const value=String(token.text??tokenRaw);const relative=tokenRaw.indexOf(value);append(value,start+Math.max(0,relative))}
   cursor=start+tokenRaw.length
 }}
 walk(parser.lexer(raw,{gfm:true}).flatMap((token:any)=>token.tokens||[]),at)
 // lexer() can produce block-only tokens (e.g. a single code fragment); callers normally
 // supply inline content. Fall back only when no actual inline token was available.
 if(!positions.length&&raw&&!/<[^>]*>/.test(raw)){text=raw;for(let i=0;i<raw.length;i++)positions.push(at+i)}
 return {text,positions}
}

export function parseNavigation(source:string,format=2):NavigationDocument{
 const {normalized,positions}=originalOffsets(source),blocks:NavigationBlock[]=[],counts=new Map<string,number>();let headingLevel=0
 function key(kind:string,value:string){const base=kind+':'+fingerprint(value),occurrence=counts.get(base)||0;counts.set(base,occurrence+1);return base+':'+occurrence}
 function add(kind:NavigationKind,at:number,to:number,text:string,segments:NavigationSegment[],extra:Partial<NavigationBlock>={}){
  const base=extra.entry?'entry:'+extra.entry.id:extra.media?'media:'+extra.media.id:kind==='heading'?'h'+extra.level:kind
  const block:NavigationBlock={key:key(base,extra.entry?.id||extra.media?.id||text),kind,at,to,text,label:text,segments,...extra};blocks.push(block);return block
 }
 function project(text:string,parent:string,map:number[]){const offsets:number[]=[];let cursor=0,last=map[0]??0
  // Marked removes list/quote prefixes from child token raw strings. Map each remaining
  // line back to its original line, retaining indentation/CRLF rather than guessing offsets.
  for(const line of text.match(/[^\n]*\n|[^\n]+$/g)||[]){let at=parent.indexOf(line,cursor);if(at<0)at=parent.indexOf(line.trimEnd(),cursor);if(at<0)at=cursor
   for(let i=0;i<line.length;i++)offsets.push(map[Math.min(parent.length,at+i)]??last)
   cursor=Math.min(parent.length,at+line.length);last=map[cursor]??last
  }
  offsets.push(last);return offsets
 }
 function walk(tokens:any[],context:string,map:number[]){let cursor=0;for(const token of tokens){const raw=String(token.raw||''),found=context.indexOf(raw,cursor),start=found<0?cursor:found,end=Math.min(context.length,start+raw.length),at=map[start]??source.length,to=map[end]??source.length;cursor=end
   function readable(value:string,relative=0){const segment=inline(value,0);return {...segment,positions:segment.positions.map(p=>map[Math.min(context.length,start+relative+p)]??to)}}
   function children(items:any[],parentText=raw,parentMap=map.slice(start,end+1)){const childText=items.map(t=>String(t.raw||'')).join('');walk(items,childText,project(childText,parentText,parentMap))}
   if(token.type==='lifeEntry'&&format===2){const entry=token.attrs as Entry,segments:NavigationSegment[]=[{text:entry.name,positions:[],field:'name',fieldLabel:'名称'}]
    for(const [field,value]of Object.entries(entry.fields))if(value.trim()&&!hiddenField.test(field)&&!uuid.test(value.trim()))segments.push({text:value,positions:[],field,fieldLabel:labels.get(field)||'附加信息'})
    add('entry',at,to,entry.name,segments,{entry,level:Math.min(7,headingLevel+1)});continue
   }
   if(token.type==='privateMedia'&&format===2){const media=token.attrs as MediaBlock;add('media',at,to,media.caption||media.alt,[],{media,mediaId:media.id});continue}
   if(token.type==='list'){let itemCursor=0;for(const item of token.items||[]){const itemRaw=String(item.raw||''),relative=raw.indexOf(itemRaw,itemCursor),itemAt=Math.max(itemCursor,relative);itemCursor=itemAt+itemRaw.length;children(item.tokens||[],itemRaw,map.slice(start+itemAt,start+itemAt+itemRaw.length+1))}continue}
   if(token.type==='blockquote'){children(token.tokens||[]);continue}
   // Even malformed/old extension blocks are not an invitation to index internal JSON.
   if(/:::lj-(?:entry|media)-v\d/.test(raw)){add('code',at,to,'',[]);continue}
   if(token.type==='heading'){headingLevel=Number(token.depth)||1;const body=String(token.text||''),relative=raw.indexOf(body),segment=readable(body,Math.max(0,relative));add('heading',at,to,segment.text,[segment],{level:headingLevel});continue}
   if(token.type==='space'){add('space',at,to,'',[]);continue}
   if(token.type==='hr'){add('rule',at,to,'',[]);continue}
   if(token.type==='def'||token.type==='html')continue
   if(token.type==='code'){const text=String(token.text||''),relative=raw.indexOf(text),segment:NavigationSegment={text,positions:Array.from({length:text.length},(_,i)=>map[start+Math.max(0,relative)+i]??to)};add('code',at,to,text,[segment]);continue}
   const segment=readable(raw),privateImage=/!\[[^\]]*\]\(\/?api\/media\/([0-9a-f-]{36})(?:[^)]*)\)/i.exec(raw),isImage=token.type==='paragraph'&&/^\s*!\[[^\]]*\]\([^)]*\)\s*$/.test(raw)
   add(isImage?'media':'text',at,to,segment.text,[segment],privateImage?{mediaId:privateImage[1]}:{})
  }}
 walk(parser.lexer(normalized),normalized,positions)
 return {source,blocks,outline:blocks.filter(b=>b.kind==='heading'||b.kind==='entry')}
}

export function searchNavigation(document:NavigationDocument,query:string):SearchMatch[]{
 if(!query)return []
 const matches:SearchMatch[]=[],needle=query.toLowerCase()
 for(const block of document.blocks)for(const segment of block.segments){let text='',original=0;const starts:number[]=[],ends:number[]=[]
  // Unicode lowercase can expand a character (e.g. İ). Keep matches aligned to
  // original UTF-16 source/ProseMirror coordinates instead of shifting later hits.
  for(const char of segment.text){const folded=char.toLowerCase();text+=folded;for(let i=0;i<folded.length;i++){starts.push(original);ends.push(original+char.length)}original+=char.length}
  let cursor=0,index=-1
  while((index=text.indexOf(needle,cursor))>=0){const offset=starts[index]!,end=ends[index+needle.length-1]!,field=segment.field,at=field?block.at:segment.positions[offset]??block.at,to=field?block.to:(segment.positions[end-1]??at)+1
   matches.push({key:block.key+':'+(field||'text')+':'+offset,blockKey:block.key,at,to,sourceAt:at,sourceTo:to,text:segment.text,renderedText:segment.text,field,fieldLabel:segment.fieldLabel,offset,length:end-offset});cursor=index+Math.max(1,needle.length)
  }
 }
 return matches
}
