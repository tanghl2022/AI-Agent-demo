<script setup lang="ts">
import {onMounted,ref,reactive} from 'vue'
import {apiHeaders} from '../services/agent'
const props=defineProps<{page:string;tenant:string;user:string;knowledge:boolean}>()
type Slot={box:string;slot:number;lot:string;qty:number;cell:string}
type Job=Slot & {expired:boolean;id:string;material:string;kind:string;creator:string;state:string;before_qty:number;dest:string;dest_slot:number;created:string;before_total:number;after_total:number;posted:string;reviewer:string}
type Book={stock:{total:number;reserved:number;frozen:number};available:number;difference:number;slots:Slot[];entries:Job[]}
type Task={id:string;material:string;decision:string;baseline:number;available:number;actual:number;due:string;overdue:boolean;outcome:string}
type Quote={options:{name:string;cost:number;gap:number}[];unavailable:string[]}
type Master=Slot & {area:string;shelf:string;material:string;total:number;available:number;row_no:number;col_no:number;level_no:number}
const catalog=ref<Master[]>(),filter=ref('')
async function browse(){catalog.value=await api('catalog',{material:filter.value.trim()||'*'})}
async function choose(r:Master){
  material.value=r.material
  decision.value=investigation.value=''
  Object.assign(job,{box:r.box||'',slot:r.slot||1,lot:r.lot||'',qty:1,dest:'',destSlot:1})
  catalog.value=undefined
  await load()
}
const material=ref(''),book=ref<Book>(),busy=ref(false),notice=ref(''),error=ref('')
const jobs=ref<Job[]>([]),tasks=ref<Task[]>([]),quote=ref<Quote>()
const job=reactive({kind:'IN',box:'',slot:1,lot:'',dest:'',destSlot:1,qty:1})
const fees=reactive({days:2,expedite:null as number|null,transfer:null as number|null,penalty:null as number|null})
const decision=ref(''),due=ref(''),notes=reactive<Record<string,string>>({})
const kinds:Record<string,string>={IN:'入库',OUT:'出库',MOVE:'移库',COUNT:'盘点'}
const states:Record<string,string>={PENDING:'待复核',DONE:'已过账',REJECTED:'已驳回'}
const investigation=ref(''),base=ref('')
async function agent<T>(path:string,data:object):Promise<T>{
  const r=await fetch('/api/agent/'+path,{method:'POST',headers:apiHeaders(),body:JSON.stringify(data),signal:AbortSignal.timeout(30000)})
  if(!r.ok) throw Error('请核对权限、物料编码或目标知识库。')
  return r.json()
}
async function investigate(){
  const evidence=await agent<{answer:string;steps:string[]}>('investigate',{conversationId:'ledger',message:material.value})
  investigation.value=evidence.answer
  if(!decision.value) decision.value=evidence.steps.join('。').slice(0,500)
}
async function draft(t:Task){
  if(!base.value.trim() || !confirm('将本次复盘保存为知识草稿？发布前请核对内容和授权范围。'))return
  const text=[t.material,t.decision,t.outcome,'可用量 '+t.baseline+' → '+t.actual+' 件'].join('\n')
  const content=btoa(String.fromCharCode(...new TextEncoder().encode(text)))
  await agent('kb',{message:'upload',conversationId:'ledger',action:'upload',payload:{
    base:base.value.trim(),title:'复盘 '+t.material.slice(0,40)+' '+t.id,filename:'review.txt',content}})
  notice.value='复盘已保存为未发布草稿，请在知识中心核对。'
}
async function api<T>(action:string,payload:object={}):Promise<T>{
  const r=await fetch('/api/system/workbench/'+action,{method:'POST',headers:apiHeaders(),body:JSON.stringify(payload),signal:AbortSignal.timeout(20000)})
  if(!r.ok) throw Error(({400:'请检查数量、箱格、批次和可用量。',401:'请重新登录',403:'权限不足或不能复核自己的申请。',404:'未找到物料或单据。',422:'缺少当日批次、需求或在途快照，暂时无法比较费用。',409:'版本已变化、位置冲突或申请过期，请刷新后核对。'} as Record<number,string>)[r.status]||'未能确认结果，请先刷新核对。')
  return r.json()
}
async function run(fn:()=>Promise<void>){
  if(busy.value)return
  busy.value=true; notice.value=''; error.value=''
  try{await fn()}catch(e){error.value=e instanceof Error?e.message:'请刷新核对操作结果'}finally{busy.value=false}
}
async function reload(){
  if(props.page==='ledger') tasks.value=await api('tasks')
  else jobs.value=await api('jobs')
}
async function load(){book.value=undefined;quote.value=undefined;book.value=await api('ledger',{material:material.value})}
async function propose(){
  await api('propose',{...job,material:material.value,id:crypto.randomUUID()})
  notice.value='申请已提交，等待另一账号复核。'; await reload()
}
async function review(j:Job,approve:boolean){
  if(!confirm((approve?'确认复核并立即过账':'确认驳回')+' '+kinds[j.kind]+' '+j.material+' · '+j.box+' / '+j.slot+' · '+j.qty+' 件？'))return
  await api(approve?'approve':'reject',{id:j.id,confirmed:true})
  await reload()
}
async function track(){
  await api('track',{material:material.value,id:crypto.randomUUID(),decision:decision.value,due:due.value})
  decision.value='';await reload()
}
async function close(t:Task){
  await api('close',{material:t.material,id:t.id,outcome:notes[t.id]});await reload()
}
async function compare(){quote.value=await api('compare',{material:material.value,...fees})}
onMounted(()=>run(reload))
</script>

