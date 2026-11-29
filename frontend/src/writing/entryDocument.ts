import type {Editor} from '@tiptap/core'
import {Fragment,type Node} from '@tiptap/pm/model'
import {newId} from '../ids'
// Resolve exactly one current schema node by identity; Vue node views may update
// on a later microtask than ProseMirror transactions. Never edit a guessed range.
const documentCards=new WeakMap<Node,Map<string,{node:Node;at:number}|null>>()
export function currentCard(editor:Editor,id:string){
 const doc=editor.state.doc;let cards=documentCards.get(doc)
 if(!cards){cards=new Map();doc.descendants((node,at)=>{if(node.type.name==='lifeEntry'){const key=node.attrs.value?.id;if(typeof key==='string')cards!.set(key,cards!.has(key)?null:{node,at});return false}});documentCards.set(doc,cards)}
 return cards.get(id)||undefined
}
export function cardBounds(editor:Editor,id:string){const card=currentCard(editor,id);if(!card)return {up:false,down:false};const pos=editor.state.doc.resolve(card.at);const i=pos.index(),parent=pos.parent;return {up:i>0&&parent.canReplace(i-1,i+1,Fragment.fromArray([card.node,parent.child(i-1)])),down:i+1<parent.childCount&&parent.canReplace(i,i+2,Fragment.fromArray([parent.child(i+1),card.node]))}}
export function duplicateCard(editor:Editor,id:string){if(!editor.isEditable)return false;const card=currentCard(editor,id);if(!card)return false;const value=JSON.parse(JSON.stringify(card.node.attrs.value));value.id=newId();const copied=card.node.type.create({...card.node.attrs,value});editor.view.dispatch(editor.state.tr.insert(card.at+card.node.nodeSize,copied).scrollIntoView());editor.view.focus();return true}
export function moveCard(editor:Editor,id:string,direction:'up'|'down'){if(!editor.isEditable)return false;const card=currentCard(editor,id);if(!card)return false;const state=editor.state,pos=state.doc.resolve(card.at),index=pos.index(),next=index+(direction==='up'?-1:1);if(next<0||next>=pos.parent.childCount)return false;const other=pos.parent.child(next),replacement=direction==='up'?[card.node,other]:[other,card.node];if(!pos.parent.canReplace(Math.min(index,next),Math.max(index,next)+1,Fragment.fromArray(replacement)))return false;const from=direction==='up'?card.at-other.nodeSize:card.at,to=direction==='up'?card.at+card.node.nodeSize:card.at+card.node.nodeSize+other.nodeSize;editor.view.dispatch(state.tr.replaceWith(from,to,replacement).scrollIntoView());editor.view.focus();return true}
export function deleteCard(editor:Editor,id:string){const card=currentCard(editor,id);if(!editor.isEditable||!card)return false;editor.view.dispatch(editor.state.tr.delete(card.at,card.at+card.node.nodeSize));return true}
