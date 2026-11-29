import {describe, expect, it, vi} from 'vitest'
import {marked} from 'marked'
import {draftMediaOccurrences,createDraftMediaCounter} from './draftMedia'
import {serializeEntry, type Entry} from './entries'
import {serializeMedia} from './body'

const id = '10000000-0000-4000-8000-000000000001'
const card: Entry = {id: '20000000-0000-4000-8000-000000000001',kind:'t',name:'合成交通',fields:{image_display:'hidden'},media_ids:[id]}
describe('current article media preview', () => {
  it('counts hidden card, body block, and ordinary private image independently', () => {
    const body = serializeEntry(card)+'\n\n'+serializeMedia({id,alt:'',caption:'',width:960,align:'center'})+'\n\n![合成图片](/api/library-media/'+id+')'
    expect(draftMediaOccurrences(body,2,id)).toBe(3)
    expect(draftMediaOccurrences(body,2,id,{...card,media_ids:[]})).toBe(2)
  })
  it('includes new unsaved card media without double-counting a saved card', () => {
    expect(draftMediaOccurrences('',2,id,card)).toBe(1)
    expect(draftMediaOccurrences(serializeEntry(card),2,id,card)).toBe(1)
  })
  it('does not count UUID text, code samples, or another private asset', () => {
    expect(draftMediaOccurrences(id+'\n\n```md\n![example](/api/library-media/'+id+')\n```',2,id)).toBe(0)
    expect(draftMediaOccurrences('![other](/api/library-media/10000000-0000-4000-8000-000000000002)',1,id)).toBe(0)
  })
})

it('parses once for many image controls and invalidates when article bytes change',()=>{
 const counter=createDraftMediaCounter(),spy=vi.spyOn(marked,'lexer')
 try{const body=serializeEntry(card);expect(counter(body,2,id)).toBe(1);const initial=spy.mock.calls.length;for(let n=0;n<200;n++)expect(counter(body,2,id)).toBe(1);expect(spy).toHaveBeenCalledTimes(initial);expect(counter('',2,id)).toBe(0);expect(spy.mock.calls.length).toBeGreaterThan(initial);expect(counter(body,2,id,{...card,media_ids:[]})).toBe(0)}finally{spy.mockRestore()}
})
