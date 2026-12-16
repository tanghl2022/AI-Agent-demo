import { expect, it } from 'vitest'
import { conversations, searchHistory } from './history'

it('历史会话按最近活动排序，消息保持时间顺序',()=>{
  const turns = ['a','b','a'].map((thread,i)=>({thread,id:String(i),time:String(i),question:'问'+i,answer:'答'+i}))
  const rows = conversations(turns)
  expect(rows.map(r=>r.id)).toEqual(['a','b'])
  expect(rows[0]?.rows.map(r=>r.content)).toEqual(['问2','答2','问0','答0'])
  expect(rows[0]?.time).toBe('0')
})

it('助手可按历史问题或回答搜索并保留完整会话',()=>{
  const rows = conversations([{thread:'a',id:'1',question:'库存',answer:'MAT002',time:'今天'}])
  expect(searchHistory(rows,' mat002 ')).toEqual(rows)
  expect(searchHistory(rows,'库存')).toEqual(rows)
  expect(searchHistory(rows,'缺货')).toEqual([])
})
