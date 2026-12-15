import { expect,it,vi,afterEach } from 'vitest'
import { system } from './system'
import { setCredential } from './agent'
afterEach(()=>{vi.unstubAllGlobals();setCredential('')})
it('切换仓库带会话，退出允许空响应',async()=>{
  const request=vi.fn().mockResolvedValueOnce(new Response('{"choices":[]}')).mockResolvedValueOnce(new Response(null))
  vi.stubGlobal('fetch',request)
  setCredential('temporary')
  expect(await system('switch',{warehouse:'B',role:'reader'})).toEqual({choices:[]})
  expect(request.mock.calls[0][1].headers.Authorization).toBe('Bearer temporary')
  await system('logout',{})
  expect(request.mock.calls[1][0]).toBe('/api/system/logout')
})
it('读取管理数据被拒绝时不回显服务器内容',async()=>{
  vi.stubGlobal('fetch',vi.fn().mockResolvedValue(new Response('internal',{status:403})))
  await expect(system('manage/users')).rejects.toThrow('当前身份无此权限')
})
