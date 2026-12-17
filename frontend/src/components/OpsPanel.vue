<script setup lang="ts">
import { ref, onMounted } from 'vue'
import { apiHeaders } from '../services/agent'
import TokenUsage, { phaseNames } from './TokenUsage.vue'
type Usage = {calls:number;input:number;output:number;total:number;missing:number}
const metrics = ref<{count:number; errors:number; failed_tools:number; p95_ms:number|null;
  tokens?:Usage; stages?:Record<string,Usage>;
  breakdown?:{name:string;count:number;failed:number;p95:number}[];
  recent:{trace:string;ms:number;status:number;calls:number;input:number;output:number;missing:number;cost:number|null;stages?:Record<string,Omit<Usage,"total">>}[]}>()
const error = ref('')
async function refresh() {
  error.value = ''
  try {
    const response = await fetch('/api/ops/metrics',{headers:apiHeaders(),cache:'no-store'})
    if (!response.ok) throw Error()
    metrics.value = await response.json()
  } catch {
    metrics.value = undefined
    error.value = '无法读取监控数据，请核实当前角色权限。'
  }
}
onMounted(refresh)
</script>
<template>
  <section>
    <button @click="refresh">刷新</button>
    <p v-if="error">{{ error }}</p>
    <template v-if="metrics">
      <p>当前仓库请求 {{ metrics.count }}　异常 {{ metrics.errors }}　工具失败 {{ metrics.failed_tools }}　P95 {{ metrics.p95_ms ?? '—' }} ms</p>
      <TokenUsage v-if="metrics.tokens" :tokens="metrics.tokens" :stages="metrics.stages ?? {}" />
      <table v-if="metrics.breakdown?.length">
        <thead><tr><th>工具 / 阶段</th><th>调用次数</th><th>失败次数</th><th>P95 耗时</th></tr></thead>
        <tbody><tr v-for="t in metrics.breakdown" :key="t.name">
          <td>{{t.name}}</td><td>{{t.count}}</td><td>{{t.failed}}</td><td>{{t.p95}} ms</td>
        </tr></tbody>
      </table>
      <h3>最近请求</h3>
      <table>
        <thead><tr><th>请求编号</th><th>状态</th><th>耗时</th><th>模型调用</th><th>输入 / 输出 Token</th><th>已知合计</th><th>估算费用</th></tr></thead>
        <tbody><tr v-for="r in metrics.recent.slice().reverse()" :key="r.trace">
          <td>
            <details v-if="r.stages"><summary>{{ r.trace }}</summary>
              <div v-for="(usage,phase) in r.stages" :key="phase">
                {{ phaseNames[phase] ?? phase }} · 输入 {{usage.input}} / 输出 {{usage.output}}
                <small v-if="usage.missing">缺 {{usage.missing}} 次</small>
              </div>
            </details>
            <span v-else>{{r.trace}}</span>
          </td><td>{{ r.status }}</td><td>{{ r.ms }} ms</td><td>{{ r.calls }}</td>
          <td>{{r.input}} / {{r.output}}</td>
          <td>{{r.input+r.output}} <small v-if="r.missing">缺 {{r.missing}} 次</small></td>
          <td>{{r.cost == null ? '—' : r.cost.toFixed(6)}}</td>
        </tr></tbody>
      </table>
    </template>
  </section>
</template>
<style scoped>
section {background:white;border-radius:12px;padding:20px;overflow:auto}
table {width:100%;text-align:left}
td,th {padding:12px;border-bottom:1px solid #eee}
</style>
