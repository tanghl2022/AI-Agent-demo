<template>
  <details class="approval">
    <summary>企业身份与冻结审批</summary>
    <label>访问令牌 <input type="password" autocomplete="off" :disabled="disabled || busy" v-model="token" @input="reset" /></label>
    <label>提案编号 <input v-model.trim="id" @input="reset" /></label>
    <button :disabled="busy || !token || !id" @click="submit()">核对提案</button>
    <p v-if="item">{{ item.requester }} 申请冻结 {{ item.material }} × {{ item.quantity }} · {{ item.status }}
      · 截止 {{ new Date(item.expires * 1000).toLocaleString() }}</p>
    <div v-if="item?.status === 'WAITING_APPROVAL'">
      <input placeholder="审批意见" v-model="remark" maxlength="1000" />
      <button :disabled="busy" @click="submit(false)">拒绝</button>
      <button :disabled="busy" @click="submit(true)">批准并冻结</button>
    </div>
    <p role="status">{{ note }}</p>
  </details>
</template>
<script setup lang="ts">
import { ref, watch } from 'vue'
import { apiHeaders, setCredential } from '../services/agent'
const token = ref(''), id = ref(''), remark = ref(''), note = ref(''), busy = ref(false)
const item = ref<{id:string; requester:string; material:string; quantity:number; status:string; expires:number}>()
defineProps<{disabled: boolean}>()
const emit = defineEmits<{ 'identity-change': [] }>()
watch(token, value => { setCredential(value); emit('identity-change') }, { flush: 'sync' })
function reset() { item.value = undefined; note.value = ''; remark.value = '' }
async function submit(approved?: boolean) {
  const inspect = approved === undefined
  const key = id.value, auth = token.value
  if (!inspect && (!item.value || item.value.id !== key ||
    !window.confirm((approved ? '确认冻结 ' : '确认拒绝 ') + item.value.material + ' × ' + item.value.quantity + '？'))) return
  busy.value = true
  try {
    const response = await fetch('/api/workflow/freeze/' + (inspect ? 'proposal/' + encodeURIComponent(key) : 'resume'), {
      method: inspect ? 'GET' : 'POST', headers: apiHeaders(),
      body: inspect ? undefined : JSON.stringify({threadId:key, approved, remark:remark.value})
    })
    if (!response.ok) throw Error()
    const data = await response.json()
    if (key !== id.value || auth !== token.value) return
    item.value = inspect && data.id === key ? data : undefined
    note.value = data.message || (inspect ? '' : data.status)
  } catch { reset(); note.value = '查询或审批失败，请核实权限和提案状态。' }
  finally { busy.value = false }
}
</script>
<style scoped>
.approval { background:white; padding:12px 18px; border-radius:12px; color:#334155 }
input,button { margin:6px; padding:6px; border:1px solid #cbd5e1; border-radius:6px }
summary,button { cursor:pointer }
</style>
