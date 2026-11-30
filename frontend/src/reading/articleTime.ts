/** Stored instants are UTC, including legacy SQLite ISO values without an offset. */
export function articleInstant(value?:string|null):string {
 if(!value)return ''
 const raw=/^\d{4}-\d\d-\d\dT\d\d:\d\d(?::\d\d(?:\.\d+)?)?$/.test(value)?value+'Z':value
 return Number.isFinite(new Date(raw).getTime())?raw:''
}
export function formatArticleTime(value?:string|null,timezone='Asia/Shanghai'):string {
 const raw=articleInstant(value);if(!raw)return ''
 let formatter:Intl.DateTimeFormat
 try{formatter=new Intl.DateTimeFormat('en-CA',{timeZone:timezone,year:'numeric',month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit',hourCycle:'h23'})}
 catch{formatter=new Intl.DateTimeFormat('en-CA',{timeZone:'UTC',year:'numeric',month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit',hourCycle:'h23'})}
 const parts=Object.fromEntries(formatter.formatToParts(new Date(raw)).map(p=>[p.type,p.value]))
 return `${parts.year}-${parts.month}-${parts.day} ${parts.hour}:${parts.minute}`
}
