import type { Editor } from '@tiptap/core'
import { Plugin, PluginKey } from '@tiptap/pm/state'
import { Decoration, DecorationSet } from '@tiptap/pm/view'
import type { LayoutBlock } from './layout'
import type { SearchMatch } from './model'
/** View-only marks: no document changes, history or autosave. */
export class NavigationHighlights {
 private editor?:Editor
 private key=new PluginKey('lifeJournalNavigation')
 attach(editor?:Editor|null){if(editor===this.editor)return;this.destroy();if(!editor||editor.isDestroyed)return;this.editor=editor;const key=this.key;editor.registerPlugin(new Plugin({key,state:{init:()=>DecorationSet.empty,apply:(tr,old)=>tr.getMeta(key)??old.map(tr.mapping,tr.doc)},props:{decorations:state=>key.getState(state)}}))}
 update(query:string,matches:SearchMatch[],current:SearchMatch|undefined,blocks:LayoutBlock[]){const editor=this.editor;if(!editor||editor.isDestroyed)return;const marks:Decoration[]=[];if(query){const cards=new Set(matches.map(m=>m.blockKey));for(const b of blocks)if(b.kind==='entry'&&cards.has(b.key)&&b.pmAt!==undefined&&b.pmTo!==undefined)marks.push(Decoration.node(b.pmAt,b.pmTo,{class:current?.blockKey===b.key?'navigation-match navigation-current-match':'navigation-match'}));let budget=1500;editor.state.doc.descendants((node,at)=>{if(!budget)return false;if(!node.isText||!node.text)return;let index=0;const text=node.text.toLocaleLowerCase(),needle=query.toLocaleLowerCase();while(budget&&(index=text.indexOf(needle,index))>=0){const from=at+index,to=from+query.length,b=blocks.find(b=>b.pmAt!==undefined&&from>=b.pmAt&&to<=b.pmTo!);const prefix=b?editor.state.doc.textBetween(Math.min(editor.state.doc.content.size,b.pmAt!+1),from,'\n'):'';const active=current&&b?.key===current.blockKey&&(prefix.length===current.offset||prefix.endsWith(current.renderedText.slice(0,current.offset)));marks.push(Decoration.inline(from,to,{class:active?'navigation-match navigation-current-match':'navigation-match'}));budget--;index+=Math.max(1,needle.length)}})}editor.view.dispatch(editor.state.tr.setMeta(this.key,DecorationSet.create(editor.state.doc,marks)).setMeta('addToHistory',false))}
 destroy(){if(this.editor&&!this.editor.isDestroyed)this.editor.unregisterPlugin(this.key);this.editor=undefined}
}
