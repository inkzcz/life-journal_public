import {describe,it,expect} from 'vitest'
import {lodgingNights,lodgingDateError} from './lodging'
import {blankEntry,readEntry,serializeEntry,validEntry} from './entries'
import {cardCommandMatch} from './caret'
import {parseNavigation} from './navigation/model'
describe('lodging natural dates and source identity',()=>{
 it.each([['2026-03-07','2026-03-10',3],['2026-10-31','2026-11-02',2],['2026-12-30','2027-01-02',3],['2028-02-28','2028-03-01',2],['2026-01-01','2026-01-01',0]])('counts calendar nights %s..%s',(start,end,nights)=>expect(lodgingNights(start,end)).toBe(nights))
 it('keeps incomplete dates optional and rejects invalid/inverted dates',()=>{expect(lodgingNights('2026-01-01')).toBe(null);expect(lodgingDateError()).toBe('');expect(lodgingDateError('2026-02-30')).not.toBe('');expect(lodgingDateError('2026-02-03','2026-02-02')).not.toBe('')})
 it('offers only a complete new @h command, preserving legacy prose',()=>{expect(cardCommandMatch('@h')?.kind).toBe('h');expect(cardCommandMatch('@h 历史酒店')).toBe(null)})
 it('round-trips a real seventh card with stable UUID and full-image default',()=>{const card=blankEntry('h');card.name='合成酒店';expect(card.fields.lodging_type).toBe('酒店');expect(card.fields.image_display).toBe('full');expect(readEntry(serializeEntry(card))?.attrs).toEqual(card);expect(parseNavigation(serializeEntry(card)).outline[0]?.entry?.id).toBe(card.id);expect(validEntry({...card,fields:{check_in:'2026-01-02',check_out:'2026-01-01'}})).toBe(false)})
})
