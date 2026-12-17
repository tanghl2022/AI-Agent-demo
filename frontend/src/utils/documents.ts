export const labels:Record<string,string>={
  receipts:'入库订单',shipments:'出库订单',holds:'库存预占',batches:'批次追溯',transferlog:'调拨单',counts:'盘点差异'
}
export const documentKinds=Object.keys(labels)
export const states:Record<string,string>={
  CANCELLED:'已撤销',OPEN:'未完成',DONE:'已完成',SHORT:'库存不足',OVERDUE:'订单超期且仍预占',HELD:'预占中',RELEASED:'已释放',IN:'入库',OUT:'出库',MOVE:'移库',
  SNAPSHOT:'收货快照',CURRENT:'当前分格',PENDING:'历史待处理',APPROVED:'已批准',REJECTED:'已驳回',READY:'待执行',
  UNKNOWN:'证据不足',CLUE:'有同期流水',UNFINISHED:'全部未完成',OUTSTANDING:'尚未执行完成'
}
export const choices:Record<string,string[]> = {
  receipts:['OPEN','DONE','CANCELLED','REJECTED'],shipments:['UNFINISHED','SHORT','OPEN','UNKNOWN','DONE','CANCELLED','REJECTED'],
  holds:['HELD','OVERDUE','RELEASED'],batches:['IN','MOVE','OUT','CURRENT','SNAPSHOT'],
  transferlog:['OUTSTANDING','PENDING','READY','CANCELLED','REJECTED','DONE'],counts:['CLUE','UNKNOWN']
}
export type Row={doc:string;material:string;day:string|null;planned:number|null;actual:number|null;state:string;lot:string;evidence:string}
export type Result={rows:Row[];warehouse:string;day:string;summary:string;total:number}
export function fields(kind:string){
  const quantities:Record<string,string[]>={holds:['订单量','预占量'],counts:['账面','实盘'],batches:['计划','数量'],transferlog:['申请量','执行量']}
  return [kind==='batches'?'关联单号':'单据编号','业务日期','物料编码','批次','状态',...(quantities[kind]||['计划','已完成']),'处理节点与证据']
}
export function line(r:Row){
  return [r.doc,r.day,r.material,r.lot,states[r.state]||r.state,r.planned,r.actual,r.evidence]
}
export function csv(kind:string,rows:Row[]){
  const escape=(value:string|number|null)=>{
    const s=String(value??'')
    return '"'+(/^[\s]*[=+@-]/.test(s)?"'":"")+s.replace(/"/g,'""')+'"'
  }
  return '\ufeff'+[fields(kind),...rows.map(line)].map(r=>r.map(escape).join(',')).join('\r\n')
}
