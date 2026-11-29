import {describe, expect, it} from 'vitest'
import {draftMediaOccurrences} from './draftMedia'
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