<template>
<section class="bench">
  <p v-if="tenant==='sztrial'" class="hint">SZ 隔离验证仓 · 数量来自关联完整的样本，批次和箱格为验证配置。试查 SZ001。</p>
  <p v-else-if="tenant==='sim37'" class="hint">模拟业务 · 试查 MAT002。费用仅用于测算。</p>
  <p v-if="busy" role="status">正在核对数据…</p><p v-if="error" role="alert">{{error}}</p><p v-if="notice" role="status">{{notice}}</p>
  <fieldset :disabled="busy">
    <article v-if="page!=='verify'">
      <form @submit.prevent="run(browse)">
        <label>物料与立库目录<input v-model.trim="filter" maxlength="64" placeholder="物料、库位、货架、箱号或批次"></label>
        <button>查询目录</button>
        <button v-if="catalog" type="button" class="secondary" @click="catalog=undefined">收起</button>
      </form>
      <template v-if="catalog">
        <p v-if="!catalog.length">当前仓库没有匹配记录。</p>
        <p v-if="catalog.length>100">展示前 100 个分格，请缩小范围。</p>
        <div v-if="catalog.length" class="scroll"><table>
          <thead><tr><th>物料</th><th>总账 / 可用</th><th>区 / 架 / 位</th><th>排 / 列 / 层</th><th>箱 / 格</th><th>批次</th><th>格内数量</th></tr></thead>
          <tbody><tr v-for="r in catalog.slice(0,100)" :key="[r.material,r.box,r.slot].join(':')">
            <td><button class="secondary" @click="run(()=>choose(r))">{{r.material}}</button></td><td>{{r.total}} / {{r.available}}</td>
            <td>{{r.area}} / {{r.shelf}} / {{r.cell}}</td><td>{{r.row_no}} / {{r.col_no}} / {{r.level_no}}</td>
            <td>{{r.box}} / {{r.slot}}</td><td>{{r.lot}}</td><td>{{r.qty}}</td>
          </tr></tbody>
        </table></div>
      </template>
    </article>
    <form v-if="page!=='verify'" @submit.prevent="run(load)">
      <label>物料编码<input v-model.trim="material" maxlength="128" required @input="book=undefined;quote=undefined;investigation='';decision=''"></label>
      <button>查询台账</button>
    </form>
    <article v-if="book">
      <h3>{{material}} · 库存核对</h3>
      <div class="metrics"><span>总账 <b>{{book.stock.total}}</b></span><span>预占 <b>{{book.stock.reserved}}</b></span><span>冻结 <b>{{book.stock.frozen}}</b></span><span>可用 <b>{{book.available}}</b></span><span>分格差额 <b>{{book.difference}}</b></span></div>
      <p v-if="book.difference">分格与账面不一致，请先核实位置明细。</p>
      <div class="scroll"><table><thead><tr><th>库位</th><th>箱 / 格</th><th>批次</th><th>数量</th><th v-if="page==='posting'">操作</th></tr></thead>
      <tbody><tr v-for="s in book.slots" :key="s.box+':'+s.slot"><td>{{s.cell}}</td><td>{{s.box}} / {{s.slot}}</td><td>{{s.lot}}</td><td>{{s.qty}}</td>
      <td v-if="page==='posting'"><button @click="Object.assign(job,{box:s.box,slot:s.slot,lot:s.lot})">选用</button></td></tr></tbody></table></div>
      <h4>最近 50 条过账记录</h4><p v-if="!book.entries.length">暂无过账记录</p>
      <p v-for="e in book.entries" :key="e.id">{{new Date(e.posted).toLocaleString()}} · {{kinds[e.kind]}} · {{e.lot}} · {{e.box}} / {{e.slot}} {{e.dest?' → '+e.dest+' / '+e.dest_slot:''}} · 总账 {{e.before_total}} → {{e.after_total}} · {{e.creator}} / {{e.reviewer}}</p>
    </article>
    <article v-if="page==='posting' && book">
      <h3>新建作业申请</h3><form @submit.prevent="run(propose)">
        <label>作业<select v-model="job.kind"><option v-for="(v,k) in kinds" :key="k" :value="k">{{v}}</option></select></label>
        <label>料箱<input v-model.trim="job.box" required></label><label>分格<input type="number" min="1" v-model.number="job.slot" required></label>
        <label>批次<input v-model.trim="job.lot" required></label>
        <template v-if="job.kind==='MOVE'"><label>目标箱<input v-model.trim="job.dest" required></label><label>目标格<input type="number" min="1" v-model.number="job.destSlot" required></label></template>
        <label>{{job.kind==='COUNT'?'该格实盘总数':'作业数量'}}<input type="number" :min="job.kind==='COUNT'?0:1" v-model.number="job.qty" required></label>
        <button :disabled="!!book.difference">提交复核</button>
      </form>
    </article>
    <article v-if="page!=='ledger'"><h3>作业单 · 待复核优先 <button @click="run(reload)">刷新</button></h3>
      <p v-if="!jobs.length">暂无申请</p>
      <div v-for="j in jobs" :key="j.id" class="item">
        <strong>{{kinds[j.kind]}} · {{j.material}} · {{states[j.state]}}</strong>
        <p>{{j.creator}} · {{new Date(j.created).toLocaleString()}} · {{j.lot}} · {{j.box}} / {{j.slot}} {{j.kind==='MOVE'?' → '+j.dest+' / '+j.dest_slot:''}} · 原格 {{j.before_qty}} 件 · {{j.kind==='COUNT'?'实盘':'申请'}} {{j.qty}} 件</p>
        <template v-if="page==='verify' && j.state==='PENDING' && user!==j.creator"><button v-if="!j.expired" @click="run(()=>review(j,true))">批准并过账</button><span v-else>已超过 24 小时，请驳回后重新申请。</span> <button class="secondary" @click="run(()=>review(j,false))">驳回</button></template>
      </div>
    </article>
    <template v-if="page==='ledger'">
      <article v-if="book">
        <h3>异常归因与跟进计划</h3>
        <button @click="run(investigate)">联合调查并生成跟进建议</button>
        <p v-if="investigation" style="white-space:pre-wrap">{{ investigation }}</p>
        <p v-if="tenant==='sztrial'">此样本缺少完整的需求和采购快照，仅支持账实调查及复盘。</p>
        <template v-else>
        <h3>七天方案比较</h3><p>费用按元输入。估算费用 = 方案支出 + 峰值缺口 × 单件缺货代价。仅供比较，不代表实际损失。</p>
        <form @input="quote=undefined" @submit.prevent="run(compare)">
          <label>延期天数<input type="number" min="1" max="7" required v-model.number="fees.days"></label>
          <label>加急总费<input type="number" min="0" step=".01" required v-model.number="fees.expedite"></label>
          <label>调拨总费<input type="number" min="0" step=".01" required v-model.number="fees.transfer"></label>
          <label>单件缺货代价<input type="number" min="0" step=".01" required v-model.number="fees.penalty"></label>
          <button>测算</button>
        </form>
        <template v-if="quote"><p v-if="quote.unavailable.length">未纳入 {{quote.unavailable.join('、')}}</p>
          <p v-for="o in quote.options" :key="o.name">{{o.name}} · 缺 {{o.gap}} 件 · 估算 {{o.cost.toFixed(2)}} 元</p>
        </template>
        </template><h3>安排跟进</h3><form @submit.prevent="run(track)"><label>决策与检查项<input v-model.trim="decision" maxlength="500" required></label><label>复盘日期<input v-model="due" type="date" required></label><button>加入我的任务</button></form>
      </article>
      <article><h3>我的复盘任务 <button @click="run(reload)">刷新</button></h3><p v-if="!tasks.length">查询物料后可安排跟进。</p>
      <div class="item" v-for="t in tasks" :key="t.id"><b>{{t.material}} · {{t.due}} {{t.overdue?'已逾期':t.outcome?'已复盘':'待跟进'}}</b>
        <p>{{t.decision}} · 可用量 {{t.baseline}} → {{t.outcome?t.actual:t.available}} 件</p>
                <template v-if="t.outcome"><p>{{t.outcome}}</p>
          <form v-if="knowledge" @submit.prevent="run(()=>draft(t))"><label>目标知识库名称<input v-model.trim="base" required maxlength="64"></label><button>保存复盘草稿</button></form>
        </template>
        <form v-else @submit.prevent="run(()=>close(t))"><label>复盘结论<input v-model.trim="notes[t.id]" maxlength="500" required></label><button>记录并完成</button></form>
      </div></article>
    </template>
  </fieldset>
