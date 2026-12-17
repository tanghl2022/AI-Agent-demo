<script setup lang="ts">
import {ref,onUnmounted} from 'vue'
import DiagnosisCard from './DiagnosisCard.vue'
import type {Report} from '../utils/diagnosis'
import {system} from '../services/system'
import {apiHeaders} from '../services/agent'
defineProps<{disabled:boolean}>()
defineEmits<{ask:[question:string]}>()
const report=ref<Report>()
const busy=ref(false), status=ref('')
const controller=new AbortController()
onUnmounted(()=>controller.abort())
async function load(){
  if(busy.value)return
  busy.value=true
  report.value=undefined
  status.value='正在读取当前仓库存与到货方案…'
  try{
    const response=await fetch('/api/agent/health',{method:'POST',headers:apiHeaders(),signal:controller.signal,
      body:JSON.stringify({conversationId:'simulation',message:'跨仓调拨建议'})})
    if(!response.ok)throw Error()
    const data=await response.json()
    if(data.health?.rows?.length)report.value=data.health
    status.value=report.value?'':data.answer||'暂无可模拟物料'
  }catch{status.value='无法取得测算数据，请检查当前仓库权限或重试。'}
  finally{busy.value=false}
}
const material=ref('')
const whatIf=ref<{summary:string;total:number;rows:{doc:string;actual:number;evidence:string}[]}>()
const error=ref('')
async function simulate(){
  if(busy.value||!material.value)return
  busy.value=true
  whatIf.value=undefined
  error.value=''
  try{
    whatIf.value=await system('documents/holds?'+new URLSearchParams({state:'SIMULATE',material:material.value}))
  }catch(e){error.value=(e as Error).message}
  finally{busy.value=false}
}
</script>
<template>
  <section>
    <h3>今日出库 · 超期预占释放测算</h3>
    <p>只考虑其他业务日已超期、仍未完成订单的有效预占。模拟结果不会改变库存或订单。</p>
    <form @submit.prevent="simulate">
      <input aria-label="物料编码" v-model.trim="material" required :disabled="busy" maxlength="128" placeholder="输入物料编码" @input="whatIf=undefined"/>
      <button :disabled="busy||!material">开始测算</button>
    </form>
    <p v-if="error" role="alert">{{error}}</p>
    <article v-if="whatIf">
      <strong>{{whatIf.summary}}</strong>
      <details v-if="whatIf.total"><summary>相关订单 {{whatIf.total}} 条，最多展示 20 条</summary>
        <p v-for="r in whatIf.rows" :key="r.doc">{{r.doc}} · 预占 {{r.actual}} 件 · {{r.evidence}}</p>
      </details>
    </article>
    <h3>七天到货与调拨方案</h3>
    <p>比较未来七天到货与调拨方案。调整延期天数只切换本次测算结果。
      <button :disabled="busy" @click="load">{{busy?'处理中…':'读取当天健康快照'}}</button></p>
    <p role="status">{{status}}</p>
    <DiagnosisCard v-if="report" :report="report" :disabled="disabled" @ask="$emit('ask',$event)" />
  </section>
</template>


<style scoped>
section{background:white;padding:24px;border-radius:12px;line-height:1.7}
form{display:flex;gap:10px;flex-wrap:wrap}
input,button{font:inherit;padding:8px 14px;border:1px solid #ccd8e3;border-radius:8px}
button{color:white;background:#12619a;cursor:pointer}
button:disabled{opacity:.55}
article{margin:14px 0;padding:14px;background:#eff6fc;border-radius:8px}
summary{cursor:pointer;color:#13578c}
</style>
