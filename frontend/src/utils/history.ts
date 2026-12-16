import type { ChatMessage } from '../types/chat'

export type Conversation = {id:string; rows:ChatMessage[]; time:string}
export type Turn = {thread:string; id:string; question:string; answer:string; time:string}

export function conversations(turns:Turn[]):Conversation[] {
  const result = new Map<string, Conversation>()
  for (const turn of turns) {
    if (!result.has(turn.thread)) result.set(turn.thread, {id:turn.thread,rows:[],time:turn.time})
    result.get(turn.thread)!.rows.unshift(
      {id:turn.id+'-q',role:'user',content:turn.question},
      {id:turn.id,role:'assistant',content:turn.answer})
  }
  return [...result.values()].slice(0,30)
}

export function searchHistory(items:Conversation[], query:string) {
  const keyword = query.trim().toLowerCase()
  return keyword ? items.filter(item=>item.rows.some(row=>row.content.toLowerCase().includes(keyword))) : items
}
