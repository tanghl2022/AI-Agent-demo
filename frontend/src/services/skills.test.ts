import { afterEach, expect, it, vi } from 'vitest'
import { requestSkills } from './skills'

afterEach(()=>vi.unstubAllGlobals())
it('publishes only a revision and a method edit', async()=>{
  const call=vi.fn().mockResolvedValue(new Response('{"revision":3}'))
  vi.stubGlobal('fetch', call)
  const edit={name:'stock',body:'核验',revision:2}
  expect((await requestSkills(edit)).revision).toBe(3)
  expect(JSON.parse(call.mock.calls[0][1].body)).toEqual({message:'publish',conversationId:'skill-settings',payload:edit})
})
it('rejects stale revisions without retry',async()=>{
  const call=vi.fn().mockResolvedValue(new Response('',{status:409}))
  vi.stubGlobal('fetch',call)
  await expect(requestSkills({name:'stock',body:'核验',revision:0})).rejects.toThrow('刷新')
  expect(call).toHaveBeenCalledTimes(1)
})
