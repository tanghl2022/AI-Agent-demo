export interface Row {
  code: string
  priority: 'P1' | 'P2' | 'P3' | 'OK'
  oldestDays: number
  slowValue?: number
  slowQty: number
  turnover: number | null
  available: number
  demand30: number
  firstDay: number
  peakGap: number
  orders: { orderNo: string; day: number; quantity: number }[]
  action: string
}

export interface Report {
  warehouse: string
  day: string
  version: string
  rows: Row[]
}

export function pageRows(rows: Row[], page: string) {
  switch (page) {
    case 'alerts':
    case 'home':
      return rows.filter(r => r.priority !== 'OK').sort((a,b) =>
        a.priority.localeCompare(b.priority) || a.firstDay - b.firstDay)
    case 'slow': return rows.filter(r => r.slowQty > 0)
    case 'supply': return rows.filter(r => r.orders.length > 0)
    default: return rows
  }
}

export function selectRows(rows: Row[], filter: string, keyword: string) {
  const term = keyword.trim().toUpperCase()
  return rows.filter(row => {
    const matches = (code: string) => code.toUpperCase().includes(term)
    return (filter === 'all' || (filter === 'slow' ? row.slowQty > 0 : row.priority === filter))
      && (matches(row.code) || row.orders.some(order => matches(order.orderNo)))
  })
}

export function receipts(row: Row) {
  return row.orders.map(o => o.orderNo + ' 第' + o.day + '天 × ' + o.quantity).join('，') || '无'
}

export function csv(report: Report, rows: Row[]) {
  const cost = report.rows.every(r => r.slowValue != null)
  const fields = ['仓库', '日期', '版本', '物料', '优先级', '可用量', '30天未预占需求', '最长库龄(天)', '呆滞件数',
    ...(cost ? ['呆滞金额(元)'] : []), '周转次数', '首次缺货(第几天)', '峰值缺口', '七天确认在途', '处理建议']
  const values = rows.map(r => [report.warehouse, report.day, report.version, r.code, r.priority, r.available,
    r.demand30, r.oldestDays, r.slowQty, ...(cost ? [r.slowValue] : []), r.turnover ?? '不可计算',
    r.firstDay || '无', r.peakGap, receipts(r), r.action])
  function escape(value: unknown) {
    const text = String(value).replace(/"/g, '""')
    return '"' + (/^\s*[=+@-]/.test(text) ? "'" : '') + text + '"'
  }
  return '\uFEFF' + [fields, ...values].map(row => row.map(escape).join(',')).join('\r\n')
}
