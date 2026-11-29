import {ref} from 'vue'
import {request} from '../api'
import type {Entry,EntryKind} from './entries'
export const imageDisplays=['full','thumbnail','hidden'] as const
export type ImageDisplay=typeof imageDisplays[number]
export const imageDisplayNames:Record<ImageDisplay,string>={full:'完整展示',thumbnail:'仅展示缩略图',hidden:'隐藏图片，仅保留查看入口'}
export type CardImageDefaults=Record<EntryKind,ImageDisplay>
export function defaultCardImages():CardImageDefaults{return {l:'full',f:'full',m:'full',s:'full',g:'full',t:'hidden',h:'full'}}
export const cardImageDefaults=ref<{values:CardImageDefaults;revision:number}>({values:defaultCardImages(),revision:0})
let pending:Promise<boolean>|undefined
export function imageDisplay(entry:Entry):ImageDisplay{return imageDisplays.includes(entry.fields.image_display as ImageDisplay)?entry.fields.image_display as ImageDisplay:'full'}
export function loadCardImageDefaults(){if(!pending)pending=request('/blog/card-image-defaults').then(value=>{if(!value?.values)throw new Error('卡片图片默认配置响应无效');const next=defaultCardImages();for(const key of Object.keys(next) as EntryKind[]){if(imageDisplays.includes(value.values[key]))next[key]=value.values[key]}cardImageDefaults.value={values:next,revision:value.revision};return true}).catch(()=>{/* New cards retain safe built-in defaults; historical cards are never rewritten. */return false}).finally(()=>pending=undefined);return pending}
