import type { ReferenceDocument } from '../types/agent'
import {apiHeaders} from './agent'

/** 授权由 Java 每次复查，浏览器不持久保存下载凭证或文件地址。 */
export async function readReference(doc:ReferenceDocument,seq:number,mode:'preview'|'download'){
  const {base,title,rev}=doc
  const response=await fetch('/api/agent/kb',{method:'POST',headers:apiHeaders(),cache:'no-store',
    body:JSON.stringify({conversationId:'knowledge',message:'reference',action:'reference',
      payload:{base,title,rev,seq,mode}})})
  if(!response.ok) throw new Error('原件不可用或访问权限已变更')
  const data=await response.json()
  if(mode==='preview'){
    if(!Array.isArray(data.pages)||!data.pages.length) throw new Error('没有原文')
    return data.pages as string[]
  }
  const bytes=Uint8Array.from(atob(data.content),ch=>ch.charCodeAt(0))
  const link=document.createElement('a')
  link.href=URL.createObjectURL(new Blob([bytes],{type:'application/octet-stream'}))
  link.download=data.filename
  link.click()
  setTimeout(()=>URL.revokeObjectURL(link.href),60000)
  return []
}
