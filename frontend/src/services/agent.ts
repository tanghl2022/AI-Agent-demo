import type { AgentEvent } from '../types/agent'
import { SseParser } from '../utils/sseParser'

let credential = ''
export function setCredential(value: string) { credential = value.trim() }
export function apiHeaders(): Record<string, string> {
  return { 'Content-Type': 'application/json', ...(credential ? { Authorization: 'Bearer ' + credential } : {}) }
}

export interface ChatStreamRequest { message: string; conversationId: string }

export async function streamAgentChat(request: ChatStreamRequest, onEvent: (event: AgentEvent) => void, signal?: AbortSignal): Promise<void> {
  const response = await fetch('/api/agent/chat/stream', {
    method: 'POST', signal,
    headers: apiHeaders(),
    body: JSON.stringify(request)
  })
  if (!response.ok || !response.body) throw new Error(`Agent 请求失败: ${response.status}`)
  const reader = response.body.getReader()
  const decoder = new TextDecoder('utf-8')
  const parser = new SseParser()
  let finished = false
  const deliver = (event:AgentEvent) => {
    if (finished) return
    finished = event.eventType === 'done' || event.eventType === 'system_failed'
    onEvent(event)
  }
  while (true) {
    const { value, done } = await reader.read()
    if (done) break
    const text = decoder.decode(value, { stream: true })
    parser.push(text).forEach(deliver)
  }
  const tail = decoder.decode()
  if (tail) parser.push(tail).forEach(deliver)
  if (!finished) throw new Error('连接已中断，未收到完整回答，请重试。')
}
