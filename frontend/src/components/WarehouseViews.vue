<script setup lang="ts">
import {computed,onMounted,ref} from 'vue'
import {system} from '../services/system'
import OperationsPanel from './OperationsPanel.vue'
import DocumentBrowser from './DocumentBrowser.vue'
const props=defineProps<{page:string;warehouse:string;codes:string[];user:string}>()
type Data={warehouse:string;rows:Record<string,string|number|null>[];more:boolean}
const result=ref<Data>(),busy=ref(false),error=ref(''),q=ref(''),pageNo=ref(1)
let filter=''
const heads=computed(()=>Object.keys(result.value?.rows[0]||{}))
const notes:Record<string,string>={
  putaway:'按未完成的入库订单行列出。请在库存作业选择物料和对应订单收货上架。',
  picking:'按未完成的出库订单行列出。请在库存作业选择物料和对应订单拣货发运。',
  countplan:'按已登记的盘点活动查看计划及应完成日。临时盘点请在库存作业中登记。',
  countorders:'含登记的盘点活动与直接过账的盘点作业。',
  freezes:'按授权范围展示冻结申请及审批结果。',
  lotstock:'按当前仓库的箱格明细汇总同一物料、批次的数量。',
  materials:'当前仓库已建账的物料。'
}
async function load(n=1,apply=true){
  if(busy.value)return
  if(apply)filter=q.value
  busy.value=true;error.value=''
  try{
    const data=await system<Data>('views/'+props.page+'?'+new URLSearchParams({q:filter,page:String(n)}))
    if(data.warehouse!==props.warehouse)throw Error('仓库已切换，请刷新')
    result.value=data;pageNo.value=n
  }catch(e){result.value=undefined;error.value=e instanceof Error?e.message:'查询失败'}
  finally{busy.value=false}
}
onMounted(()=>{if(!['executed','allocation'].includes(props.page))void load()})
</script>
<template>
<OperationsPanel v-if="page==='allocation'" page="allocation" :user="user"/>
<DocumentBrowser v-else-if="page==='executed'" kind="transferlog" :warehouse="warehouse" completed-only/>
<section v-else class="view">
  <form @submit.prevent="load()">
    <strong>{{warehouse}}</strong>
    <input type="search" aria-label="关键词" v-model.trim="q" placeholder="输入关键词筛选" maxlength="128">
    <button class="primary" :disabled="busy">查询</button>
    <button type="button" :disabled="busy" @click="q='';load()">重置</button>
    <a v-if="codes.includes('posting') && ['putaway','picking','countplan','countorders','stocks'].includes(page)" href="#/posting">库存作业 →</a>
  </form>
  <p v-if="notes[page]">{{notes[page]}}</p>
  <p v-if="busy" role="status">正在查询…</p>
  <p v-else-if="error" role="alert">{{error}}</p>
  <template v-else-if="result">
    <div v-if="heads.length" class="scroll"><table>
      <thead><tr><th v-for="h in heads" :key="h">{{h}}</th></tr></thead>
      <tbody><tr v-for="(row,i) in result.rows" :key="i"><td v-for="h in heads" :key="h">{{row[h]??'—'}}</td></tr></tbody>
    </table></div>
    <p v-else>当前仓库没有符合条件的记录。</p>
    <footer><button :disabled="pageNo===1" @click="load(pageNo-1,false)">上一页</button>
      第 {{pageNo}} 页　每页 20 条<button :disabled="!result.more" @click="load(pageNo+1,false)">下一页</button></footer>
  </template>
</section>
</template>
<style scoped>
.view{background:white;padding:22px;border-radius:14px;border:1px solid #e4e9ef;color:#153454;min-width:0}
form,footer{display:flex;align-items:center;gap:12px;flex-wrap:wrap}form{margin-bottom:18px}footer{justify-content:end;margin-top:16px;font-size:14px}
input,button,a{font:inherit;font-size:14px;border:1px solid #cbd9e3;border-radius:7px;padding:10px;background:white;color:inherit}a{margin-left:auto;text-decoration:none}button{cursor:pointer}button:disabled{opacity:.45}.primary{background:#145d91;color:white}p{padding:12px;background:#f0f7fb;border-radius:8px}p[role=alert]{color:#a32d09}
.scroll{overflow:auto}table{width:100%;border-collapse:collapse;white-space:nowrap;text-align:left}td,th{padding:13px;border-bottom:1px solid #e8edf1;font-size:14px}th{background:#f7f9fc}
</style>
