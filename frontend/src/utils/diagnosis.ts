export interface RiskRow {
  code:string; priority:'P1'|'P2'|'P3'|'OK'; available:number; demand30:number
  firstDay:number; peakGap:number; oldestDays:number; slowQty:number; slowValue:number
  turnover:number|null; action:string; diagnosis?:string[]
  orders:{orderNo:string;day:number;quantity:number}[]
  plan?:{
    remaining:number; offers:{warehouse:string;quantity:number}[]
    scenarios?:{demand7:number; expeditedGap:number; delayedGap:number; delayedTransferGap:number; noOrdersGap:number}|null
    delayCurve?:{gap:number;transferGap:number}[]|null
  }
}
export interface Report {
  warehouse:string; day:string; version:string; rows:RiskRow[]; planFailed:boolean; unavailable:string[]
}

export function ordered(rows:RiskRow[]) {
  const rank = {P1:1,P2:2,P3:3,OK:4}
  return [...rows].sort((a,b)=>rank[a.priority]-rank[b.priority] || a.firstDay-b.firstDay || b.slowValue-a.slowValue)
}

export function comparison(row:RiskRow, days:number) {
  const plan=row.plan, s=plan?.scenarios
  if(!s || !plan) return []
  const late=plan.delayCurve?.[days-1]
  const bars:[string,number][]=[
    ['按期',row.peakGap],['全部提前',s.expeditedGap],['无到货',s.noOrdersGap],
    ['延期'+(late?days:2)+'天',late?.gap ?? s.delayedGap]
  ]
  if(plan.offers.length) bars.push(['按期＋调拨',plan.remaining],['延期＋调拨',late?.transferGap ?? s.delayedTransferGap])
  return bars
}
