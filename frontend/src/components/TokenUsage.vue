<script lang="ts">
export const phaseNames:Record<string,string> = {planning:'任务规划',reasoning:'综合研判',intent:'意图识别',other:'其他模型调用'}
</script>
<script setup lang="ts">
type Usage = {input:number;output:number;calls:number;missing:number;total:number}
defineProps<{tokens:Usage; stages:Record<string,Usage>}>()
</script>
<template>
  <article>
    <h3>模型 Token 用量</h3>
    <p>已知合计 <strong>{{tokens.total.toLocaleString()}}</strong>　输入 {{tokens.input}}　输出 {{tokens.output}}　模型调用 {{tokens.calls}} 次</p>
    <p v-if="tokens.missing" class="warn">{{tokens.missing}} 次未返回用量，未计入合计</p>
    <table v-if="tokens.calls">
      <thead><tr><th>阶段</th><th>调用次数</th><th>输入</th><th>输出</th><th>已知合计</th><th>缺失次数</th></tr></thead>
      <tbody><tr v-for="(row,key) in stages" :key="key">
        <td>{{phaseNames[key] ?? key}}</td><td>{{row.calls}}</td><td>{{row.input}}</td>
        <td>{{row.output}}</td><td>{{row.total}}</td><td>{{row.missing}}</td>
      </tr></tbody>
    </table>
    <small>当前进程最近 500 条请求中属于本仓的记录，重启后清空。费用按配置的单价估算，缺少单价或用量时显示 —。</small>
  </article>
</template>
<style scoped>
article{margin:18px 0;padding:16px;background:#f4f8fd;border-radius:8px}
h3{margin:0}strong{font-size:22px;color:#17539c;font-variant-numeric:tabular-nums}
.warn{color:#92400e}small{color:#52677b}table{width:100%;text-align:left;margin-bottom:12px}
td,th{padding:8px;border-bottom:1px solid #dce6ef}
</style>