</section>
</template>
<style scoped>
.bench{color:#193451;max-width:1160px;margin:auto}.hint,[role=alert]{padding:12px;background:#fff3df;color:#854014;border-radius:8px}
fieldset{min-width:0;padding:0;border:0}article,fieldset>form{background:white;border:1px solid #d6e2eb;border-radius:12px;padding:20px;margin-bottom:16px}
form,.metrics{display:flex;flex-wrap:wrap;gap:14px;align-items:end}label{display:grid;gap:6px;font-size:14px}input,select,button{font:inherit;border:1px solid #ccd9e4;border-radius:7px;padding:9px 12px;max-width:100%;box-sizing:border-box}input[type=number]{width:130px}
button{background:#145990;color:white;cursor:pointer;font-size:14px}.secondary{background:white;color:#145990}button:disabled{opacity:.5}.metrics span{background:#f1f6fa;padding:12px;border-radius:8px;flex:1;min-width:92px}.metrics b{font-size:22px;display:block;margin-top:5px}.scroll{overflow:auto}table{width:100%;border-collapse:collapse;margin-top:12px}th,td{padding:10px;text-align:left;border-bottom:1px solid #edf1f5;white-space:nowrap}.item{padding:14px 0;border-top:1px solid #e5ebef}h3{margin-top:12px}p{line-height:1.65}
</style>
