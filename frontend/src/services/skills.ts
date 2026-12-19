import { apiHeaders } from './agent'

type Method = {name:string; description:string; version:number; action:string; also_for:string[]; body:string}
export type Library = {
  revision:number
  entries:Method[]
  defaults:Method[]
  limit:number
  history:{revision:number; author:string; name:string; body:string; created:string}[]
}

export async function requestSkills(edit?:{name:string; body:string; revision:number}) {
  const response = await fetch('/api/agent/skills', {
    method:'POST', headers:apiHeaders(),
    body:JSON.stringify({conversationId:'skill-settings', message:edit?'publish':'list', payload:edit})
  })
  if (response.status===409) throw Error('其他管理员已发布新版本。请复制草稿，刷新后再编辑。')
  if (response.status===403) throw Error('当前账号没有 AI 管理权限。')
  if (!response.ok) throw Error('无法读取或发布方法，请检查正文与服务状态。')
  return response.json()
}
