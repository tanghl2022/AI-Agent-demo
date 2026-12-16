<script setup lang="ts">
import {ref,reactive} from 'vue'
import {system} from '../services/system'
import {labels} from '../utils/documents'
const props=defineProps<{kind:string;warehouse:string;disabled:boolean}>()
const emit=defineEmits<{created:[doc:string,material:string]}>()
const dialog=ref<HTMLDialogElement>(),saving=ref(false),error=ref('')
const draft=reactive({orderNo:'',material:'',qty:1,due:''})
const materials=ref<string[]>([])
async function open(){
  Object.assign(draft,{orderNo:'',material:'',qty:1,due:''})
  error.value=''
  dialog.value?.showModal()
  try{
    const rows=await system<{material:string}[]>('workbench/catalog',{material:'*'})
    materials.value=[...new Set(rows.map(r=>r.material))]
  }catch{materials.value=[]}
}
async function save(){
  if(saving.value||!['receipts','shipments'].includes(props.kind))return
  if(!draft.orderNo||!draft.material){error.value='请输入订单编号和物料编码。';return}
  saving.value=true;error.value=''
  try{
    await system('workbench/order',{...draft,kind:props.kind==='receipts'?'IN':'OUT'})
    dialog.value?.close()
    emit('created',draft.orderNo,draft.material)
  }catch(e){error.value=e instanceof Error?e.message:'请先按单号核对创建结果。'}
  finally{saving.value=false}
}
</script>
<template>
<button class="primary" :disabled="disabled||saving" @click="open">＋ 新增{{labels[kind]}}</button>
<dialog ref="dialog" aria-labelledby="new-title" @cancel="saving && $event.preventDefault()">
  <h3 id="new-title">新增{{labels[kind]}} · {{warehouse}}</h3>
  <p>建单后可在「库存作业」中{{kind==='receipts'?'收货上架':'预占或发货'}}。建单不会改变库存。</p>
  <form @submit.prevent="save"><fieldset :disabled="saving">
    <label>订单编号<input autofocus required maxlength="64" v-model.trim="draft.orderNo"></label>
    <label>物料编码<input list="order-materials" required maxlength="64" placeholder="选择或输入已建账物料" v-model.trim="draft.material"></label>
    <datalist id="order-materials"><option v-for="m in materials" :key="m" :value="m"/></datalist>
    <label>计划数量（件）<input required type="number" min="1" max="2147483647" step="1" v-model.number="draft.qty"></label>
    <label>应完成日<input required type="date" v-model="draft.due"></label>
  </fieldset>
  <p v-if="error" role="alert">{{error}}</p>
  <footer><button type="button" :disabled="saving" @click="dialog?.close()">取消</button>
    <button class="primary" :disabled="saving">{{saving?'正在创建…':'确认创建'}}</button></footer>
  </form>
</dialog>
</template>
<style scoped>
dialog{color:#153454;border:0;border-radius:14px;padding:24px;width:min(490px,80vw)}dialog::backdrop{background:#102f5155}h3{margin:0}p{font-size:14px;line-height:1.6}fieldset{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(195px,100%),1fr));min-width:0;margin:0;border:0;padding:10px 0;gap:16px}label{display:grid;gap:6px;font-size:14px}input,button{font:inherit;padding:10px;border:1px solid #cbd9e3;border-radius:7px;background:white;min-width:0}button{cursor:pointer;font-size:14px}.primary{background:#145d91;color:white;border-color:#145d91}footer{display:flex;justify-content:end;gap:12px;margin-top:16px}[role=alert]{color:#96300c}
</style>
