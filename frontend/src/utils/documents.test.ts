import {it,expect} from 'vitest'
import {csv,documentKinds,fields,choices} from './documents'
import {icons,authorizedMenus,type Profile} from './navigation'
it('调拨单查询同时要求库存读取和调拨权限',()=>{
  const profile={menus:[{code:'transferlog',permission:'inventory:read'}],permissions:['inventory:read']} as Profile
  expect(authorizedMenus(profile)).toHaveLength(0)
  for(const p of ['transfer:request','transfer:approve']){
    expect(authorizedMenus({...profile,permissions:[p]})).toHaveLength(0)
    expect(authorizedMenus({...profile,permissions:['inventory:read',p]})).toHaveLength(1)
  }
})
it('六个单据页面独立注册并提供筛选状态',()=>{
  expect(documentKinds).toHaveLength(6)
  for(const k of documentKinds){
    expect(icons[k]).toBeTruthy()
    expect(choices[k].length).toBeGreaterThan(0)
    expect(fields(k)).toHaveLength(8)
  }
})
it('表格导出保留零数量并防止公式执行',()=>{
  const body=csv('counts',[{doc:'=2+2',day:null,planned:1,actual:0,material:'M',lot:'',evidence:'a,"b"',state:'CLUE'}])
  expect(body).toContain("'=2+2")
  expect(body).toContain('"0"')
  expect(body).toContain('"a,""b"""')
})
