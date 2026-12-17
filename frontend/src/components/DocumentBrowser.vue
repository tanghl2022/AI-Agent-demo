<script setup lang="ts">
import {computed,onMounted,reactive,ref} from 'vue'
import {system} from '../services/system'
import {choices,csv,fields,labels,line,states,type Result,type Row} from '../utils/documents'
import Workbench from './Workbench.vue'
import NewOrder from './NewOrder.vue'
const props=defineProps<{kind:string;warehouse:string;tenant?:string;user?:string;canCreate?:boolean;completedOnly?:boolean}>()
const receipt=ref<Row>()
const dialog=ref<HTMLDialogElement>()
const posting=ref(false)
function receive(row:Row){
  if(!props.canCreate || active.value!=='receipts' || row.state!=='OPEN' || posting.value)return
  selected.value=undefined
  receipt.value=row
  dialog.value?.showModal()
}
async function received(qty:number){
  const doc=receipt.value?.doc
  dialog.value?.close()
  receipt.value=undefined
  await load(page.value,false)
  notice.value=doc+' 已入库 '+qty+' 件。'+(error.value?'列表更新失败，请刷新后核对。':'订单进度已更新。')
}
const notice=ref('')
async function created(doc:string,material:string){
  reset()
  Object.assign(form,{doc,material})
  await load()
  notice.value='已创建 '+doc+'，当前按单号与物料筛选。点击重置查看全部。'
}
const initial=()=>({q:'',doc:'',material:'',lot:'',state:'',from:'',to:''})
const form=reactive(initial())
const page=ref(1),asc=ref(props.kind==='batches'),busy=ref(false),error=ref('')
const result=ref<Result>(),selected=ref<Row>(),active=ref(props.kind)
const title=computed(()=>props.completedOnly?'调拨执行记录':labels[active.value])
let filters=initial()
async function load(n=1,apply=true){
  if(busy.value)return
  notice.value=''
  if(apply)filters={...form}
  if(filters.from&&filters.to&&filters.from>filters.to){error.value='开始日期不能晚于结束日期';return}
  busy.value=true;error.value='';selected.value=undefined
  const query=new URLSearchParams({page:String(n),asc:String(asc.value)})
  for(const [k,v] of Object.entries(filters))if(v)query.set(k,v)
  if(props.completedOnly)query.set('state','DONE')
  try{
    const data=await system<Result>('documents/'+active.value+'?'+query)
    if(data.warehouse!==props.warehouse)throw Error('仓库已切换，请重新登录')
    result.value=data;page.value=n
  }catch(e){result.value=undefined;error.value=e instanceof Error?e.message:'查询失败'}
  finally{busy.value=false}
}
function reset(kind=active.value){
  active.value=kind;asc.value=kind==='batches'
  Object.assign(form,initial())
}
function related(row:Row,kind:string){
  reset(kind);form.material=row.material
  if(kind==='batches')form.lot=row.lot
  void load()
}
function download(){
  if(!result.value)return
  const url=URL.createObjectURL(new Blob([csv(active.value,result.value.rows)],{type:'text/csv;charset=utf-8'}))
  const a=document.createElement('a');a.href=url;a.download=title.value+'-'+props.warehouse+'-'+page.value+'.csv';a.click()
  setTimeout(()=>URL.revokeObjectURL(url),2000)
}
onMounted(()=>load())
</script>
<template>
<section class="docs">
  <dialog ref="dialog" aria-label="办理入库" @cancel="posting && $event.preventDefault()" @close="receipt=undefined">
    <header><h3>办理入库 · {{receipt?.doc}}</h3><button :disabled="posting" @click="dialog?.close()">关闭</button></header>
    <Workbench v-if="receipt && canCreate" page="posting" :receipt="receipt" :tenant="tenant||''" :user="user||''" :knowledge="false" @working="posting=$event" @received="received"/>
  </dialog>
  <header>
    <div><small>{{warehouse}}　/　{{title}}</small>
      <strong v-if="result">{{result.total}} <span>条记录</span></strong>
    </div>
    <button v-if="active!==kind" :disabled="busy" @click="reset(kind);load()">返回{{labels[kind]}}</button>
    <template v-if="active==='receipts'||active==='shipments'">
      <NewOrder v-if="canCreate" :key="active" :kind="active" :warehouse="warehouse" :disabled="busy" @created="created"/>
      <small v-else>新增订单需要库存作业权限</small>
    </template>
    <button :disabled="busy||!result?.rows.length" @click="download">导出本页 CSV</button>
  </header>
  <form @submit.prevent="load()"><fieldset :disabled="busy">
    <label>关键词<input placeholder="单号、物料或批次" maxlength="128" v-model.trim="form.q"></label>
    <label>单据编号<input placeholder="精确匹配" maxlength="128" v-model.trim="form.doc"></label>
    <label>物料编码<input placeholder="精确匹配" maxlength="128" v-model.trim="form.material"></label>
    <label v-if="active==='batches'">批次号<input maxlength="128" v-model.trim="form.lot"></label>
    <label v-if="!completedOnly">状态<select v-model="form.state"><option value="">全部状态</option><option v-for="s in choices[active]" :value="s" :key="s">{{states[s]}}</option></select></label>
    <label>开始日期<input type="date" v-model="form.from"></label>
    <label>结束日期<input type="date" v-model="form.to"></label>
    <button class="primary">查询</button><button type="button" @click="reset();load()">重置</button>
  </fieldset></form>
  <p v-if="notice" role="status">{{notice}}</p>
  <p v-if="busy" role="status">正在查询{{title}}…</p>
  <p v-else-if="error" role="alert">{{error}}</p>
  <template v-else-if="result">
    <p class="summary">{{result.summary}}</p>
    <div class="scroll" v-if="result.rows.length">
      <table>
        <thead><tr><th v-for="(h,i) in fields(active)" :key="h">
          <button class="link" v-if="i===1" @click="asc=!asc;load(1,false)">{{h}} {{asc?'↑':'↓'}}</button>
          <template v-else>{{h}}</template>
        </th></tr></thead>
        <tbody><tr v-for="(r,index) in result.rows" :key="index">
          <td v-for="(v,i) in line(r)" :key="i">
            <button v-if="!i && active==='receipts' && r.state==='OPEN' && canCreate" class="primary receive" @click="receive(r)">办理入库</button>
            <button class="link" v-if="!i" @click="selected=r">{{v}}</button>
            <span v-else-if="i===4" class="tag" :class="r.state">{{v}}</span>
            <template v-else>{{v===''||v==null?'—':v}}</template>
          </td>
        </tr></tbody>
      </table>
    </div>
    <p v-else>当前仓库没有符合条件的记录。请检查筛选条件和单据同步情况。</p>
    <footer><button :disabled="page<=1" @click="load(page-1,false)">上一页</button>
      第 {{page}} 页　每页 20 条<button :disabled="page*20>=result.total" @click="load(page+1,false)">下一页</button>
    </footer>
  </template>
  <div v-if="selected" class="shade" @click.self="selected=undefined" @keydown.esc="selected=undefined">
    <section class="detail" role="dialog" aria-label="单据详情">
      <header><h3>{{title}} · {{selected.doc}}</h3><button @click="selected=undefined">关闭</button></header>
      <dl><template v-for="(v,i) in line(selected)" :key="i"><dt>{{fields(active)[i]}}</dt><dd>{{v===''||v==null?'—':v}}</dd></template></dl>
      <template v-if="!completedOnly">
      <button v-if="active==='receipts' && selected.state==='OPEN' && canCreate" class="primary" @click="receive(selected)">办理入库</button>
      <p>按物料联查</p>
      <button v-for="k in ['receipts','shipments','holds','batches','counts'].filter(k=>k!==active)" :key="k" @click="related(selected,k)">{{labels[k]}}</button>
      </template>
    </section>
  </div>
