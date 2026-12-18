<script setup lang="ts">
import type { DoneEventData } from '../types/agent'

type Execution = NonNullable<DoneEventData['execution']>
defineProps<{trace: NonNullable<Execution['knowledge']>}>()
</script>

<template>
  <section aria-label="知识检索诊断">
    <ol>
      <li v-for="(stage,i) in trace.stages" :key="i" :class="{failed: !stage.ok}">
        <span>{{stage.label}} · {{stage.detail}}</span><time>{{stage.ms}} ms</time>
      </li>
    </ol>
    <template v-if="trace.sources.length">
      <p>选取 {{trace.sources.length}} 段 · 已用于生成 {{trace.sources.filter(s=>s.sent).length}} 段 · 引用 {{trace.sources.filter(s=>s.cited).length}} 段</p>
      <details v-for="s in trace.sources" :key="s.index">
        <summary>[{{s.index}}] {{s.source}} · {{s.chars}} 字 · {{s.cited ? '已引用' : s.sent ? '未引用' : '未确认生成'}}</summary>
        <small v-for="(score,name) in s.scores" :key="name">{{name}} {{score}}　</small>
        <p v-if="s.expanded">命中切片 · {{s.chunkChars}} 字</p>
        <blockquote v-if="s.expanded">{{s.chunk}}</blockquote>
        <p>{{s.expanded ? '扩展上下文' : '原始切片'}} · {{s.sent ? '已用于生成' : '未确认生成'}}</p>
        <blockquote>{{s.preview}}{{s.chars>s.preview.length ? '…' : ''}}</blockquote>
      </details>
      <small>分数用于比较检索排名。引用编号有效不代表资料完整。</small>
    </template>
  </section>
</template>

<style scoped>
section {overflow-wrap:anywhere;line-height:1.6}
ol {padding:0;margin:.5rem 0}
li {display:flex;justify-content:space-between;gap:.75rem;border-top:1px solid #d3dfed;padding:.35rem 0}
time {white-space:nowrap;font-variant-numeric:tabular-nums}
.failed {color:#974607}
summary {cursor:pointer;font-weight:600}
details {background:white;border-radius:.4rem;margin:.45rem 0;padding:.5rem .7rem}
blockquote {border-left:3px solid #7299bf;padding-left:.65rem;margin:.4rem 0;white-space:pre-wrap}
</style>
