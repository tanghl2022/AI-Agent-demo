<script setup lang="ts">
import { computed, ref } from 'vue'
import { requestSkills, type Library } from '../services/skills'

const data = ref<Library>()
const name = ref('')
const draft = ref('')
const busy = ref(false)
const status = ref('')
const selected = computed(()=>data.value?.entries.find(s=>s.name===name.value))
const history = computed(()=>data.value?.history.filter(s=>s.name===name.value))
function select(value:string) {
  name.value=value
  draft.value=selected.value?.body ?? ''
}
async function refresh(publish=false) {
  if (busy.value) return
  if (publish && !confirm('新正文将进入当前仓库的模型提示。请确认不含敏感数据，发布后新调查立即生效。')) return
  busy.value=true
  status.value=''
  try {
    if (publish && data.value) {
      const result=await requestSkills({revision:data.value.revision,name:name.value,body:draft.value})
      status.value='已发布版本 '+result.revision+'。'
    }
    const latest:Library=await requestSkills()
    data.value=latest
    select(name.value || latest.entries[0]?.name || '')
  } catch (e) { status.value+=e instanceof Error?e.message:'加载失败' }
  finally { busy.value=false }
}
function open(event:Event) {
  if ((event.target as HTMLDetailsElement).open && !data.value) refresh()
}
</script>
<template>
  <details class="skills" @toggle="open">
    <summary>当前仓库 · 业务 Skills 管理</summary>
    <p role="status">{{status}}</p>
    <button class="secondary-button" :disabled="busy" @click="refresh()">刷新并放弃草稿</button>
    <fieldset v-if="data" :disabled="busy">
      <legend>仓库版本 {{data.revision}}</legend>
      <label>调查方法
        <select :value="name" @change="select(($event.target as HTMLSelectElement).value)">
          <option v-for="s in data.entries" :key="s.name" :value="s.name">{{s.description}}</option>
        </select>
      </label>
      <p>{{selected?.name}} · 内置版本 {{selected?.version}} · 只读动作 {{selected && [selected.action,...selected.also_for].join('、')}}</p>
      <textarea v-model="draft" aria-label="调查方法正文" rows="9" :maxlength="data.limit"/>
      <p>只填写调查方法、证据要求和停止条件。{{draft.length}} / {{data.limit}}</p>
      <button :disabled="!draft.trim() || draft.trim()===selected?.body" @click="refresh(true)">发布新版本</button>
      <button class="secondary-button" @click="draft=data.defaults.find(s=>s.name===name)?.body ?? ''">载入内置版本</button>
      <details v-for="item in history" :key="item.revision">
        <summary>版本 {{item.revision}} · {{item.author}} · {{new Date(item.created).toLocaleString()}}</summary>
        <pre>{{item.body}}</pre>
        <button class="secondary-button" @click="draft=item.body">载入此版本，发布后回滚</button>
      </details>
    </fieldset>
  </details>
</template>
<style scoped>
.skills { margin: 1rem 0; }
.skills summary { cursor:pointer; font-weight:600; padding:.6rem 0; }
.skills textarea { width:100%; resize:vertical; box-sizing:border-box; }
.skills pre { white-space:pre-wrap; overflow-wrap:anywhere; }
.skills fieldset { min-width:0; margin-top:.8rem; }
</style>
