import {it,expect} from 'vitest'
import {createSSRApp} from 'vue'
import {renderToString} from 'vue/server-renderer'
import TokenUsage from './TokenUsage.vue'

it('明确区分已知 Token 和未返回的用量',async()=>{
  const tokens = {calls:2,input:12,output:5,missing:1,total:17}
  const html=await renderToString(createSSRApp(TokenUsage,{tokens,stages:{planning:tokens}}))
  expect(html).toContain('17')
  expect(html).toContain('1 次未返回用量')
  expect(html).toContain('任务规划')
})
