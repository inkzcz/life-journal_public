/** Calendar-day differences independent of clock, zone and DST. */
export function calendarDay(value:string){if(!/^\d{4}-\d{2}-\d{2}$/.test(value)||value.startsWith('0000-'))return null;const time=Date.parse(value+'T00:00:00Z');return Number.isFinite(time)&&new Date(time).toISOString().slice(0,10)===value?time:null}
export function lodgingNights(start?:string,end?:string){if(!start||!end)return null;const a=calendarDay(start),b=calendarDay(end);return a===null||b===null||b<a?null:Math.round((b-a)/86400000)}
export function lodgingDateError(start?:string,end?:string){if(start&&calendarDay(start)===null||end&&calendarDay(end)===null)return '请填写有效入住/退房日期';return start&&end&&lodgingNights(start,end)===null?'退房日期不能早于入住日期':''}
export const lodgingTypes=['酒店','民宿','公寓','青旅','其他'] as const
