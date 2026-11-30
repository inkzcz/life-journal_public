// @vitest-environment jsdom
import {createApp,h,nextTick,type App} from 'vue'
import {afterEach,expect,it} from 'vitest'
import ArticleTimes from './ArticleTimes.vue'
let app:App|undefined,root:HTMLElement|undefined
afterEach(()=>{app?.unmount();root?.remove()})
it('is absent for an unsaved article and never renders editable or duplicate display-date controls',()=>{
 root=document.createElement('div');document.body.append(root);app=createApp({render:()=>h(ArticleTimes,{})});app.mount(root)
 expect(root.querySelector('footer')).toBeNull();expect(root.querySelector('input')).toBeNull()
})
it('renders both actual instants as small read-only semantic time elements in the configured zone',async()=>{
 root=document.createElement('div');document.body.append(root);app=createApp({render:()=>h(ArticleTimes,{created:'2026-03-08T06:30:00Z',modified:'2026-03-08T07:30:00Z',timezone:'America/New_York'})});app.mount(root);await nextTick()
 expect(root.querySelectorAll('time')).toHaveLength(2)
 expect(root.textContent).toContain('创建时间 2026-03-08 01:30');expect(root.textContent).toContain('最后修改时间 2026-03-08 03:30')
 expect(root.querySelector('input')).toBeNull();expect(root.querySelector('button')).toBeNull()
})
