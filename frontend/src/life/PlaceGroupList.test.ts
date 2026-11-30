// @vitest-environment jsdom
import {createApp} from 'vue'
import {it,expect,vi} from 'vitest'
import PlaceGroupList from './PlaceGroupList.vue'
it('shows complete source totals and independent rating scales without guessing unknown identities',()=>{
 const root=document.createElement('div');document.body.append(root);const open=vi.fn()
 const app=createApp(PlaceGroupList,{groups:[{key:'synthetic-group',name:'合成酒店',unbound:false,place:{id:'synthetic-place',name:'合成酒店',branch_name:'合成分店',city:'合成城',address:'合成街'},count:29,place_count:3,cities:['合成城'],latest_date:'2026-12-30',total_nights:87,known_night_count:29,rating_groups:[{scale:'5',count:1,average:'4.00'},{scale:'10',count:1,average:'8.00'}]}],lodging:true,onOpen:open});app.mount(root)
 expect(root.textContent).toContain('29 次入住');expect(root.textContent).toContain('87 晚');expect(root.textContent).toContain('3 个实际地点');expect(root.textContent).toContain('合成分店');expect(root.textContent).toContain('4.00 / 5');expect(root.textContent).toContain('8.00 / 10');root.querySelector('button')!.click();expect(open).toHaveBeenCalledWith('synthetic-group');app.unmount();root.remove()
})
it('does not invent a date, branch, rating or nights for unbound incomplete visits',()=>{
 const root=document.createElement('div');document.body.append(root);const app=createApp(PlaceGroupList,{groups:[{key:'unknown',name:'合成旧经历',unbound:true,place:null,count:1,place_count:0,cities:[],latest_date:null,total_nights:0,known_night_count:0,rating_groups:[]}],lodging:true});app.mount(root)
 expect(root.textContent).toContain('不推测分店');expect(root.textContent).not.toContain('最近入住');expect(root.textContent).not.toContain('0 晚');expect(root.textContent).not.toContain('个实际地点');app.unmount();root.remove()
})
