import {it,expect} from 'vitest'
import {createSSRApp} from 'vue'
import {renderToString} from 'vue/server-renderer'
import DocumentBrowser from './DocumentBrowser.vue'
import {viewCodes} from '../utils/views'
import {icons,authorizedMenus,type Profile} from '../utils/navigation'

it.each([['receipts','入库订单'],['shipments','出库订单']])('空列表可直接新增 %s',async(kind,title)=>{
  const render=(canCreate:boolean)=>renderToString(createSSRApp(DocumentBrowser,{kind,warehouse:'WH001',canCreate}))
  const html=await render(true)
  expect(html).toContain('新增'+title)
  expect(html).toContain('应完成日')
  expect(html).toContain('确认创建')
  expect(await render(false)).not.toContain('确认创建')
})
it('新菜单不绕过冻结及调拨授权',()=>{
  for(const code of viewCodes)expect(icons[code]).toBeTruthy()
  const menus=viewCodes.map(code=>({code,permission:'inventory:read'}))
  const result=authorizedMenus({menus,permissions:['inventory:read']} as Profile).map(m=>m.code)
  expect(result).not.toContain('executed')
  expect(result).not.toContain('freezes')
  expect(result).toContain('stocks')
})
