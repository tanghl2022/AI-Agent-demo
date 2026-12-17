<script setup lang="ts">
import { ref, onMounted, computed } from 'vue'
import { apiHeaders } from '../services/agent'
import LegacyOpsPanel from './LegacyOpsPanel.vue'
import ActivityGroups from './ActivityGroups.vue'
import {events,phases,stamp,windowMs,ranges,tokenText,type Report} from './activity'

const tabs=['运行概览','AI 调用记录','模型消耗统计','MCP 工具监控']
const tab=ref(0), range=ref(2), page=ref(1), opened=ref('')
const from=ref(stamp(Date.now()-3600000).slice(0,16).replace(' ','T'))
const to=ref(stamp(Date.now()).slice(0,16).replace(' ','T'))
const filters=ref({path:'',user:'',model:'',intent:'',trace:'',called:'',success:''})
const legacy=ref(false)
const data=ref<Report>(), error=ref(''), loading=ref(false)
const peak=computed(()=>Math.max(1,...(data.value?.trend.map(r=>r.total)??[])))
const money=(n:number|null)=>n===null?'—':Number(n.toFixed(8))
let query=new URLSearchParams()
async function refresh(target?:number){
  const next=target??1
  if(loading.value)return
  error.value=''
  opened.value=''
  if(target===undefined){
    const [start,end]=windowMs(range.value,from.value,to.value)
    if(!(end>start && end-start<=31*86400000)){
      error.value='请填写有效起止时间，跨度不超过 31 天'
      data.value=undefined
      return
    }
    query=new URLSearchParams({start:String(start),end:String(end)})
    for(const [key,value] of Object.entries(filters.value)) if(value.trim())query.set(key,value.trim())
  }
  query.set('page',String(next))
  legacy.value=false
  loading.value=true
  try{
    const response=await fetch('/api/ops/activity?'+query,{headers:apiHeaders(),cache:'no-store'})
    legacy.value=response.status===404
    if(!response.ok)throw Error(response.status===404?'当前 Agent 未提供 V62 监控接口，请核对后端版本。':'查询失败，请检查监控权限和服务状态。')
    data.value=await response.json()
    page.value=next
  }catch(e){
    data.value=undefined
    error.value=e instanceof Error?e.message:'监控不可用'
  }finally{loading.value=false}
}
onMounted(()=>refresh())
</script>

