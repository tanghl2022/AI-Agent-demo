<script lang="ts">
import MarkdownIt from 'markdown-it'
// Model output is untrusted. Keep raw HTML, embedded images and external links inert.
const md = new MarkdownIt({ html:false, breaks:true }).disable(['link','image','autolink'])
</script>
<script setup lang="ts">
import {computed} from 'vue'
import type { ReferenceDocument } from '../types/agent'
import {legacyReferences} from '../utils/legacyReferences'
import DocumentReferences from './DocumentReferences.vue'
const props=defineProps<{text:string;documents?:ReferenceDocument[]}>()
const parts=computed(()=>props.text.split(/\r?\n\r?\n参考资料\r?\n(?=\[\d+\])/))
const files=computed(()=>props.documents?.length ? props.documents :
  parts.value.length===2 ? legacyReferences(parts.value[1] ?? '') : [])
const candidates=computed(()=>!props.documents?.length && /以下为检索候选|以下为检索原文/.test(parts.value[0] ?? ''))
const html=computed(()=>md.render(parts.value[0] ?? ''))
</script>
<template>
  <div class="answer">
    <div class="prose" v-html="html"></div>
    <DocumentReferences v-if="files.length" :documents="files" :candidates="candidates"/>
    <details v-else-if="parts.length>1">
      <summary>参考资料 · 查看出处与原文</summary>
      <div v-for="source in parts.slice(1)" :key="source" class="source">{{ source }}</div>
    </details>
  </div>
</template>
<style scoped>
.answer { white-space:normal; overflow-wrap:anywhere; min-width:0 }
.prose :deep(> :first-child) { margin-top:0 }
.prose :deep(> :last-child) { margin-bottom:0 }
.prose :deep(:is(p,ul,ol,pre,blockquote)) { margin: .45em 0 }
.prose :deep(:is(ul,ol)) { padding-left:1.5em }
.prose :deep(:is(h1,h2,h3,h4)) { font-size:1.1em; margin:.8em 0 .25em }
.prose :deep(blockquote) { padding-left:12px;border-left:3px solid #91aaca;color:#475569 }
.prose :deep(table) { display:block; overflow-x:auto; border-collapse:collapse; margin:8px 0 }
.prose :deep(:is(th,td)) { padding:5px 10px; border:1px solid #ced9e6; background:white; min-width:5em }
.prose :deep(th) { background:#e7edf6 }
.prose :deep(pre) { overflow:auto; padding:10px; background:#e6edf5; border-radius:6px }
details { border-top:1px solid #d9e1ec; margin-top:10px; padding-top:7px; font-size:13px }
summary { cursor:pointer;color:#155699 }
.source { white-space:pre-wrap; margin-top:8px; color:#415269; max-height:18rem; overflow:auto }
</style>
