import { vi, afterEach, expect, it } from 'vitest'
import { streamAgentChat, apiHeaders, setCredential } from './agent'

afterEach(() => setCredential(''))

it('sends bearer credentials only during an authenticated session', () => {
  expect(apiHeaders().Authorization).toBeUndefined()
  setCredential(' test ')
  expect(apiHeaders().Authorization).toBe('Bearer test')
  setCredential('')
  expect(apiHeaders().Authorization).toBeUndefined()
})

it('缺少终态时报告断流',async()=>{
  vi.stubGlobal('fetch',async()=>new Response('data: {"eventType":"agent_start"}\n\n'))
  try {
    await expect(streamAgentChat({conversationId:'c',message:'查库存'},()=>{})).rejects.toThrow('连接已中断')
  } finally {
    vi.unstubAllGlobals()
  }
})