<template>
<section class="ops">
  <nav v-if="!legacy"><button v-for="(label,i) in tabs" :key="label" :class="{active:tab===i}" @click="tab=i">{{label}}</button></nav>
  <form v-show="!legacy" @submit.prevent="refresh()">
    <select v-model="range" aria-label="北京时间范围"><option v-for="(r,i) in ranges" :key="r" :value="i">{{r}}</option></select>
    <template v-if="range===6"><input v-model="from" type="datetime-local" aria-label="开始时间">至<input v-model="to" type="datetime-local" aria-label="结束时间"></template>
    <input v-model="filters.path" placeholder="接口路径">
    <input v-model="filters.user" placeholder="账号">
    <input v-model="filters.model" placeholder="模型全名">
    <input v-model="filters.intent" placeholder="意图编码">
    <input v-model="filters.trace" placeholder="请求编号">
    <select v-model="filters.called" aria-label="模型调用"><option value="">全部请求</option><option value="true">已调用模型</option><option value="false">未调用模型</option></select>
    <select v-model="filters.success" aria-label="状态"><option value="">全部状态</option><option value="true">成功</option><option value="false">失败</option></select>
    <button class="primary" :disabled="loading">{{loading?'查询中…':'查询 / 刷新'}}</button>
  </form>
  <p v-if="error" role="alert">{{error}}</p>
  <button v-if="legacy" @click="refresh()">重新检测 V62</button>
  <LegacyOpsPanel v-if="legacy"/>
  <template v-if="data">
    <small>当前仓库 · 北京时间 {{stamp(Number(query.get('start'))).slice(0,19)}} 至 {{stamp(Number(query.get('end'))).slice(0,19)}} · 仅统计 AI 相关请求，模型筛选保留命中请求的全部调用</small>
    <p v-if="data.storage!=='postgres'" role="alert">{{data.storage==='memory'?'历史库不可用，仅显示本进程最近 500 条请求中的匹配记录，重启后清空。请检查 V62 运行库脚本。':'部分记录仅保存在内存中，历史可能不完整。'}}</p>
    <p v-if="data.truncated" role="alert">当前时段超过 10,000 条，筛选和统计限最近 10,000 条，请缩短时段。</p>
    <div class="cards">
      <div>AI 请求<strong>{{data.count}}</strong></div>
      <div>模型调用<strong>{{data.calls}}</strong></div>
      <div>已知 Token<strong>{{data.calls===data.missing && data.calls?'未知':data.total.toLocaleString()}}</strong></div>
      <div>平均耗时<strong>{{data.avg??'—'}} ms</strong></div>
      <div>失败请求<strong>{{data.failed}}</strong></div>
      <div>已估费用<strong>{{money(data.cost)}}</strong></div>
    </div>
    <small>已知输入 {{data.input}} · 已知输出 {{data.output}} · 缺少用量 {{data.missing}} 次 · {{data.unpriced}} 条请求未计费估算 · 费用单位按配置单价</small>
    <template v-if="tab===0">
      <p v-if="data.count">平均每请求 {{(data.calls/data.count).toFixed(2)}} 次模型调用 · 平均已知 Token {{(data.total/data.count).toFixed(1)}} · 请求成功率 {{(100-100*data.failed/data.count).toFixed(1)}}% · P50 / P95 / P99 为 {{data.p50}} / {{data.p95}} / {{data.p99}} ms</p>
      <h3>Token 趋势 <small>仅显示有请求的时段</small></h3>
      <div class="trend">
        <div v-for="r in data.trend" :key="r.name"><span>{{r.name}}</span><div><i :style="{width:100*r.total/peak+'%'}"></i></div><span>{{tokenText(r)}} · {{r.calls}} 次模型调用</span></div>
      </div>
      <ActivityGroups title="请求接口" :rows="data.interfaces"/>
    </template>
    <template v-if="tab===1">
      <div class="scroll">
        <table>
          <thead><tr><th>请求时间 / 账号</th><th>接口 / 意图</th><th>状态</th><th>模型 / MCP 次数</th><th>输入 / 输出</th><th>Token 合计</th><th>首答 / 总耗时 ms</th><th>估算费用</th><th>调用链</th></tr></thead>
          <tbody v-for="r in data.recent" :key="r.trace">
            <tr><td>{{stamp(r.start)}}<br>{{r.user}}</td><td>{{r.path}}<br>{{r.intent||'—'}}</td>
              <td>{{r.ok?'成功':'失败'}} · {{r.status}}</td><td>{{r.calls}} / {{r.tools.filter(t=>t.server).length}}</td>
              <td>{{r.calls>r.missing?r.input+' / '+r.output:'—'}}</td><td><b>{{tokenText(r)}}</b></td>
              <td>{{r.first??'—'}} / {{r.ms}}</td><td>{{money(r.cost)}}</td>
              <td><button @click="opened=opened===r.trace?'':r.trace">{{opened===r.trace?'收起':'详情'}}</button></td></tr>
            <tr v-if="opened===r.trace"><td colspan="9" class="detail">
              <b>请求编号 {{r.trace}}</b>　结束 {{stamp(r.start+r.ms)}}
              <table><thead><tr><th>阶段 / 服务</th><th>模型 / 工具</th><th>开始 → 结束</th><th>并行时间线</th><th>耗时</th><th>输入 / 输出</th><th>Token</th><th>状态</th></tr></thead>
                <tbody><tr v-for="(e,i) in events(r)" :key="i">
                  <td>{{'phase' in e?phases[e.phase]||e.phase:e.server}}</td><td>{{e.name}}</td>
                  <td>{{stamp(e.start).slice(11)}} → {{stamp(e.start+e.ms).slice(11)}}</td>
                  <td><div class="line"><i :style="{marginLeft:100*Math.max(0,e.start-r.start)/Math.max(1,r.ms)+'%',width:100*e.ms/Math.max(1,r.ms)+'%'}"></i></div></td>
                  <td>{{e.ms}} ms</td><td>{{'calls' in e&&!e.missing?e.input+' / '+e.output:'—'}}</td>
                  <td>{{'calls' in e?tokenText(e):'—'}}</td><td>{{e.ok?'成功':'失败'}}</td>
                </tr></tbody>
              </table>
              <p v-if="!events(r).length">没有模型或 MCP 调用</p>
            </td></tr>
          </tbody>
        </table>
      </div>
      <p v-if="!data.count">当前条件下没有 AI 请求</p>
      <p>首答为服务端首次发送答案的时间，整段返回时按整段计算。未采集显示 —。</p>
      <button :disabled="loading||page===1" @click="refresh(page-1)">上一页</button>　{{page}} / {{Math.max(1,Math.ceil(data.count/20))}}　<button :disabled="loading||page*20>=data.count" @click="refresh(page+1)">下一页</button>
    </template>
    <template v-if="tab===2">
      <ActivityGroups title="请求接口" :rows="data.interfaces"/>
      <ActivityGroups title="模型" :rows="data.models"/>
      <ActivityGroups title="调用阶段" :rows="data.phases" phase/>
    </template>
    <ActivityGroups v-if="tab===3" title="MCP 服务 / 工具（含重试）" :rows="data.mcp" tools/>
  </template>
