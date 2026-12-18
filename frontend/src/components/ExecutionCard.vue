<script setup lang="ts">
import KnowledgeTrace from './KnowledgeTrace.vue'
import type { DoneEventData } from '../types/agent'
defineProps<{summary:NonNullable<DoneEventData['execution']>}>()
const labels: Record<string,string> = {
  SUCCESS:'完成', PARTIAL:'部分完成', FAILED:'未取得数据',
  INSUFFICIENT_EVIDENCE:'证据不足', CLARIFICATION_REQUIRED:'待补充'
}
</script>
<template>
  <details class="summary">
    <summary>{{summary.knowledge ? (summary.goals?.length ? '查看联合核查过程' : '查看知识检索过程') : '查看核查过程'}}（模型 {{summary.calls}} 次，工具 {{summary.tools}} 次）
      <span v-if="summary.goals?.length">目标完成 {{summary.goals.filter(g=>g.covered).length}}/{{summary.goals.length}}</span>
    </summary>
    <template v-if="summary.selection">
      <div v-if="summary.selection.candidates.length">
        <span>候选能力 {{summary.selection.candidates.length}} / {{summary.selection.eligible}}</span>
        <span>{{summary.selection.candidates.join('、')}}</span>
      </div>
      <div><span>首轮选择</span><span>{{summary.selection.chosen.join('、') || '未执行'}}</span></div>
      <div v-if="summary.selection.added.length"><span>追加核查</span><span>{{summary.selection.added.join('、')}}</span></div>
      <div><span>停止原因</span><span>{{summary.selection.stop}}</span></div>
    </template>
    <KnowledgeTrace v-if="summary.knowledge" :trace="summary.knowledge" />
    <div v-for="(call,index) in summary.mcp" :key="index">
      <span>MCP · {{call.name}}</span>
      <strong :class="{warning:!call.ok}">{{call.ok ? '完成' : '未完整返回'}} · {{call.ms}} ms</strong>
    </div>
    <template v-if="summary.goals?.length">
      <div v-for="goal in summary.goals" :key="goal.capability">
        <span>{{goal.label}} · {{goal.capability}}{{goal.supplemental ? '（补查）' : ''}}</span>
        <strong :class="{warning:!goal.covered}">{{goal.covered ? '已核验' : '证据不足'}}</strong>
      </div>
    </template>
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
