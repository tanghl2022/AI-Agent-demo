<script setup lang="ts">
import {computed,onMounted,ref} from 'vue'
import {apiHeaders} from '../services/agent'
import {system} from '../services/system'

const props=defineProps<{page:string;user:string}>()
type Metric={kind:keyof typeof kinds;lines:number;late:number;pending:number;differences:number;expected:number;actual:number}
type Item={code:string;available:number;plan:{category:string;cost30:number;value:number;safety:number|null;safetyGap:number|null;offers:{warehouse:string;quantity:number}[]}}
type Ticket={id:number;state:keyof typeof states;day:string;source:string;material:string;qty:number;requester:string;reviewer:string;remark:string;orderState:string}
const kinds={inbound:'入库',outbound:'出库',purchase:'采购',counting:'盘点'}
const states={PENDING:'历史待处理',CANCELLED:'已撤销',APPROVED:'已建单',REJECTED:'已驳回'}
const busy=ref(false),error=ref(''),info=ref(''),filter=ref('')
const metrics=ref<Metric[]>([]),items=ref<Item[]>([]),tickets=ref<Ticket[]>([])
const qty=ref<Record<string,number>>({})
const review=props.page==='reviews'
const offered=computed(()=>items.value.flatMap(i=>i.plan.offers.map(o=>({...o,code:i.code,key:i.code+'/'+o.warehouse}))))
const peak=computed(()=>Math.max(1,...items.value.map(i=>i.plan.cost30)))
const matches=computed(()=>items.value.filter(i=>!filter.value || i.plan.category===filter.value).sort((a,b)=>b.plan.cost30-a.plan.cost30))

async function refresh(change?:object) {
  if(busy.value) return
  error.value=info.value=''
  busy.value=true
  try {
    if(change) {
      await system('manage/transfers',change)
      info.value='操作已记录，库存数量未变。'
    }
    if(review || props.page==='transfers')
      tickets.value=await system('manage/transfers?review='+review)
    if(!review) {
      const message=props.page==='activity'?'作业分析':props.page==='classification'?'ABC分类':'跨仓调拨建议'
      const res=await fetch('/api/agent/health',{method:'POST',headers:apiHeaders(),body:JSON.stringify({conversationId:'business',message})})
      if(!res.ok) throw Error('读取业务数据失败')
      const result=await res.json()
      if(result.status==='FAILED' || result.status==='CLARIFICATION_REQUIRED') throw Error(result.answer)
      if(result.health?.planFailed) throw Error('决策数据缺失或版本不一致。')
      metrics.value=result.activity || []
      items.value=result.health?.rows || []
      if(result.status==='PARTIAL') info.value+='部分业务数据缺失，仅展示可用结果。'
    }
  } catch(e) {
    items.value=[]
    metrics.value=[]
    error.value=e instanceof Error?e.message:'请求失败'
  } finally { busy.value=false }
}
function submit(o:typeof offered.value[number]) {
  const amount=qty.value[o.key] ?? o.quantity
  if(!Number.isInteger(amount)||amount<1||amount>o.quantity) {error.value='申请量应为不超过候选量的正整数。';return}
  if(confirm('从 '+o.warehouse+' 仓申请 '+o.code+' × '+amount+'，生成待执行单？'))
    void refresh({action:'create',key:crypto.randomUUID(),material:o.code,source:o.warehouse,qty:amount})
}
type Options={sources:{box:string;slot:number;lot:string;qty:number}[];targets:string[];version:number;sourceVersion:number}
const options=ref<Options>(),current=ref(0),index=ref(0),dest=ref(''),destSlot=ref(1)
async function prepare(t:Ticket){
  if(busy.value)return
  busy.value=true;error.value=info.value='';current.value=0
  try{
    const data=await system<Options>('workbench/transferSlots',{transferId:t.id})
    if(!data.sources?.length)throw Error('单据已执行或无单格满足本次调拨量，请刷新核对。')
    options.value=data;current.value=t.id;index.value=0;dest.value='';destSlot.value=1
  }catch(e){error.value=e instanceof Error?e.message:'读取箱格失败'}
  finally{busy.value=false}
}
async function execute(t:Ticket){
  const o=options.value,s=o?.sources[index.value]
  if(!o||!s||busy.value||!confirm(t.material+' × '+t.qty+' · '+s.lot+' · '+t.source+' '+s.box+'/'+s.slot+' → 当前仓 '+dest.value+'/'+destSlot.value+'，立即同时过账？'))return
  busy.value=true
  try{
    await system('workbench/execute',{transferId:t.id,confirmed:true,box:s.box,slot:s.slot,lot:s.lot,dest:dest.value,destSlot:destSlot.value,version:o.version,sourceVersion:o.sourceVersion})
  }catch{error.value='执行未确认，请刷新核对单据状态、可用库存和目标分格。';return}
  finally{busy.value=false;current.value=0}
  await refresh()
  info.value='调拨已完成，两仓已同步过账。'
}
function cancel(t:Ticket){
  if(confirm('撤销调拨单 #'+t.id+'？')) void refresh({action:'cancel',id:t.id})
}
onMounted(()=>refresh())
</script>

