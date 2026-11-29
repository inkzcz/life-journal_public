import {entryFields,transportSpecific,type Entry} from '../entries'
export function extras(entry:Entry,used:string[]){const known=new Map([...Object.values(entryFields).flat(),...Object.values(transportSpecific).flat()].map(([key,label])=>[key,label]));return Object.entries(entry.fields).filter(([key,value])=>!used.includes(key)&&!['place_id','place_resolution','place_category','place_request_id','place_unlinked','image_display'].includes(key)&&!!value.trim()).map(([key,value])=>({key,label:known.get(key)||key,value}))}
export const notes=['review','description']
