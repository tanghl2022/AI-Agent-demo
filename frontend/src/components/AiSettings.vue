<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { apiHeaders } from '../services/agent'
const props=defineProps<{mode?:string}>()
const params=ref<Record<string,string|number>>({})
const stats=ref<{ranks:number[];elapsedMs:number;queries:number}>()
type Policy = {id:number;model:string;guidance:string;author:string;created:string}
type Settings = {models:string[];policies:Policy[];scores:{count:number;hits:number;author:string;time:string}[]}
const data=ref<Settings>()
const model=ref(''), guidance=ref(''), status=ref(''), cases=ref(''), busy=ref(false)
const results=ref<boolean[]>([])
function fill(policy?:Policy) {
  model.value=policy?.model ?? data.value?.models[0] ?? ''
  guidance.value=policy?.guidance ?? ''
}
async function call(message:string,payload:object={}) {
  const reply=await fetch('/api/agent/ai-settings',{method:'POST',headers:apiHeaders(),
    body:JSON.stringify({conversationId:'assistant-settings',message,payload})})
  if(!reply.ok) throw Error('操作失败，请核对模型、样例和管理权限。')
  return reply.json()
}
async function run(action='settings') {
  busy.value=true
  status.value=''
  try {
    if(props.mode==='parameters'){
      params.value=await call('parameters')
    } else if(action==='evaluate') {
      results.value=[]
      if(!confirm('将使用当前检索配置运行评测。线上模型会收到样例问题，请确认可以发送。'))return
      const inputs=cases.value.trim().split('\n').map(line=>{
        const split=line.indexOf('|')
        if(split<1 || !line.slice(split+1).trim()) throw Error('每行填写问题和预期原文，中间用 | 分隔。')
        return {query:line.slice(0,split).trim(),expected:line.slice(split+1).trim()}
      })
      const result=await call('evaluate',{cases:inputs})
      results.value=result.results
      stats.value=result
      if(data.value) data.value.scores=(await call('settings')).scores
    } else {
      data.value=await call(action,{model:model.value,guidance:guidance.value})
      fill(data.value?.policies[0])
      if(action==='configure') status.value='已发布新版本，仅对当前仓库知识问答生效。'
    }
  } catch(e) {status.value=e instanceof Error?e.message:'加载失败'}
  finally {busy.value=false}
}
onMounted(()=>run())
</script>
<template>
  <section>
    <h3>{{mode==='parameters'?'当前服务运行参数':mode==='evaluation'?'当前仓库 · 前三条召回评测':'知识问答配置'}}</h3>
    <template v-if="mode==='parameters'">
      <p>只读配置，修改 backend/.env 并重启 Agent 后生效。</p>
      <p v-for="(value,name) in params" :key="name">{{name}}　<strong>{{value}}</strong></p>
    </template>
    <p role="status">{{ status }}</p>
    <fieldset v-if="data" :disabled="busy">
      <template v-if="mode!=='evaluation'">
      <label>模型　<select v-model="model"><option v-for="m in data.models" :key="m">{{ m }}</option></select></label>
      <p>仅使用当前服务提供的允许模型。以下提示词可指定回答风格，引用规则始终生效。</p>
      <textarea v-model="guidance" maxlength="800" placeholder="例如，先说明结论，再按顺序列出操作步骤。" />
      <button :disabled="!model" @click="run('configure')">发布新版本</button>
      <details><summary>版本历史 · 载入旧版本后可重新发布</summary>
        <p v-for="p in data.policies" :key="p.id"><button @click="fill(p)">载入 v{{ p.id }}</button>
          {{ p.created }} · {{ p.author }} · {{ p.model }}　{{ p.guidance }}</p>
      </details>
      </template>
      <template v-else>
      <p>按行输入最多 30 组样例，检查前三条切片是否包含预期原文。相同问题只检索一次，历史只保存汇总。</p>
      <textarea v-model="cases" placeholder="盘点差异怎么处理 | 双人复核" @input="results=[]" />
      <button :disabled="!cases.trim()" @click="run('evaluate')">运行评估</button>
      <p v-if="results.length && stats">命中 {{results.filter(Boolean).length}} / {{results.length}} · 检索 {{stats.queries}} 次 · {{stats.elapsedMs}} ms</p>
      <span v-for="(hit,i) in results" :key="i">{{ i+1 }} · {{ hit?'第 '+stats?.ranks?.[i]+' 位':'未命中' }}　</span>
      <p v-for="(s,i) in data.scores" :key="i">{{ s.time }} · {{ s.author }} · 命中 {{ s.hits }}/{{ s.count }}</p>
      </template>
    </fieldset>
  </section>
</template>
<style scoped>
section{margin-top:24px;padding-top:12px;border-top:1px solid #eee}
fieldset{border:0;padding:0;min-width:0}textarea{width:100%;min-height:90px;box-sizing:border-box}
textarea,select,button{font:inherit;padding:10px;border:1px solid #d5dfe6;border-radius:8px}
button{color:#984317;background:#fff5ec;margin:8px 10px 8px 0;cursor:pointer}summary{cursor:pointer}
</style>