<template>
  <section>
    <button @click="refresh()" :disabled="busy">{{ busy?'正在处理…':'刷新' }}</button>
    <span role="status">{{ info }}</span><p v-if="error" role="alert">{{ error }}</p>
    <template v-if="page==='activity'">
      <h3>近 30 天 · 作业质量</h3>
      <p>按单据物料行统计。超期包括尚未完成的逾期行和延期完成行，数量差异仅统计已完成行。</p>
      <div class="cards">
        <article v-for="m in metrics" :key="m.kind">
          <strong>{{ kinds[m.kind] }} · {{ m.lines }} 行</strong>
          <p>计划 {{ m.expected }}　实际 {{ m.actual }}</p>
          <label>未完成 {{ m.pending }}<progress :value="m.pending" :max="m.lines" /></label>
          <label>超期 {{ m.late }}<progress :value="m.late" :max="m.lines" /></label>
          <label>数量差异 {{ m.differences }}<progress :value="m.differences" :max="m.lines" /></label>
        </article>
      </div>
    </template>
    <template v-else-if="page==='classification'">
      <h3>近 30 天 · 出库成本分级</h3>
      <p>按出库成本降序，同额同类。以该组之前的累计占比 80% 和 95% 分界。总额为零时不分类。</p>
      <select aria-label="分类筛选" v-model="filter"><option value="">全部分类</option><option>A</option><option>B</option><option>C</option><option value="N">未分类</option></select>
      <table><thead><tr><th>物料</th><th>分类</th><th>出库成本（元）</th><th>库存金额（元）</th><th>可用量</th><th>安全库存</th><th>安全缺口</th></tr></thead>
        <tbody><tr v-for="i in matches" :key="i.code"><td>{{ i.code }}</td><td>{{ i.plan.category==='N'?'未分类':i.plan.category }}</td>
          <td><progress :value="i.plan.cost30" :max="peak"/> {{ i.plan.cost30.toFixed(2) }}</td>
          <td>{{ i.plan.value.toFixed(2) }}</td><td>{{ i.available }}</td><td>{{ i.plan.safety ?? '未配置' }}</td>
          <td :class="{warning:i.plan.safetyGap}">{{ i.plan.safetyGap ?? '—' }}</td></tr></tbody>
      </table>
    </template>
    <template v-else>
      <p>当前仓为调入仓。建单后选择两仓箱格，确认时同步过账。候选量以建单时校验为准。</p>
      <template v-if="!review">
        <h3>可申请的调剂来源</h3>
        <p v-if="!offered.length && !busy && !error">暂无调剂候选。</p>
        <article v-for="o in offered" :key="o.key">
          {{ o.code }}　来源仓 {{ o.warehouse }}　建议 {{ o.quantity }}
          <input type="number" min="1" :max="o.quantity" :value="qty[o.key] ?? o.quantity" aria-label="申请数量" @input="qty[o.key]=Number(($event.target as HTMLInputElement).value)">
          <button @click="submit(o)" :disabled="busy">生成调拨单</button>
        </article>
      </template>
      <h3>{{ review?'调拨记录':'我的调拨单' }}</h3>
      <p v-if="!tickets.length && !busy && !error">暂无记录。</p>
      <article v-for="t in tickets" :key="t.id">
        <strong>#{{ t.id }}　{{ t.material }} × {{ t.qty }}　{{ t.orderState==='DONE'?'已完成':states[t.state] }}</strong>
        <p>{{ t.day }}　来源仓 {{ t.source }}　申请人 {{ t.requester }}　{{ t.reviewer || '' }} {{ t.remark || '' }}</p>
        <b v-if="t.orderState==='READY'">调拨单 #{{ t.id }} · 待执行</b>
        <template v-if="!review && t.requester===user">
          <button v-if="t.state==='PENDING'" :disabled="busy" @click="refresh({action:'activate',id:t.id})">重新校验并建单</button>
          <button v-if="t.orderState==='READY'" :disabled="busy" @click="prepare(t)">选择调拨箱格</button>
          <button v-if="t.state==='PENDING'||t.orderState==='READY'" :disabled="busy" @click="cancel(t)">撤销</button>
          <form v-if="current===t.id && options && t.orderState==='READY'" @submit.prevent="execute(t)">
            <label>来源箱格<select v-model.number="index"><option v-for="(s,i) in options.sources" :key="i" :value="i">{{s.box}} / {{s.slot}} · {{s.lot}} · {{s.qty}} 件</option></select></label>
            <label>目标料箱<select required v-model="dest"><option value="">请选择</option><option v-for="b in options.targets" :key="b">{{b}}</option></select></label>
            <label>目标分格<input type="number" required min="1" v-model.number="destSlot"></label>
            <button :disabled="busy">确认调拨</button>
          </form>
        </template>
      </article>
    </template>
  </section>
</template>
<style scoped>
section{padding:24px;background:white;color:#30415a;border-radius:12px;overflow:auto}
.cards{display:grid;gap:16px;grid-template-columns:repeat(auto-fit,minmax(260px,1fr))}
article{border:1px solid #e5e8ec;border-radius:12px;padding:18px;margin:12px 0}
label{display:flex;justify-content:space-between;align-items:center;margin-top:12px}
progress{accent-color:#e76920;width:125px}table{border-collapse:collapse;width:100%;white-space:nowrap}
th,td{padding:12px;border-bottom:1px solid #e7ecef;text-align:left}button,input,select{font:inherit;border:1px solid #d9e1ea;border-radius:8px;padding:9px;margin:6px}
button{cursor:pointer;color:#a34b12;background:#fff6ee}button:disabled{opacity:.55}.warning,[role=alert]{color:#b42318}
</style>
