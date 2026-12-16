<script setup lang="ts">
import AiSettings from './AiSettings.vue'
import { computed, onMounted, ref } from 'vue'
import { apiHeaders } from '../services/agent'
import { system } from '../services/system'
import type { Row } from '../utils/health'

const props = defineProps<{page:string; user:string}>()
type Alert = {id:number;day:string;priority:string;code:string;gap:number;slow:number;state:keyof typeof labels;owner:string;note:string}
type Day = {day:string;items:number;shortages:number;slow:number;updated:string}
type Decision = Row & {plan?:{value:number;remaining:number;offers:{warehouse:string;quantity:number}[]}}
type Capabilities = {model:string;state:string;denseConfigured:boolean;tools:{name:string;permission:string;risk:string;available:boolean|null}[]}
const labels = {OPEN:'待认领',CLAIMED:'处理中',CLOSED:'已关闭',RESOLVED:'风险解除'}
const inbox = ref<Alert[]>([])
const days = ref<Day[]>([])
const plans = ref<Decision[]>([])
const ai = ref<Capabilities>()
const busy = ref(false)
const error = ref('')
const subtitle = ref('')
const notes = ref<Record<number,string>>({})
const pending = ref(true)
const shown = computed(()=>inbox.value.filter(a=>!pending.value || ['OPEN','CLAIMED'].includes(a.state)))
const peak = computed(()=>Math.max(1,...days.value.map(d=>d.slow)))

async function request(path:string,message:string) {
  const result = await fetch('/api/agent/'+path,{method:'POST',headers:apiHeaders(),
    body:JSON.stringify({conversationId:'operations',message})})
  if(!result.ok) throw Error('访问失败，请检查登录状态与权限。')
  return result.json()
}
async function refresh(action='',id=0) {
  if(busy.value) return
  busy.value=true
  error.value=''
  try {
    if(props.page==='inbox') {
      if(action) await system('manage/inbox',{action,id,note:notes.value[id]})
      inbox.value=await system('manage/inbox')
    } else if(props.page==='trends') {
      days.value=await system('manage/trends')
    } else if(props.page==='decisions'||props.page==='allocation') {
      plans.value=[]
      subtitle.value=''
      const result=await request('health','跨仓调拨建议')
      const report=result.health
      if(!report || report.planFailed) throw Error(result.answer?.split('\n').at(-1) || '测算失败')
      plans.value=props.page==='allocation'?report.rows.filter((r:Decision)=>r.plan?.offers.length):report.rows
      subtitle.value=report.warehouse+' · '+report.day+(report.unavailable?.length?' · 数据缺失，已排除 '+report.unavailable.join('、'):'')
    } else {
      ai.value=await request('capabilities',action || 'status')
    }
  } catch(reason) {
    error.value=reason instanceof Error ? reason.message : '加载失败'
  } finally { busy.value=false }
}
function download() {
  const csv=['日期,物料数,缺货物料数,呆滞金额',...days.value.map(d=>[d.day,d.items,d.shortages,d.slow].join(','))]
  const link=document.createElement('a')
  link.href=URL.createObjectURL(new Blob(['\uFEFF'+csv.join('\r\n')],{type:'text/csv;charset=utf-8'}))
  link.download='库存日报.csv'
  link.click()
  setTimeout(()=>URL.revokeObjectURL(link.href),1000)
}
onMounted(()=>refresh())
</script>

