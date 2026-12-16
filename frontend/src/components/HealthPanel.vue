<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import { apiHeaders } from '../services/agent'
import { csv, pageRows, receipts, selectRows, type Report } from '../utils/health'

import { system } from '../services/system'

type Layout = {total:number;located:number;difference:number;count:number;slots:{
  area:string;shelf:string;cell:string;row:number;col:number;level:number;box:string;slot:number;lot:string;qty:number
}[]}
const layout=ref<Layout>()
const selectedMaterial=ref('')
const locationStatus=ref('')
let lookup=0
async function locate(code:string) {
  const id=++lookup
  selectedMaterial.value=code
  layout.value=undefined
  locationStatus.value='查询库位中…'
  try {
    const result=await system<Layout>('storage/'+encodeURIComponent(code))
    if(id!==lookup) return
    layout.value=result
    locationStatus.value=''
  } catch {
    if(id===lookup) locationStatus.value='库位明细暂不可用，请核实权限或重试。'
  }
}

const props = defineProps<{ conversationId: string; disabled: boolean; page: string; codes: string[] }>()
defineEmits<{ ask: [code: string] }>()
const report = ref<Report>()
const status = ref('正在核对库存与在途…')
const busy = ref(false)
const keyword = ref('')
const filter = ref('all')
const updated = ref('')
const all = computed(() => report.value?.rows ?? [])
const rows = computed(() => pageRows(all.value, props.page))
const cards = computed(() => [
  {code:'report',label:'库存物料',count:all.value.length},
  {code:'alerts',label:'待处理预警',count:pageRows(all.value,'alerts').length},
  {code:'slow',label:'呆滞物料',count:pageRows(all.value,'slow').length},
  {code:'supply',label:'有确认在途的物料',count:pageRows(all.value,'supply').length}
].filter(card => props.codes.includes(card.code)))
watch(() => props.page, () => { keyword.value = ''; filter.value = 'all' })
const visible = computed(() => selectRows(rows.value, filter.value, keyword.value))
const cost = computed(() => rows.value.every(r => r.slowValue != null))
const filters = [
  ['all','全部物料'], ['P1','P1 · 3天内缺货'], ['P2','P2 · 4至7天缺货'],
  ['P3','P3 · 仅呆滞'], ['slow','全部呆滞'], ['OK','正常']
]
const counts = computed(() => filters.map(([key,label]) =>
  ({ key, label, count: selectRows(rows.value, key, '').length })))
let timer: number
const controller = new AbortController()
async function refresh() {
  if (busy.value) return
  clearTimeout(timer)
  busy.value = true
  try {
    const res = await fetch('/api/agent/health', {method: 'POST', headers: apiHeaders(),
      signal: controller.signal, body: JSON.stringify({conversationId: props.conversationId, message: '库存健康'})})
    if (!res.ok) {
      report.value = undefined
      status.value = res.status === 401 ? '请在企业身份面板填写有效令牌' :
        res.status === 403 ? '当前身份没有库存查询权限' : '服务不可用，请重试'
      return
    }
    const data = await res.json()
    report.value = data.health
    status.value = data.answer
    updated.value = new Date().toLocaleTimeString('zh-CN')
  } catch {
    report.value = undefined
    status.value = '预警更新失败，请检查网络后重试'
  } finally {
    busy.value = false
    if (!controller.signal.aborted) timer = window.setTimeout(refresh, 300000)
  }
}
function download() {
  if (!report.value || !visible.value.length) return
  const link = document.createElement('a')
  link.href = URL.createObjectURL(new Blob([csv(report.value, visible.value)], {type:'text/csv;charset=utf-8'}))
  link.download = '库存健康-' + report.value.day + '.csv'
  link.click()
  window.setTimeout(() => URL.revokeObjectURL(link.href), 1000)
}
onMounted(() => { timer = window.setTimeout(refresh, 350) })
onUnmounted(() => { controller.abort(); clearTimeout(timer) })
</script>

