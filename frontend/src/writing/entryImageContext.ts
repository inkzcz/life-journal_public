import type {InjectionKey} from 'vue'
// Provided by the article editor; asynchronous card uploads never insert body nodes.
export type EntryImageContext={recordIdentity:()=>string|undefined;folderId:()=>string|undefined;autoArchive?:()=>boolean;uploaded:(id:string)=>void}
export const entryImageContextKey:InjectionKey<EntryImageContext>=Symbol('entry-image-context')
