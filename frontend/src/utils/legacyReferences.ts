import type { ReferenceDocument } from '../types/agent'

/** 兼容历史消息和原文回退。文本仅作展示，绝不据此绑定原件或生成下载链接。 */
export function legacyReferences(raw:string):ReferenceDocument[]{
  const source=raw.replace(/\r\n/g,'\n')
  const headers=[...source.matchAll(/^\[(\d+)\] (.+?) \/ (.+) v(\d+) p(\d+) §(\d+)\n/gm)]
  if(headers[0]?.index!==0) return []
  const groups=new Map<string,ReferenceDocument>()
  for(const [i,h] of headers.entries()){
    const [,number,base,title,version,page,seq]=h
    if(!base || !title || !version || !number || !page || !seq) return []
    const key=JSON.stringify([base,title,version])
    const doc:ReferenceDocument=groups.get(key)??{base,title,rev:Number(version),filename:'',citations:[]}
    const text=source.slice(h.index!+h[0].length,headers[i+1]?.index??source.length).trim()
    if(!text) return []
    doc.citations.push({index:Number(number),page:Number(page),seq:Number(seq),section:'',chunkId:'',text,context:text})
    groups.set(key,doc)
  }
  return [...groups.values()]
}
