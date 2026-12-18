<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref } from 'vue'
import { apiHeaders } from '../services/agent'

import StrategyStudio from './StrategyStudio.vue'
const props = defineProps<{ page:string }>()
const base = defineModel<string>('base', { required:true })
type Version = {title:string;rev:number;state:'live'|'draft'|'archived';author:string;created:string;count:number}
type Chunk = {chunkId:string;seq:number;page:number;text:string;enabled:boolean;section?:string;parent?:number;kind?:string}
const labels = {live:'已发布',draft:'草稿',archived:'已归档'}
const roles = ref<string[]>([])
const bases = ref<{base:string;enabled:boolean;roles:string[]}[]>([])
const versions = ref<Version[]>([])
const issues=ref<{id:string,question:string,created:string}[]>([])
async function resolveIssue(id:string){
  try {
    await call('resolve',{id})
    issues.value=await call('issues')
  } catch {error.value='处理失败，请刷新后重试'}
}
const usage = ref<{kind:string;total:number;matched:number;hits:number}[]>([])
const chunks = ref<Chunk[]>([])
const chunkPage=ref(1)
const visibleChunks=computed(()=>chunks.value.slice((chunkPage.value-1)*20,chunkPage.value*20))
const hits = ref<{text:string;source:string;similarity:number;bm25?:number;cosine?:number;rerank?:number;warning?:string;context?:string}[]>()
type Coverage={legacy?:boolean;provider:string;total:number;indexed:number;live:number;ready:number;extension:string;embedding:string;reranker:string}
const coverage=ref<Coverage>()
const stopping=ref(false),building=ref(false)
onUnmounted(()=>{stopping.value=true})
async function stats(){coverage.value=await call<Coverage>('vector-status')}
const selected = ref(0)
const current = computed(()=>versions.value[selected.value])
const name = ref('')
const query = ref('')
const busy = ref(false)
const error = ref('')
const notice = ref('')

async function call<T>(action:string, data:object={}):Promise<T> {
  const response = await fetch('/api/agent/kb',{method:'POST',headers:apiHeaders(),
    body:JSON.stringify({message:action,conversationId:'knowledge',action,payload:{base:base.value,...data}})})
  if (!response.ok) {
    const result = await response.json().catch(()=>null)
    throw new Error(response.status===403 ? '没有知识管理权限' : result?.detail || '知识服务不可用')
  }
  return response.json()
}
async function run(work:()=>Promise<void>, success='') {
  busy.value=true
  error.value=notice.value=''
  try { await work(); if(success) notice.value=success }
  catch(e) { error.value=e instanceof Error ? e.message : '操作失败' }
  finally { busy.value=false }
}
async function buildIndex() {
  const target=coverage.value?.provider==='online'?'线上服务':'本地服务'
  if(!confirm('将当前库缺少向量的切片正文发送到'+target+' '+(coverage.value?.embedding||'')+(coverage.value?.provider==='online'?'，仅发送已发布且启用的切片。':'，包含草稿和归档版本。')+'确认继续？'))return
  stopping.value=false;building.value=true
  let count=0
  try{
    do{
      const data=await call<{indexed:number;more?:boolean}>('build-index')
      count+=data.indexed
      if(coverage.value) {
        coverage.value.indexed+=data.indexed
        if(coverage.value.provider==='online')coverage.value.ready+=data.indexed
      }
      if(!data.more||!data.indexed)break
    }while(!stopping.value)
    await stats()
    notice.value=(stopping.value?'已暂停':'本轮完成')+'，新增 '+count+' 条语义向量。'
  }finally{building.value=false}
}
async function loadChunks() {
  chunkPage.value=1
  chunks.value=[]
  const v=current.value
  if(v) chunks.value=await call('chunks',{title:v.title,rev:v.rev})
}
async function refresh() {
  hits.value=undefined
  versions.value=[]
  selected.value=0
  chunks.value=[]
  if(props.page==='usage') { usage.value=await call('usage'); issues.value=await call('issues'); return }
  if(props.page==='bases') {
    const [list, grants] = await Promise.all([
      call<typeof bases.value>('bases'), call<string[]>('roles')
    ])
    bases.value=list
    roles.value=grants
  } else {
    bases.value=await call('bases')
  }
  if(!bases.value.some(b=>b.base===base.value)) base.value=bases.value[0]?.base || ''
  coverage.value=undefined
  if(base.value && props.page==='vectors')await stats()
  if(base.value && ['documents','versions','chunks','comparison'].includes(props.page)) {
    versions.value=await call('versions')
    if(props.page==='chunks') await loadChunks()
  }
}
function change(action:string,data:object) {
  void run(async()=>{
    await call(action,data)
    if(action==='create') { base.value=name.value; name.value='' }
    await refresh()
  },'已保存')
}
function release(v:Version) {
  const action=v.state==='live'?'withdraw':'publish'
  if(confirm((action==='withdraw'?'撤回':'设为唯一发布版本')+'《'+v.title+'》 v'+v.rev+'？'))
    change(action,{title:v.title,rev:v.rev})
}
onMounted(()=>run(refresh))
</script>