<template>
  <section>
    <header>
      <button :disabled="busy" @click="refresh()">{{ busy?'处理中…':'刷新' }}</button>
      <template v-if="page==='inbox'">
        <label><input v-model="pending" type="checkbox">仅显示未结</label>
        <button :disabled="busy" @click="refresh('scan')">立即扫描</button>
      </template>
      <button v-if="page==='trends'" :disabled="!days.length" @click="download">导出日报 CSV</button>
      <button v-if="page==='aistatus'" :disabled="busy" @click="refresh('probe')">测试模型连接</button>
      {{ subtitle }}
    </header>
    <p role="alert" v-if="error">{{ error }}</p>
    <template v-if="page==='decisions'||page==='allocation'">
      <p v-if="page==='allocation' && !busy && !plans.length && !error">当前没有可调拨的来源仓。</p>
      <p>按七天峰值缺口测算。调剂来源限同角色授权仓，取近 30 天无需求的呆滞可用量。需确认批次、运输时效及安全库存后再处理。</p>
      <table><thead><tr><th>物料</th><th>库存金额（元）</th><th>首次缺货</th><th>峰值缺口</th><th>调剂候选</th><th>调剂后待补</th></tr></thead>
        <tbody><tr v-for="r in plans" :key="r.code"><td>{{ r.code }}</td><td>{{ r.plan?.value.toFixed(2) }}</td>
          <td>{{ r.firstDay?'第 '+r.firstDay+' 天':'无' }}</td><td>{{ r.peakGap }}</td>
          <td>{{ r.plan?.offers.map(o=>o.warehouse+' × '+o.quantity).join('、') || '—' }}</td><td>{{ r.plan?.remaining }}</td></tr></tbody>
      </table>
    </template>
    <template v-if="page==='inbox'">
      <p>后台每 5 分钟检查一次，按日和物料合并，优先展示未结事项，最多 300 条。</p>
      <p v-if="!shown.length && !busy && !error">暂无符合条件的预警。</p>
      <article v-for="a in shown" :key="a.id">
        <b>{{ a.priority }} · {{ a.code }}</b>　{{ a.day }}　缺口 {{ a.gap }}　呆滞 {{ a.slow }}　{{ labels[a.state] }} {{ a.owner }} {{ a.note }}
        <button v-if="a.state==='OPEN'" :disabled="busy" @click="refresh('claim',a.id)">认领</button>
        <template v-if="a.state==='CLAIMED' && a.owner===user">
          <input v-model.trim="notes[a.id]" placeholder="填写处理结果" maxlength="500">
          <button :disabled="busy || !notes[a.id]" @click="refresh('close',a.id)">关闭预警</button>
        </template>
      </article>
    </template>
    <template v-if="page==='trends'">
      <p>最近 90 个有数据的业务日，保留每日最后一次成功扫描结果。</p>
      <p v-if="!days.length && !busy && !error">尚无日报，请核对业务数据和后台扫描状态。</p>
      <table><thead><tr><th>日期</th><th>物料数</th><th>缺货风险数</th><th>呆滞金额（元）</th><th>生成时间</th></tr></thead>
        <tbody><tr v-for="d in days" :key="d.day"><td>{{ d.day }}</td><td>{{ d.items }}</td><td>{{ d.shortages }}</td>
          <td><progress :max="peak" :value="d.slow" /> {{ d.slow.toFixed(2) }}</td><td>{{ d.updated }}</td></tr></tbody>
      </table>
    </template>
    <template v-if="page==='aistatus' && ai">
      <AiSettings />
      <h3>默认模型 · {{ ai.model }} · {{ ai.state }}</h3>
      <p>本地语义模型{{ ai.denseConfigured?'已配置，加载状态需实测':'未配置，使用稀疏检索' }}。连接测试将向现有模型发送一次固定短句。</p>
      <table><thead><tr><th>受管工具</th><th>所需权限</th><th>操作类型</th><th>MCP 注册状态</th></tr></thead>
        <tbody><tr v-for="tool in ai.tools" :key="tool.name"><td>{{ tool.name }}</td><td>{{ tool.permission }}</td>
          <td>{{ tool.risk }}</td><td>{{ tool.available===null?'连接失败':tool.available?'已注册':'未发现' }}</td></tr></tbody>
      </table>
    </template>
  </section>
</template>
<style scoped>
section{padding:22px;background:white;color:#30415a;border-radius:12px;overflow:auto}
header{display:flex;align-items:center;flex-wrap:wrap;gap:12px}
table{width:100%;text-align:left;border-collapse:collapse;white-space:nowrap}
th{background:#f7f9fb}th,td,article{padding:14px;border-bottom:1px solid #edf0f4}
button,input{padding:8px 12px;border-radius:7px;border:1px solid #ccd6de;margin:5px}
button{background:#fff6ed;color:#994007;cursor:pointer;border-color:#f5ceb7}
progress,input{accent-color:#eb762c}button:disabled{opacity:.55}
[role=alert]{color:#b42318}
</style>
