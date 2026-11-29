import {describe,it,expect} from 'vitest'
import {parseNavigation,searchNavigation} from './model'
import {serializeEntry,entryNames,type Entry,type EntryKind} from '../entries'
import {serializeMedia} from '../body'

const id='11111111-1111-4111-8111-111111111111',mid='22222222-2222-4222-8222-222222222222'
const card=(kind:EntryKind,name='合成旅行'):Entry=>({id,kind,name,fields:{review:'成都，成都。第二行\nEND',description:'合成备注',place_id:mid,image_display:'hidden',departure_zone:'Asia/Shanghai',custom_note:'用户自定义信息'},media_ids:[mid]})

describe('navigation derived structure and source locations',()=>{
 it('locates duplicate headings individually, all six levels and cards without mutating source',()=>{
  const source='# 旅行\n\n## 重复\n\n段落\n\n## 重复\n\n'+serializeEntry(card('t'))+'\n\n###### 小节\n'
  const doc=parseNavigation(source)
  expect(doc.outline.map(b=>[b.kind,b.level,b.text])).toEqual([['heading',1,'旅行'],['heading',2,'重复'],['heading',2,'重复'],['entry',3,'合成旅行'],['heading',6,'小节']])
  expect(new Set(doc.blocks.map(b=>b.key)).size).toBe(doc.blocks.length)
  const repeated=doc.outline.filter(b=>b.text==='重复');expect(repeated[0]!.at).not.toBe(repeated[1]!.at)
  for(const b of repeated)expect(source.slice(b.at,b.to)).toMatch(/^## 重复/)
  expect(doc.source).toBe(source)
 })
 it('keeps existing heading identity across unrelated preceding text edits and preserves duplicate card keys',()=>{
  const before=parseNavigation('# 标题\n\n段落\n\n## 第二节\n')
  const after=parseNavigation('新增文字\n\n# 标题\n\n段落\n\n## 第二节\n')
  expect(after.outline.map(b=>b.key)).toEqual(before.outline.map(b=>b.key))
  const copies=parseNavigation(serializeEntry(card('m'))+'\n\n'+serializeEntry(card('m')))
  expect(copies.outline).toHaveLength(2);expect(copies.outline[0]!.key).not.toBe(copies.outline[1]!.key)
 })
 it.each(Object.keys(entryNames) as EntryKind[])('supports %s card-only documents, without indexing UUID/JSON/display metadata',kind=>{
  const entry=card(kind),source=serializeEntry(entry),doc=parseNavigation(source)
  expect(doc.outline).toHaveLength(1);expect(doc.outline[0]!.entry).toEqual(entry)
  for(const query of [id,mid,'media_ids','place_id','review','image_display','hidden','Asia/Shanghai'])expect(searchNavigation(doc,query)).toEqual([])
  expect(searchNavigation(doc,'成都')).toHaveLength(2)
  expect(searchNavigation(doc,'用户自定义')).toHaveLength(1)
  expect(source).toBe(serializeEntry(entry))
 })
 it('does not parse example cards/headings inside code fences as actual outline entries',()=>{
  const source='```markdown\n# 假标题\n'+serializeEntry(card('m'))+'\n```\n\n# 真标题\n'
  const doc=parseNavigation(source)
  expect(doc.outline.map(b=>b.text)).toEqual(['真标题'])
  expect(searchNavigation(doc,id)).toEqual([])
 })
 it('does not expose malformed extension JSON as readable search fields',()=>{
  const doc=parseNavigation(':::lj-entry-v1\n{"id":"private-system-token","invalid":true}\n:::\n')
  expect(doc.outline).toHaveLength(0);expect(searchNavigation(doc,'private-system-token')).toEqual([])
 })
 it('maps CRLF and UTF-16 characters to original source offsets',()=>{
  const source='# 合成标题\r\n\r\n😀成都，成都\r\n\r\n'+serializeEntry(card('l')).replace(/\n/g,'\r\n')
  const doc=parseNavigation(source),matches=searchNavigation(doc,'成都')
  expect(matches).toHaveLength(4)
  for(const m of matches.filter(m=>!m.field))expect(source.slice(m.sourceAt,m.sourceTo)).toBe('成都')
  const entry=doc.outline.find(b=>b.kind==='entry')!;expect(source.slice(entry.at,entry.to)).toMatch(/^:::lj-entry-v1\r\n/)
 })
 it('extracts nested headings and list cards in current body order',()=>{
  const source='- ## 合成章节\n\n  正文\n\n- '+serializeEntry(card('f')).replace(/\n/g,'\n  ')+'\n'
  const doc=parseNavigation(source)
  expect(doc.outline[0]!.text).toBe('合成章节')
  expect(doc.outline[1]!.entry?.kind).toBe('f')
  expect(source.slice(doc.outline[1]!.at,doc.outline[1]!.at+14)).toBe(':::lj-entry-v1')
  const note=searchNavigation(doc,'正文')[0]!;expect(source.slice(note.sourceAt,note.sourceTo)).toBe('正文')
  expect(doc.blocks.map(b=>b.at)).toEqual(doc.blocks.map(b=>b.at).sort((a,b)=>a-b))
 })
 it('retains exact nested quote/list CRLF offsets for multiline text',()=>{
  const source='> ## 引用标题\r\n>\r\n> 成都第一行\r\n> 成都第二行\r\n\r\n- 项目成都\r\n  下一行成都\r\n'
  const doc=parseNavigation(source)
  expect(doc.outline.map(b=>b.text)).toEqual(['引用标题'])
  for(const match of searchNavigation(doc,'成都'))expect(source.slice(match.at,match.to)).toBe('成都')
  expect(searchNavigation(doc,'成都')).toHaveLength(4)
 })
 it('identifies private and ordinary Markdown images without exposing remote URLs',()=>{
  const source=serializeMedia({id:mid,alt:'合成图片',caption:'图片说明',width:960,align:'center'})+'\n\n![可读说明](/api/media/'+mid+')\n\n![远程说明](https://example.invalid/private-query)'
  const doc=parseNavigation(source)
  expect(doc.blocks.filter(b=>b.kind==='media')).toHaveLength(3)
  expect(doc.blocks.filter(b=>b.mediaId===mid)).toHaveLength(2)
  expect(searchNavigation(doc,'private-query')).toHaveLength(0)
  expect(searchNavigation(doc,'可读说明')).toHaveLength(1)
  expect(doc.outline).toHaveLength(0)
 })
})

describe('readable body and card search',()=>{
 it('counts each occurrence in actual order with case-insensitive English, Chinese, numbers and punctuation',()=>{
  const source='# 成都\n\nChengdu chENGdu 123，成都。成都\n\n'+serializeEntry(card('m'))
  const doc=parseNavigation(source)
  expect(searchNavigation(doc,'Chengdu')).toHaveLength(2)
  expect(searchNavigation(doc,'123，')).toHaveLength(1)
  const matches=searchNavigation(doc,'成都');expect(matches).toHaveLength(5)
  expect(matches.map(m=>m.at)).toEqual(matches.map(m=>m.at).sort((a,b)=>a-b))
  expect(new Set(matches.map(m=>m.key)).size).toBe(matches.length)
  expect(searchNavigation(doc,'不存在')).toEqual([]);expect(searchNavigation(doc,'')).toEqual([])
 })
 it('searches formatted readable text and links by their labels, keeping precise source spans',()=>{
  const source='**成都**，*Chengdu* [旅行](https://example.invalid/token-private) `你好`'
  const doc=parseNavigation(source)
  for(const query of ['成都','Chengdu','旅行','你好']){
   const match=searchNavigation(doc,query)[0]!;expect(match).toBeDefined();expect(source.slice(match.sourceAt,match.sourceTo)).toBe(query)
  }
  expect(searchNavigation(doc,'token-private')).toEqual([])
 })
 it('returns card-field hints, not raw JSON offsets, and updates after unsaved edit, move and undo',()=>{
  const first=card('t'),before=serializeEntry(first)+'\n\n# 尾声',doc=parseNavigation(before)
  const result=searchNavigation(doc,'合成备注')[0]!
  expect(result.field).toBe('description');expect(result.fieldLabel).toBe('备注')
  expect(before.slice(result.sourceAt,result.sourceTo)).toMatch(/^:::lj-entry-v1/)
  const after=parseNavigation('# 尾声\n\n'+serializeEntry({...first,name:'新的车次',fields:{...first.fields,description:'新的备注'}}))
  expect(searchNavigation(after,'合成备注')).toHaveLength(0);expect(searchNavigation(after,'新的备注')).toHaveLength(1)
  expect(after.outline.at(-1)!.key).toBe(doc.outline[0]!.key)
  expect(parseNavigation(before)).toEqual(doc)
 })
 it('does not join separate fields into fictitious matches',()=>{
  const doc=parseNavigation(serializeEntry({...card('g'),name:'AB',fields:{description:'CD',review:'EF'}}))
  expect(searchNavigation(doc,'BC')).toEqual([]);expect(searchNavigation(doc,'DE')).toEqual([])
 })
 it('keeps subsequent locations correct when Unicode lowercase expands a character',()=>{
  const source='İstanbul 😀 成都 NEXT',doc=parseNavigation(source)
  for(const query of ['成都','next']){const match=searchNavigation(doc,query)[0]!;expect(source.slice(match.sourceAt,match.sourceTo).toLowerCase()).toBe(query)}
 })
})

describe('synthetic long-body structure contracts (not browser performance acceptance)',()=>{
 it.each([[5000,20],[20000,100],[50000,200]])('retains every image/card and search position in %i text characters / %i cards', (characters,count)=>{
  const chunks:string[]=[];const paragraph='合成旅行正文与回忆。'.repeat(Math.ceil(characters/count/10)).slice(0,Math.ceil(characters/count))
  for(let i=0;i<count;i++){
   const key=String(i+1).padStart(12,'0'),entry={...card((Object.keys(entryNames) as EntryKind[])[i%6]!),id:'11111111-1111-4111-8111-'+key,name:'合成片段'+i}
   chunks.push('## 合成章节'+i,paragraph,serializeEntry(entry),serializeMedia({id:'22222222-2222-4222-8222-'+key,alt:'合成照片'+i,caption:'',width:960,align:'center'}))
  }
  const source=chunks.join('\n\n'),start=performance.now(),doc=parseNavigation(source),parsed=performance.now(),matches=searchNavigation(doc,'成都'),done=performance.now()
  expect(doc.blocks.filter(b=>b.kind==='media')).toHaveLength(count)
  expect(doc.blocks.filter(b=>b.kind==='entry')).toHaveLength(count)
  expect(matches).toHaveLength(count*2)
  expect(new Set(doc.blocks.map(b=>b.key)).size).toBe(doc.blocks.length)
  expect(doc.source).toBe(source)
  console.info(JSON.stringify({suite:'navigation-derived-model-only',textCharacters:paragraph.length*count,cards:count,images:count,sourceCharacters:source.length,parseMilliseconds:Math.round((parsed-start)*100)/100,searchMilliseconds:Math.round((done-parsed)*100)/100}))
 })
})
