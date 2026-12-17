import { createSSRApp } from 'vue'
import { renderToString } from 'vue/server-renderer'
import { expect,it } from 'vitest'
import Workbench from './Workbench.vue'
import { authorizedMenus,type Profile } from '../utils/navigation'

it('过账和历史记录独立授权',()=>{
  const menus=[
    {code:'ledger',permission:'inventory:read'},
    {code:'posting',permission:'posting:request'},
    {code:'verify',permission:'posting:approve'}
  ]
  for(const role of menus.slice(1)){
    const profile={menus,permissions:['inventory:read',role.permission]} as Profile
    expect(authorizedMenus(profile).map(m=>m.code)).toEqual(['ledger',role.code])
  }
})

it('试验租户标明数据边界，记录页不提供过账表单',async()=>{
  const render=(page:string)=>renderToString(createSSRApp(Workbench,{page,tenant:'sztrial',user:'test',knowledge:false}))
  const ledger=await render('ledger')
  expect(ledger).toContain('SZ 隔离验证仓')
  expect(ledger).toContain('查询目录')
  expect(ledger).toContain('我的复盘任务')
  const review=await render('verify')
  expect(review).not.toContain('查询目录')
  expect(review).not.toContain('批准并过账')
  expect(review).toContain('最近 100 条')
})


it('订单入库模式不允许切换到独立作业或重新建单',async()=>{
  const html=await renderToString(createSSRApp(Workbench,{page:'posting',tenant:'t',user:'u',knowledge:false,receipt:{doc:'PO1',material:'MAT001'}}))
  expect(html).not.toContain('查询目录')
  expect(html).not.toContain('创建订单')
  expect(html).not.toContain('最近 100 条')
})
