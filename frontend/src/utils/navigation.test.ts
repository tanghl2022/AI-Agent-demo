import { expect, it } from 'vitest'
import { authorizedMenus,activeMenu,type Profile } from './navigation'
import { pageRows, type Row } from './health'
it('只展示已授权且已注册的页面，拒绝未授权深链', () => {
  const menus = authorizedMenus({permissions:['inventory:read'],menus:[
    {code:'home',permission:'inventory:read'},{code:'chat',permission:'inventory:read'},
    {code:'approval',permission:'freeze:approve'},{code:'unknown',permission:'inventory:read'}
  ]} as Profile)
  expect(menus.map(m=>m.code)).toEqual(['home','chat'])
  expect(activeMenu(menus,'#/approval')?.code).toBe('home')
  expect(activeMenu(menus,'#/chat')?.code).toBe('chat')
  expect(activeMenu([],'#/chat')).toBeUndefined()
})
it('按业务页面筛选，首页优先缺货且不改变报表排序', () => {
  const rows = [{priority:'P3',slowQty:3,orders:[]},{priority:'P1',slowQty:0,orders:[{}]},
    {priority:'OK',slowQty:0,orders:[]}] as Row[]
  expect(pageRows(rows,'home')).toEqual([rows[1],rows[0]])
  expect(pageRows(rows,'slow')).toEqual([rows[0]])
  expect(pageRows(rows,'supply')).toEqual([rows[1]])
  expect(pageRows(rows,'report')).toEqual(rows)
})
it('知识中心六页只向知识管理员开放，读者可访问历史会话', () => {
  const center = ['bases','documents','chunks','retrieval','versions','usage']
  const profile = {permissions:['inventory:read'],menus:[
    {code:'history',permission:'inventory:read'},
    ...center.map(code=>({code,permission:'admin:knowledge'}))
  ]} as Profile
  expect(authorizedMenus(profile).map(m=>m.code)).toEqual(['history'])
  profile.permissions.push('admin:knowledge')
  expect(authorizedMenus(profile).map(m=>m.code)).toEqual(['history',...center])
})

it('调拨申请和独立复核按权限分别展示',()=>{
  const menus=[{code:'transfers',permission:'transfer:request'},{code:'reviews',permission:'transfer:approve'},
    {code:'activity',permission:'inventory:read'},{code:'classification',permission:'inventory:read'}]
  expect(authorizedMenus({menus,permissions:['inventory:read','transfer:approve']} as Profile).map(x=>x.code))
    .toEqual(['reviews','activity','classification'])
})


it('新增导航遵循授权且保留原管理入口',()=>{
  const menus=['faq','simulation','vectors','evaluation','permissions','parameters','menus'].map((code,i)=>({
    code,permission:['inventory:read','inventory:read','admin:knowledge','admin:ai','admin:roles','admin:ai','platform:menus'][i]
  }))
  expect(authorizedMenus({menus,permissions:['inventory:read']} as Profile).map(m=>m.code)).toEqual(['faq','simulation'])
  expect(authorizedMenus({menus,permissions:menus.map(m=>m.permission)} as Profile)).toHaveLength(7)
})