<template>
  <section class="health" aria-label="库存健康">
    <header>
      <strong>库存快照</strong>
      <span role="status">{{ report ? report.warehouse + ' · ' + report.day + ' · ' + report.version : status }}</span>
      <small v-if="report">{{ updated }} 更新 · 每5分钟检查</small>
      <button :disabled="busy" @click="refresh">{{ busy ? '更新中…' : report ? '刷新' : '重试' }}</button>
    </header>
    <template v-if="report">
      <template v-if="page==='home'">
        <div class="cards">
          <a v-for="card in cards" :key="card.code" :href="'#/'+card.code">
            {{ card.label }}<b>{{ card.count }}</b><span>查看详情 →</span>
          </a>
        </div>
        <h2>优先处理</h2>
        <div v-for="r in rows.slice(0,5)" :key="r.code" class="todo">
          <strong :class="r.priority">{{ r.priority }}</strong>
          <b>{{ r.code }}</b>
          <span>{{ r.firstDay ? '第'+r.firstDay+'天缺货 · 峰值缺口 '+r.peakGap : '呆滞 '+r.slowQty+' 件' }}</span>
          <span>{{ r.action }}</span>
          <button v-if="codes.includes('chat')" :disabled="disabled" @click="$emit('ask',r.code)">追问助手 ↗</button>
        </div>
        <p v-if="!rows.length">当前没有待处理预警。</p>
      </template>
      <template v-else>
      <nav v-if="page==='report' || page==='alerts'" aria-label="风险筛选">
        <button v-for="item in counts" :key="item.key" :class="item.key" :aria-pressed="filter === item.key"
          @click="filter = item.key">{{ item.label }} <b>{{ item.count }}</b></button>
      </nav>
      <div class="tools">
        <input v-model="keyword" type="search" aria-label="查找物料或采购单" placeholder="查找物料或采购单" />
        <span>{{ visible.length }} 项 · {{ page==='alerts' ? '按优先级排列' : '按呆滞金额降序' }}</span>
        <button @click="keyword = ''; filter = 'all'">重置</button>
        <button :disabled="!visible.length || busy" @click="download">导出当前结果 CSV</button>
      </div>
      <section v-if="selectedMaterial" aria-live="polite">
        <h3>{{ selectedMaterial }} · 立库分布</h3>
        <button @click="selectedMaterial='';lookup++">关闭明细</button>
        <p v-if="locationStatus">{{ locationStatus }}</p>
        <template v-if="layout">
          <p>库存总账 {{ layout.total }} 件 · 分格记录 {{ layout.located }} 件 · 未核对差额 {{ layout.difference }} 件</p>
          <p v-if="!layout.count">暂无料箱记录，请核对库位数据。</p>
          <p v-if="layout.count>100">共 {{ layout.count }} 格，展示前 100 格。合计包含全部分格。</p>
          <div class="table-wrap"><table><thead><tr><th>库区 / 货架</th><th>库位</th><th>排 / 列 / 层</th><th>料箱 / 格</th><th>批次</th><th>件数</th></tr></thead>
          <tbody><tr v-for="s in layout.slots" :key="s.box+'-'+s.slot"><td>{{ s.area }} / {{ s.shelf }}</td>
            <td>{{ s.cell }}</td><td>{{ s.row }} / {{ s.col }} / {{ s.level }}</td><td>{{ s.box }} / {{ s.slot }}</td>
            <td>{{ s.lot }}</td><td>{{ s.qty }}</td></tr></tbody></table></div>
        </template>
      </section>
      <div v-if="visible.length" class="table-wrap">
        <table>
          <thead><tr><th>物料</th><th>优先级</th><th>可用</th><th>首次缺货</th><th>峰值缺口</th>
            <th>处理建议</th><th>七天确认在途</th><th>最长库龄</th><th>呆滞件数</th>
            <th v-if="cost">呆滞金额（元）</th><th>30天周转次数</th><th>30天未预占需求</th></tr></thead>
          <tbody><tr v-for="r in visible" :key="r.code">
            <th scope="row"><button :disabled="disabled" :aria-label="'追问 '+r.code" @click="$emit('ask', r.code)">{{ r.code }} ↗</button><button @click="locate(r.code)">查库位</button></th>
            <td :class="r.priority">{{ r.priority }}</td><td>{{ r.available }}</td>
            <td>{{ r.firstDay ? '第'+r.firstDay+'天' : '—' }}</td><td>{{ r.peakGap }}</td>
            <td>{{ r.action }}</td><td>{{ receipts(r) }}</td><td>{{ r.oldestDays }} 天</td><td>{{ r.slowQty }}</td>
            <td v-if="cost"><meter min="0" :max="all[0]?.slowValue || 1" :value="r.slowValue" />
              {{ r.slowValue?.toLocaleString('zh-CN',{minimumFractionDigits:2,maximumFractionDigits:2}) }}</td>
            <td>{{ r.turnover ?? '不可计算' }}</td><td>{{ r.demand30 }}</td>
          </tr></tbody>
        </table>
      </div>
      <p v-else>没有符合条件的物料，请调整关键词或风险筛选。</p>
      </template>
      <small>预测按近30天日均未预占需求计算，确认到货在日末入账。库龄满90天且物料近30天无出库计为呆滞。</small>
    </template>
  </section>
