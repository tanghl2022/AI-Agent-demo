<template>
  <section class="approval">
    <h3>{{ approve ? '审批队列' : '我的冻结申请' }}</h3>
    <form v-if="!approve" @submit.prevent="create">
      <label>物料编码<input v-model.trim="material" required maxlength="64" /></label>
      <label>申请冻结数量<input type="number" v-model.number="quantity" required min="1" /></label>
      <button :disabled="busy">提交冻结申请</button>
    </form>
    <button :disabled="busy" @click="list">刷新最近 100 条</button>
    <p v-if="queue && !queue.length">暂无提案</p>
    <p v-if="listError">{{ listError }}</p>
    <div v-for="row in queue" :key="row.id">
      <button :disabled="busy" @click="id=row.id;reset();submit()">{{ row.material }} × {{ row.qty }}</button>
      {{ row.requester }} · {{ row.status }}　{{ row.reviewer }} {{ row.remark }}
    </div>
    <h3>核对冻结提案</h3>
    <label>提案编号 <input v-model.trim="id" @input="reset" /></label>
    <button :disabled="busy || !id" @click="submit()">核对提案</button>
    <p v-if="item">{{ item.requester }} 申请冻结 {{ item.material }} × {{ item.quantity }} · {{ item.status }}
      · 截止 {{ new Date(item.expires * 1000).toLocaleString() }}</p>
    <div v-if="approve && item?.status === 'WAITING_APPROVAL'">
      <input placeholder="审批意见" v-model="remark" maxlength="1000" />
      <button :disabled="busy" @click="submit(false)">拒绝</button>
      <button :disabled="busy" @click="submit(true)">批准并冻结</button>
    </div>
    <p role="status">{{ note }}</p>
  </section>
</template>
<script setup lang="ts">
import { ref, onMounted } from 'vue'
import { system } from '../services/system'
const material=ref(''),quantity=ref(1)
async function create(){
  if(!confirm('提交 '+material.value+' 的冻结申请，共 '+quantity.value+' 件？'))return
  busy.value=true
  try{
    const response=await system<{id:string}>('freeze/create',{id:crypto.randomUUID(),material:material.value,quantity:quantity.value})
    reset()
    id.value=response.id
    note.value='申请已提交，等待另一位审批人复核。'
    await list()
  }catch{note.value='未确认提交结果，请刷新申请列表并检查权限及可用量。'}
  finally{busy.value=false}
}
const id = ref(''), remark = ref(''), note = ref(''), busy = ref(false)
const item = ref<{id:string; requester:string; material:string; quantity:number; status:string; expires:number}>()
defineProps<{approve: boolean}>()
const queue = ref<{id:string;material:string;qty:number;requester:string;status:string;reviewer:string;remark:string}[]>()
const listError = ref('')
async function list() {
  try {
    queue.value = await system('manage/proposals')
    listError.value = ''
  } catch { listError.value = '队列需要账号会话，仍可按编号核对。' }
}
onMounted(list)
function reset() { item.value = undefined; note.value = ''; remark.value = '' }
async function submit(approved?: boolean) {
  const inspect = approved === undefined
  const key = id.value
  if (!inspect && (!item.value || item.value.id !== key ||
    !window.confirm((approved ? '确认冻结 ' : '确认拒绝 ') + item.value.material + ' × ' + item.value.quantity + '？'))) return
  busy.value = true
  try {
    const data = await system<NonNullable<typeof item.value> & {message?:string}>(
      'freeze/'+(inspect?'inspect':'decide'),{id:key,approved,remark:remark.value})
    if (key !== id.value) return
    item.value = inspect && data.id === key ? data : undefined
    if (!inspect) await list()
    note.value = data.message || (inspect ? '' : data.status)
  } catch { reset(); note.value = '查询或审批失败，请核实权限和提案状态。' }
  finally { busy.value = false }
}
</script>
<style scoped>
.approval { background:white; padding:12px 18px; border-radius:12px; color:#334155 }
input,button { margin:6px; padding:6px; border:1px solid #cbd5e1; border-radius:6px }
button { cursor:pointer }
</style>
