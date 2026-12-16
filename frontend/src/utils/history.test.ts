import { expect, it } from 'vitest'
import { conversations } from './history'

it('历史会话按最近活动排序，消息保持时间顺序',()=>{
  const turns = ['a','b','a'].map((thread,i)=>({thread,id:String(i),time:String(i),question:'问'+i,answer:'答'+i}))
  const rows = conversations(turns)
  expect(rows.map(r=>r.id)).toEqual(['a','b'])
  expect(rows[0]?.rows.map(r=>r.content)).toEqual(['问2','答2','问0','答0'])
  expect(rows[0]?.time).toBe('0')
})
