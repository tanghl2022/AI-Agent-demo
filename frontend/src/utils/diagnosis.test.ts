import {expect,it} from 'vitest'
import {h} from 'vue'
import {renderToString} from 'vue/server-renderer'
import DiagnosisCard from '../components/DiagnosisCard.vue'
import {comparison,ordered,type RiskRow} from './diagnosis'

const row:RiskRow={code:'M2',priority:'P1',available:5,demand30:300,firstDay:1,peakGap:15,
  oldestDays:10,slowQty:0,slowValue:0,turnover:3,action:'核对交期',
  orders:[{orderNo:'PO002',day:2,quantity:70}],
  plan:{remaining:10,offers:[{warehouse:'B',quantity:5}],
    scenarios:{demand7:70,expeditedGap:0,delayedGap:35,delayedTransferGap:30,noOrdersGap:65}}}

it('优先展示紧急缺货，源数据顺序保持不变',()=>{
  const rows:RiskRow[]=[{...row,code:'M1',priority:'OK'},row]
  expect(ordered(rows)[0].code).toBe('M2')
  expect(rows[0].code).toBe('M1')
})
it('旧服务保留两天口径，支持按新曲线切换，缺数据不编造调拨',()=>{
  expect(comparison(row,7)).toContainEqual(['延期2天',35])
  const curve=Array.from({length:7},()=>({gap:65,transferGap:60}))
  const changed={...row,plan:{...row.plan!,delayCurve:curve}}
  expect(comparison(changed,7)).toContainEqual(['延期＋调拨',60])
  expect(comparison({...row,plan:undefined},1)).toEqual([])
})
it('渲染订单、风险与降级提示',async()=>{
  const html=await renderToString(h(DiagnosisCard,{disabled:false,report:{
    warehouse:'A',version:'v1',day:'2026-12-16',rows:[row],planFailed:false,unavailable:['B2']
  }}))
  for (const label of ['PO002','第1天首次缺货','B2','延期＋调拨','35','核对安全库存']) expect(html).toContain(label)
  expect(html).not.toContain('type="range"')
  const live=await renderToString(h(DiagnosisCard,{disabled:false,report:{
    warehouse:'A',version:'v2',day:'2026-12-16',planFailed:false,unavailable:[],
    rows:[{...row,plan:{...row.plan!,delayCurve:Array.from({length:7},()=>({gap:35,transferGap:30}))}}]
  }}))
  expect(live).toContain('type="range"')
  expect(live).toContain('统一延期 2 天')
})