</section>
</template>
<style scoped>
dialog{width:min(850px,94vw);border:0;border-radius:14px;color:inherit;padding:20px;max-height:90vh;overflow:auto}
dialog::backdrop{background:#102f5166}
.receive{margin-right:8px;white-space:nowrap}
.docs{background:#fff;border:1px solid #e4e9ef;border-radius:14px;padding:20px;color:#153454;min-width:0}
header,footer,fieldset{display:flex;align-items:center;flex-wrap:wrap;gap:12px}header>div,header>h3{margin-right:auto}small,strong{display:block}strong{font-size:26px;margin-top:5px}strong span,small,footer,dt{font-size:13px;color:#506b82}
fieldset{border:0;align-items:end;padding:17px 0}label{display:grid;gap:6px;font-size:13px}input,button,select{font:inherit;padding:9px 11px;border:1px solid #cbd9e3;border-radius:7px;color:inherit;background:white}input{max-width:160px}button{cursor:pointer;font-size:14px}button:disabled{opacity:.4;cursor:default}.primary{background:#145d91;color:white;border-color:#145d91}.summary{background:#f0f7fb;padding:12px;margin:0 0 14px;line-height:1.65;border-radius:7px}
.scroll{overflow:auto}table{width:100%;border-collapse:collapse;text-align:left;font-size:14px}td,th{padding:13px 10px;white-space:nowrap;border-bottom:1px solid #e8edf1}th{background:#f7f9fc}td:last-child{white-space:normal;min-width:250px;line-height:1.65}td:first-child{max-width:180px;white-space:normal;overflow-wrap:anywhere}.link{padding:0;color:#085e9c;border:0;background:none;text-align:left}.tag{border-radius:5px;padding:4px 7px;color:#16654a;background:#e7f5ee}.SHORT,.CLUE,.PENDING,.OPEN,.UNKNOWN,.READY{background:#fff2df;color:#924610}footer{justify-content:flex-end;margin-top:18px}.shade{position:fixed;inset:0;background:#102f5144;z-index:50;display:flex;justify-content:flex-end}.detail{width:min(480px,90vw);background:white;padding:24px;overflow:auto;box-shadow:-6px 0 24px #172b4822;overflow-wrap:anywhere}.detail button{margin:4px}dl{display:grid;grid-template-columns:110px 1fr;gap:18px}dd{margin:0;line-height:1.6}[role=alert]{color:#96300c}
</style>
