import { apiHeaders } from './agent'
import type { Profile } from '../utils/navigation'

export interface Choice { warehouse: string; label: string; role: string }
export interface Login { token: string; profile: Profile; choices: Choice[] }

export async function system<T = void>(path: string, body?: unknown): Promise<T> {
  const response = await fetch('/api/system/' + path, {
    method: body === undefined ? 'GET' : 'POST',
    headers: apiHeaders(), cache: 'no-store', body: JSON.stringify(body)
  })
  if (!response.ok) {
    if (response.status === 401 && path !== 'login') window.dispatchEvent(new Event('session-expired'))
    if(path==='workbench/order' && response.status===404) throw Error('当前仓库未找到该物料，请核对物料编码。')
    if(path==='workbench/order' && response.status===409) throw Error('单据冲突，请查询该订单和物料是否已存在。')
    throw Error(response.status === 409 ? '编码已存在或数据存在关联，请核实。'
      : response.status === 403 ? '当前身份无此权限，请重新登录确认授权。'
      : path === 'login' ? '登录失败，请检查租户、账号、密码或账号状态。'
      : response.status === 400 ? '请核对编码、授权范围、启用状态和密码长度。'
      : '操作失败，请检查服务或重新登录。')
  }
  const text = await response.text()
  return (text ? JSON.parse(text) : undefined) as T
}