<template>
  <section class="center">
    <p v-if="error" role="alert">{{ error }}</p>
    <p v-if="busy || notice" role="status">{{ building?'正在补齐语义向量…':busy?'处理中…':notice }}</p>
    <button v-if="building" :disabled="stopping" @click="stopping=true">{{stopping?'等待本批完成':'暂停回填'}}</button>
    <fieldset :disabled="busy">
      <template v-if="page==='usage'">
        <h3>用户反馈 · 待解决问题</h3>
        <p v-if="!issues.length">暂无待处理问题</p>
        <article v-for="issue in issues" :key="issue.id">
          {{new Date(issue.created).toLocaleString()}} · {{issue.question}}
          <button @click="resolveIssue(issue.id)">标记已解决</button>
        </article>
        <h3>当前仓库 · 累计检索</h3>
        <p v-if="!usage.length">暂无检索记录</p>
        <article v-for="u in usage" :key="u.kind">
          <h3>{{ u.kind==='test'?'检索测试':'知识问答' }}</h3>
          <strong>{{ u.total }} 次</strong>　命中 {{ u.matched }} 次　未命中 {{ u.total-u.matched }} 次　返回 {{ u.hits }} 片
          <progress :value="u.matched" :max="u.total" /> 命中率 {{ (100*u.matched/u.total).toFixed(1) }}%
        </article>
      </template>
      <template v-else-if="page==='bases'">
        <form @submit.prevent="change('create',{base:name})">
          <input v-model.trim="name" maxlength="64" required placeholder="新知识库名称" /><button>创建知识库</button>
        </form>
        <p>不勾选角色时，当前仓有库存读取权限的用户均可检索。勾选后仅所选角色和知识管理员可检索。</p>
        <article v-for="b in bases" :key="b.base">
          <strong>{{ b.base }}</strong>　{{ b.enabled?'启用中':'已停用' }}
          <a href="#/documents" @click="base=b.base">管理文档</a>
          <button class="outline" @click="change('toggle',{base:b.base,enabled:!b.enabled})">{{ b.enabled?'停用':'启用' }}</button>
          <details><summary>检索授权 · {{ b.roles.length ? b.roles.join('、') : '仓内公开' }}</summary>
            <label v-for="role in roles" :key="role"><input type="checkbox" v-model="b.roles" :value="role"/>{{ role }}</label>
            <button @click="change('acl',{base:b.base,roles:b.roles})">保存授权</button>
          </details>
        </article>
      </template>
      <p v-else-if="!bases.length">暂无知识库，请先<a href="#/bases">创建知识库</a></p>
      <template v-else>
        <label>知识库　<select v-model="base" @change="run(refresh)">
          <option v-for="b in bases" :key="b.base" :value="b.base">{{ b.base }}{{ b.enabled?'':'（已停用）' }}</option>
        </select></label>
        <template v-if="page==='documents'">
          <p>支持 PDF、DOCX、UTF-8 TXT / MD，最大 4 MB。相同标题生成新草稿，发布前不参与问答。</p>
          <a href="#/chunks">检查切片</a><a href="#/versions">发布版本</a>
        </template>
        <StrategyStudio v-if="['documents','strategies','comparison'].includes(page)" :key="base" :page="page" :versions="versions" :refresh="refresh" :call="call" v-model:busy="busy"/>
        <template v-if="page==='strategies'||page==='comparison'"></template>
        <template v-else-if="page==='vectors'">
          <article v-if="coverage && !coverage.legacy">
            <strong>{{coverage.provider==='online'?'线上模型':coverage.provider==='local'?'本地模型':'兼容模式'}} · pgvector {{coverage.extension}} · HNSW · 1024 维</strong>
            <p v-if="coverage.provider==='online'">线上模式会向已配置的服务发送检索问题，手动补齐时仅发送已发布且启用的切片正文。</p>
            <p>向量模型　{{coverage.embedding||'未配置，当前仅用 BM25'}}　　精排模型　{{coverage.reranker||'未配置'}}</p>
            <p>全版本向量 {{coverage.indexed}} / {{coverage.total}}　　已发布启用切片向量 {{coverage.ready}} / {{coverage.live}}</p>
            <progress :value="coverage.provider==='online'?coverage.ready:coverage.indexed" :max="(coverage.provider==='online'?coverage.live:coverage.total)||1"></progress>
            <p v-if="!coverage.embedding">请在 backend/.env 配置向量模型并重启 Agent。仅已发布且启用的切片参与正式检索。</p>
            <button :disabled="!coverage.embedding||(coverage.provider==='online'?coverage.ready>=coverage.live:coverage.indexed>=coverage.total)" @click="run(buildIndex)">补齐历史向量</button>
            <button class="outline" @click="run(stats)">刷新进度</button>
          </article>
          <button v-if="coverage?.legacy" class="outline" @click="run(buildIndex)">构建本地向量索引</button>
        </template>
        <template v-else-if="page==='retrieval'">
          <form @submit.prevent="run(async()=>{hits=undefined;hits=await call('search',{query})})">
            <input v-model.trim="query" required maxlength="300" placeholder="输入检索问题" @input="hits=undefined" /><button>测试检索</button>
          </form>
          <p v-if="hits && !hits.length">未命中，请核对发布状态或更换关键词。</p>
          <article v-for="(hit,i) in hits" :key="i">
            <strong>{{ i+1 }}　{{ hit.source }}</strong>
            <p v-if="hit.warning" role="alert">{{hit.warning}}</p>
            <p v-if="hit.bm25!=null || hit.cosine!=null">BM25 {{hit.bm25?.toFixed(3)??'—'}}　余弦 {{hit.cosine??'—'}}　RRF {{hit.similarity}}　精排 {{hit.rerank?.toFixed(4)??'—'}}</p>
            <details v-if="hit.context && hit.context!==hit.text"><summary>父段上下文</summary>{{hit.context}}</details>
            <p>{{ hit.text }}</p>
          </article>
        </template>
        <p v-else-if="!versions.length">暂无文档<a href="#/documents">上传文档</a></p>
        <template v-else-if="page==='chunks'">
          <select v-model="selected" aria-label="文档版本" @change="run(loadChunks)">
            <option v-for="(v,i) in versions" :value="i" :key="i">{{ v.title }} v{{ v.rev }} · {{ labels[v.state] }}</option>
          </select>
          <p>仅草稿可编辑，停用的切片不参与检索。</p>
          <p>共 {{chunks.length}} 片　<button class="outline" :disabled="chunkPage===1" @click="chunkPage--">上一页</button>
            第 {{chunkPage}} 页　<button class="outline" :disabled="chunkPage*20>=chunks.length" @click="chunkPage++">下一页</button></p>
          <article v-for="c in visibleChunks" :key="c.chunkId">
            原文第 {{ c.page }} 页 · 切片 {{ c.seq }} · ID {{c.chunkId}} <span v-if="c.kind">{{c.kind}} {{c.section}} {{c.parent?' · 父段 '+c.parent:''}}</span>
            <label><input type="checkbox" v-model="c.enabled" :disabled="current?.state!=='draft'"/>启用</label>
            <textarea v-model="c.text" maxlength="1000" :readonly="current?.state!=='draft'" />
            <button v-if="current?.state==='draft'" @click="run(async()=>{await call('edit',{title:current?.title,rev:current?.rev,index:c.seq-1,...c})},'切片已保存')">保存切片</button>
          </article>
        </template>
        <template v-else>
          <article v-for="(v,i) in versions" :key="i">
            <strong>{{ v.title }} · v{{ v.rev }}</strong>　{{ labels[v.state] }}　{{ v.count }} 片
            <p>{{ v.author }}　{{ v.created }}</p>
            <button v-if="page==='versions'" @click="release(v)">{{ v.state==='live'?'撤回':v.state==='draft'?'发布':'恢复此版本' }}</button>
          </article>
        </template>
      </template>
    </fieldset>
  </section>
</template>

<style scoped>
.center{padding:24px;background:white;color:#31445d;border-radius:12px;line-height:1.7;overflow-wrap:anywhere}
fieldset{border:0;min-width:0;padding:0}
form,article{margin:16px 0}
form{display:flex;flex-wrap:wrap;gap:12px}
article{border:1px solid #e5e9ee;border-radius:10px;padding:18px}
strong{color:#142336}p{white-space:pre-wrap;color:#58687c}
input,select,textarea,button{border:1px solid #d6dfe8;padding:10px 12px;border-radius:8px;font:inherit;max-width:100%;box-sizing:border-box}
input{flex:1}select,label,a,button{margin-right:12px}a,label{margin-left:12px}
textarea{display:block;width:100%;min-height:160px;margin:12px 0}
button{background:#be4906;border-color:#be4906;color:white;cursor:pointer}
.outline{background:white;color:#a84812}a,[role=status]{color:#a84812}
[role=alert]{color:#b42318}progress{display:block;margin-top:12px;accent-color:#e76720}
</style>
