export type Usage = {cached?:number;cacheCalls?:number;calls:number;input:number;output:number;missing:number}
export type EventRow = {start:number;ms:number;ok:boolean;name:string;server?:string}
export type Model = EventRow & Usage & {phase:string}
export type RequestRow = EventRow & Usage & {
  path:string;user:string;trace:string;intent?:string;status:number;cost:number|null
  first?:number;models:Model[];tools:EventRow[]
}
export type Group = Usage & {
  count:number;failed:number;name:string;total:number
  avg:number|null;p50:number|null;p95:number|null;p99:number|null
}
export type Report = Group & {
  recent:RequestRow[];interfaces:Group[];models:Group[];phases:Group[];mcp:Group[];trend:Group[]
  storage:string;truncated:boolean;cost:number|null;unpriced:number
}
export function stamp(ms:number) {
  return new Date(ms+8*3600000).toISOString().slice(0,23).replace('T',' ')
}
export const ranges=['最近15分钟','最近1小时','今天','昨天','最近7天','最近30天','自定义']
export function windowMs(index:number,from:string,to:string,now=Date.now()){
  const day=86400000
  const today=Math.floor((now+28800000)/day)*day-28800000
  if(index===6) return [Date.parse(from+'+08:00'),Date.parse(to+'+08:00')]
  return [[now-900000,now-3600000,today,today-day,now-7*day,now-30*day][index],index===3?today:now+1]
}
export function cacheText(r:Usage){
  if(!r.calls) return '—'
  if(r.cached==null || !r.cacheCalls) return '未知'
  return r.cached.toLocaleString()+(r.calls>r.cacheCalls?' + 未知':'')
}
export function tokenText(r:Usage){
  if(!r.calls) return '—'
  if(r.missing===r.calls) return '未知'
  return (r.input+r.output).toLocaleString()+(r.missing?' + 未知':'')
}
export function events(row:RequestRow):Array<EventRow|Model>{
  return [...row.models,...row.tools.filter(t=>t.server)].sort((a,b)=>a.start-b.start)
}
export const phases:Record<string,string>={inventory:'库存分析',knowledge:'知识问答',intent:'意图识别',planning:'任务规划',reasoning:'综合研判',embedding:'向量化',rerank:'精排',other:'其他模型调用'}
