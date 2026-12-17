<script setup lang="ts">
import type { DoneEventData } from '../types/agent'
defineProps<{summary:NonNullable<DoneEventData['execution']>}>()
const labels: Record<string,string> = {
  SUCCESS:'完成', PARTIAL:'部分完成', FAILED:'未取得数据',
  INSUFFICIENT_EVIDENCE:'证据不足', CLARIFICATION_REQUIRED:'待补充'
}
</script>
<template>
  <details class="summary">
    <summary>查看核查过程（模型 {{summary.calls}} 次，工具 {{summary.tools}} 次）</summary>
    <div v-for="(step,i) in summary.steps" :key="i">
      <span>{{step.label}}</span>
      <strong :class="{warning:step.status!=='SUCCESS'}">{{labels[step.status] || '未确认'}}</strong>
    </div>
  </details>
</template>
<style scoped>
.summary {padding:.55rem .8rem;background:#edf4fc;color:#174574;border-radius:.5rem;margin-bottom:.7rem;font-size:.9em}
summary {cursor:pointer}
.summary div {display:flex;justify-content:space-between;gap:1rem;padding:.4rem 0;border-top:1px solid #ccdcee}
strong {white-space:nowrap;color:#066548}
.warning {color:#984000}
</style>
