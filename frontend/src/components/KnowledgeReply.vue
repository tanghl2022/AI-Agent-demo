<script setup lang="ts">
import {ref} from 'vue'
import type {DoneEventData} from '../types/agent'
import {apiHeaders} from '../services/agent'
import ChatAnswer from './ChatAnswer.vue'
const props=defineProps<{answer:NonNullable<DoneEventData['knowledgeAnswer']>,question:string,text:string,disabled:boolean}>()
defineEmits<{ask:[question:string]}>()
const labels={ANSWERED:'知识解答',PARTIAL:'部分可确认',NO_EVIDENCE:'暂无依据',NEED_CLARIFICATION:'请确认',DEGRADED:'仅展示原文'}
const state=ref<'idle'|'sending'|'sent'|'error'>('idle')
async function vote(value:'helpful'|'missing'){
  state.value='sending'
  try {
    const response=await fetch('/api/agent/kb',{method:'POST',headers:apiHeaders(),
      body:JSON.stringify({conversationId:'knowledge',message:'feedback',action:'feedback',
        payload:{question:props.question,vote:value}})})
    if(!response.ok) throw new Error()
    state.value='sent'
  } catch {state.value='error'}
}
</script>
<template>
  <strong>{{labels[answer.status]}}</strong>
  <ChatAnswer :documents="answer.documents" :text="text.includes('参考资料') ? text : answer.body"/>
  <button v-if="answer.followup" :disabled="disabled" @click="$emit('ask',answer.followup)">{{answer.followup}}</button>
  <div v-if="question" class="feedback" aria-live="polite">
    <span v-if="state==='sent'">反馈已提交</span>
    <template v-else>
      <small>{{state==='error'?'提交失败，请重试':'反馈会将本次问题提交给知识管理员'}}</small>
      <button :disabled="state==='sending'" @click="vote('helpful')">有帮助</button>
      <button :disabled="state==='sending'" @click="vote('missing')">未解决</button>
    </template>
  </div>
</template>
<style scoped>
.feedback{display:flex;align-items:center;gap:.5rem;flex-wrap:wrap;margin-top:1rem;color:#53647c}
button{padding:.3rem .6rem;border:1px solid #bccadb;background:white;border-radius:6px;color:#205488;cursor:pointer}
</style>
