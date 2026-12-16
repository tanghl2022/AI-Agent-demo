<script setup lang="ts">
import {computed,ref} from 'vue'
import {comparison,ordered,type Report} from '../utils/diagnosis'
const props=defineProps<{report:Report;disabled:boolean}>()
defineEmits<{ask:[question:string]}>()
const list=computed(()=>ordered(props.report.rows))
const code=ref(list.value[0].code)
const row=computed(()=>list.value.find(r=>r.code===code.value)!)
const days=ref(2)
const bars=computed(()=>comparison(row.value,days.value))
const scale=computed(()=>Math.max(1,...bars.value.map(b=>b[1])))
</script>

<template>
  <section class="diagnosis" aria-label="库存分析">
    <header><strong>{{ report.warehouse }} · 库存诊断</strong><small>{{ report.day }}</small></header>
    <div class="metrics">
      <div>物料 <b>{{ list.length }}</b></div>
      <div>七天缺货 <b>{{ list.filter(r=>r.firstDay).length }}</b></div>
      <div>呆滞 <b>{{ list.filter(r=>r.slowQty).length }}</b></div>
    </div>
    <p v-if="report.planFailed" class="warn">方案数据缺失或不一致，仅展示本仓风险。</p>
    <p v-if="report.unavailable.length" class="warn">以下仓库未参与调拨测算：{{ report.unavailable.join('、') }}</p>
    <label>查看物料
      <select v-model="code" @change="days=2">
        <option v-for="r in list" :key="r.code" :value="r.code">{{ r.priority }} · {{ r.code }} · 缺口 {{ r.peakGap }}</option>
      </select>
    </label>
    <p><b>{{ row.firstDay ? '第'+row.firstDay+'天首次缺货' : '七天内按期无缺货' }}</b> · {{ row.action }}</p>
    <p v-for="line in row.diagnosis" :key="line">{{ line }}</p>
    <details open>
      <summary>判断依据 · {{ row.code }}</summary>
      <table><tbody>
        <tr><th>需求与可用量</th><td>近30天未预占需求 {{ row.demand30 }} 件，当前可用 {{ row.available }} 件</td></tr>
        <tr><th>确认在途</th><td>
          <div v-for="o in row.orders" :key="o.orderNo+'-'+o.day">{{ o.orderNo }} · 第{{ o.day }}天日末 {{ o.quantity }} 件</div>
          <span v-if="!row.orders.length">七天内无确认到货</span>
        </td></tr>
        <tr><th>库龄与周转</th><td>最长 {{ row.oldestDays }} 天 · {{ row.turnover===null?'周转率不可计算':row.turnover+' 次' }}</td></tr>
        <tr><th>呆滞占用</th><td>{{ row.slowQty }} 件 · {{ row.slowValue.toLocaleString('zh-CN',{minimumFractionDigits:2}) }} 元</td></tr>
        <tr v-if="row.plan"><th>调拨候选</th><td>{{ row.plan.offers.map(o=>o.warehouse+' '+o.quantity+' 件').join('、') || '无' }}</td></tr>
      </tbody></table>
      <small>快照 {{ report.version }} · 近30天日均未预占需求，确认在途日末入账</small>
    </details>
    <template v-if="bars.length">
      <h4>七天峰值缺口 · 件</h4>
      <label v-if="row.plan?.delayCurve">统一延期 {{ days }} 天
        <input v-model.number="days" type="range" min="1" max="7" step="1" />
      </label>
      <div v-for="[name,gap] in bars" :key="name" class="bar">
        {{ name }}<progress :aria-label="name" :value="gap" :max="scale" /><b>{{ gap }}</b>
      </div>
      <small>提前和调拨均假设首日用料前到达，延期仅影响确认订单。未计费用，未提交申请。</small>
    </template>
    <footer>
      <button :disabled="disabled" @click="$emit('ask','经营诊断 '+row.code)">追问原因与方案</button>
      <button :disabled="disabled" @click="$emit('ask','安全库存 '+row.code)">核对安全库存</button>
    </footer>
  </section>
</template>

<style scoped>
.diagnosis{background:white;border:1px solid #dde5ec;border-radius:12px;padding:14px;color:#213550;overflow-wrap:anywhere;margin-bottom:10px}
header,.metrics,footer,label{display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap}
.metrics{background:#f3f7fb;border-radius:8px;padding:10px;margin:12px 0}
.metrics b{font-size:18px;display:block}
.metrics div:nth-child(2),.warn{color:#ab4216}
summary,button,select,input{cursor:pointer}
button,select{padding:6px;border:1px solid #c8dae7;border-radius:6px;background:white;color:#165974;max-width:100%}
button:disabled{opacity:.5}
table{width:100%;text-align:left;font-size:13px;border-collapse:collapse}
th{width:7em}
th,td{padding:7px 0;border-bottom:1px solid #edf1f6}
small{color:#596b82}
.bar{display:grid;grid-template-columns:6em 1fr auto;gap:8px;align-items:center}
progress{accent-color:#267b8c;width:100%;min-width:0}
input{accent-color:#dd6929;flex:1;min-width:80px}
footer,h4{margin:12px 0 5px}
</style>
