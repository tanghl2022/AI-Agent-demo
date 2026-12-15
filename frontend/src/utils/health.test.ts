import { describe, expect, it } from 'vitest'
import { csv, selectRows, type Row } from './health'

const row: Row = {code:'M1', priority:'P1', oldestDays:91, slowQty:2, slowValue:55, turnover:null,
  available:0, demand30:90, firstDay:1, peakGap:5, orders:[{orderNo:'PO01',day:2,quantity:16}], action:'复核'}
const rows: Row[] = [row, {...row,code:'M2',priority:'OK',slowQty:0,orders:[]}]
const report = {warehouse:'一号仓', day:'2026-12-15', version:'=1+1', rows}
describe('健康报表', () => {
  it('组合筛选在途订单、优先级和呆滞', () => {
    expect(selectRows(rows,'P1',' po01 ')).toEqual([row])
    expect(selectRows(rows,'slow','')).toEqual([row])
    expect(selectRows(rows,'OK','M1')).toEqual([])
  })
  it('导出仅包含筛选结果且阻止公式', () => {
    const result = csv(report,[row])
    expect(result).toContain("'=1+1")
    expect(result).toContain('PO01')
    expect(result).not.toContain('M2')
  })
  it('缺少权限时省略金额列', () => {
    const restricted = [{...row,slowValue:undefined}]
    expect(csv({...report,rows:restricted},restricted)).not.toContain('金额')
  })
})
