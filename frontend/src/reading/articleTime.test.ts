import {expect,it} from 'vitest'
import {articleInstant,formatArticleTime} from './articleTime'
it('formats stored UTC instants in the site zone with minute precision and no display-date mutation',()=>{
 expect(formatArticleTime('2026-12-31T18:05:09Z','Asia/Shanghai')).toBe('2027-01-01 02:05')
 expect(formatArticleTime('2026-12-31T18:05:09','Asia/Shanghai')).toBe('2027-01-01 02:05')
 expect(formatArticleTime('2027-01-01T02:05:09+08:00','UTC')).toBe('2026-12-31 18:05')
})
it('uses IANA DST rules and deterministic UTC for an invalid zone, never browser-local time',()=>{
 expect(formatArticleTime('2026-03-08T06:30:00Z','America/New_York')).toBe('2026-03-08 01:30')
 expect(formatArticleTime('2026-03-08T07:30:00Z','America/New_York')).toBe('2026-03-08 03:30')
 expect(formatArticleTime('2026-03-08T07:30:00Z','invalid-zone')).toBe('2026-03-08 07:30')
})
it('does not invent timestamps for an unsaved or invalid record',()=>{
 for(const value of [undefined,null,'','not-a-date']){expect(articleInstant(value)).toBe('');expect(formatArticleTime(value)).toBe('')}
})