</section>
</template>

<style scoped>
.ops{min-width:0;max-width:100%;overflow:auto;background:white;border-radius:12px;padding:20px;color:#20334b;font-size:14px;font-variant-numeric:tabular-nums}
nav,form{display:flex;flex-wrap:wrap;gap:8px;margin-bottom:16px}
nav{border-bottom:1px solid #e7eaf0}
.ops button,.ops input,.ops select{border:1px solid #dce2e9;padding:8px 12px;border-radius:7px;background:white;color:inherit;font:inherit;width:auto;min-height:34px}
.ops input:not([type]){width:132px}
.ops button{cursor:pointer}
.ops button:disabled{opacity:.5;cursor:default}
.ops nav button{border:none;border-radius:0;padding:12px 16px}
.ops .active{border-bottom:3px solid #fa7828;color:#bd4b09;font-weight:bold}
.ops .primary{background:#1b507e;color:white}
.cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(135px,1fr));gap:10px;margin:16px 0}
.cards div{background:#f3f7fb;border-radius:10px;padding:16px;color:#4b6176}
strong{display:block;color:#153958;font-size:22px;margin-top:8px}
small{font-size:13px;color:#627589;font-weight:400}
[role=alert]{background:#fff4df;color:#904610;padding:10px}
.ops :deep(.scroll){overflow:auto;max-width:100%;margin:14px 0}
.ops :deep(table){border-collapse:collapse;width:100%;white-space:nowrap;font-size:13px}
.ops :deep(th),.ops :deep(td){text-align:left;padding:12px 10px;border-bottom:1px solid #e9edf3}
.ops :deep(th),.detail{background:#f6f8fb}
.trend{max-height:250px;overflow:auto}
.trend>div{display:grid;grid-template-columns:144px minmax(40px,1fr) 200px;align-items:center;gap:16px;margin:10px 0}
.line,.trend>div>div{background:#edf1f6;overflow:hidden;border-radius:5px}
.line{width:140px}
i{display:block;height:9px;background:#3079aa;border-radius:5px}
.line i{min-width:2px;background:#ee813e}
</style>