</template>

<style scoped>
.health { margin: 0; background: white; color: #183348; padding: 16px; border: 1px solid #d4e1e7; border-radius: 12px; font-size: 14px; min-width: 0 }
.cards {display:grid;grid-template-columns:repeat(auto-fit,minmax(158px,1fr));gap:14px;margin:20px 0 28px}
.cards a {display:grid;gap:10px;padding:18px;border:1px solid #eee8e0;border-radius:12px;text-decoration:none;color:#566575;background:#fdfbf9}
.cards a:hover {border-color:#f48635}
.cards b {font-size:30px;color:#192632}
.cards span {color:#bd530e;font-size:13px}
h2 {font-size:17px}
.todo {display:grid;grid-template-columns:40px 1fr 2fr 2fr auto;gap:14px;align-items:center;border-top:1px solid #eee;padding:14px 4px}
.todo b {font-size:14px}
.tools {margin-top:14px}
@media(max-width:980px){.todo {display:flex;flex-wrap:wrap}}
header, nav, .tools { display:flex; align-items:center; gap:10px; flex-wrap:wrap }
header strong { font-size:18px }
header span, small, .tools span { color:#52687a; overflow-wrap:anywhere }
header button { margin-left:auto }
button,input { padding:7px 11px; background:white; border:1px solid #cddce3; border-radius:7px; color:#165974; font:inherit; max-width:100% }
button:enabled { cursor:pointer }
button:disabled { opacity:.55 }
button:hover:enabled, button[aria-pressed=true] { background:#e7f5f6; border-color:#17777c }
nav { margin:12px 0 }
nav button { flex:1 0 auto; display:flex; align-items:center; justify-content:space-between; gap:10px }
b { font-size:19px }
.table-wrap { overflow:auto; max-height:60vh; margin:10px 0 }
table { width:100%; white-space:nowrap; text-align:left; border-spacing:0; font-size:13px; font-variant-numeric:tabular-nums }
td, th { padding:8px 11px; border-bottom:1px solid #e5ebef }
th { background:#f4f8fa; position:sticky; left:0 }
thead th { top:0; left:auto; z-index:1; background:#eaf2f5 }
thead th:first-child { left:0; z-index:2 }
tbody button { padding:3px 6px }
.P1 { color:#b32222 } .P2 { color:#915100 } .P3 { color:#265eb2 }
@media(max-width:680px){ .health { margin:8px; padding:10px } nav button { flex:1 1 44%; font-size:12px } }
</style>
