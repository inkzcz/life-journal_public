// @vitest-environment jsdom
import {expect,it} from 'vitest'
import {NavigationLayout,minimapScroll,minimapWindow,viewportRange} from './layout'
it('uses actual visible/total dimensions and clamps short documents without negative viewport',()=>{expect(viewportRange(-20,200,100)).toEqual({top:0,visible:100,total:100});expect(minimapWindow(viewportRange(0,100,100),400)).toEqual({top:0,height:400});expect(viewportRange(9999,200,1000)).toEqual({top:800,visible:200,total:1000})})
it('makes tiny long-document viewport frames draggable and preserves both exact endpoints',()=>{const view=viewportRange(0,400,1000000);const frame=minimapWindow(view,500);expect(frame.height).toBe(22);expect(minimapScroll(11,500,view)).toBe(0);expect(minimapScroll(489,500,view)).toBe(999600);expect(minimapScroll(5000,500,view)).toBe(999600)})
it('maps click/drag by rendered heights rather than item count',()=>{const view=viewportRange(1500,500,5000);expect(minimapWindow(view,500)).toEqual({top:150,height:50});expect(minimapScroll(175,500,view)).toBe(1500);expect(minimapScroll(0,0,viewportRange(0,0,0))).toBe(0)})

import {Editor} from '@tiptap/core'
import StarterKit from '@tiptap/starter-kit'
import {parseNavigation} from './model'
it('measures source safely without Range APIs without changing content or selection',()=>{
 const host=document.createElement('div'),source=document.createElement('textarea');source.value='# 合成标题\n\n第一段\n\n第二段';source.style.lineHeight='24px';host.append(source);document.body.append(host);source.setSelectionRange(4,6)
 const adapter=new NavigationLayout(host),before=source.value
 try{const blocks=adapter.measure(parseNavigation(before,2).blocks,'source');expect(blocks.length).toBeGreaterThan(1);expect(blocks.every(b=>Number.isFinite(b.top)&&b.height>0)).toBe(true);expect(source.value).toBe(before);expect([source.selectionStart,source.selectionEnd]).toEqual([4,6])}finally{adapter.destroy();host.remove()}
})
it('keeps identical real ProseMirror paragraphs as separate navigation targets',()=>{
 const host=document.createElement('div'),element=document.createElement('div');host.append(element);document.body.append(host)
 const editor=new Editor({element,extensions:[StarterKit],content:'<p>重复段落</p><p>重复段落</p>'}),adapter=new NavigationLayout(host,editor)
 try{const blocks=adapter.measure(parseNavigation('重复段落\n\n重复段落',2).blocks,'visual');expect(blocks).toHaveLength(2);expect(blocks[0]!.key).not.toBe(blocks[1]!.key);expect(blocks[0]!.pmAt).not.toBe(blocks[1]!.pmAt)}finally{adapter.destroy();editor.destroy();host.remove()}
})
