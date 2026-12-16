<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { apiHeaders } from '../services/agent'

const props = defineProps<{ page:string }>()
const base = defineModel<string>('base', { required:true })
type Version = {title:string;rev:number;state:'live'|'draft'|'archived';author:string;created:string;count:number}
type Chunk = {page:number;text:string;enabled:boolean}
const labels = {live:'已发布',draft:'草稿',archived:'已归档'}
const roles = ref<string[]>([])
const bases = ref<{base:string;enabled:boolean;roles:string[]}[]>([])
const versions = ref<Version[]>([])
const usage = ref<{kind:string;total:number;matched:number;hits:number}[]>([])
const chunks = ref<Chunk[]>([])
const hits = ref<{text:string;source:string;similarity:number}[]>()
const selected = ref(0)
const current = computed(()=>versions.value[selected.value])
const name = ref('')
const title = ref('')
const file = ref<File>()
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
  const data=await call<{indexed:number}>('build-index')
  notice.value='已索引 '+data.indexed+' 个已发布切片'
}
async function loadChunks() {
  chunks.value=[]
  const v=current.value
  if(v) chunks.value=await call('chunks',{title:v.title,rev:v.rev})
}
async function refresh() {
  hits.value=undefined
  versions.value=[]
  selected.value=0
  chunks.value=[]
  if(props.page==='usage') { usage.value=await call('usage'); return }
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
  if(base.value && ['documents','versions','chunks'].includes(props.page)) {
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
function choose(event:Event) {
  file.value=(event.target as HTMLInputElement).files?.[0]
  if(file.value) title.value=file.value.name.replace(/\.[^.]+$/,'')
}
async function upload() {
  const doc=file.value
  if(!doc || doc.size>4194304) throw new Error('请选择 4 MB 以内的文档')
  const content=await new Promise<string>((resolve,reject)=>{
    const reader=new FileReader()
    reader.onload=()=>resolve(String(reader.result).split(',')[1] || '')
    reader.onerror=()=>reject(new Error('文件读取失败'))
    reader.readAsDataURL(doc)
  })
  await call('upload',{filename:doc.name,title:title.value,content})
  await refresh()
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
    <p v-if="busy || notice" role="status">{{ busy?'处理中…':notice }}</p>
    <fieldset :disabled="busy">
      <template v-if="page==='usage'">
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
          <form @submit.prevent="run(upload,'草稿已生成，请在切片管理核对后前往版本管理发布')">
            <input type="file" required accept=".txt,.md,.docx,.pdf" @change="choose"/>
            <input v-model.trim="title" required maxlength="100" placeholder="文档标题" /><button>上传并切片</button>
          </form>
          <a href="#/chunks">检查切片</a><a href="#/versions">发布版本</a>
        </template>
        <template v-if="page==='retrieval'">
          <p>仅检索已发布切片，展示前三条。使用 BM25 和向量混合检索。本机默认采用词项特征向量，可另配本地语义模型。</p>
          <button class="outline" @click="run(buildIndex)">构建本地向量索引</button>
          <form @submit.prevent="run(async()=>{hits=undefined;hits=await call('search',{query})})">
            <input v-model.trim="query" required maxlength="300" placeholder="输入检索问题" @input="hits=undefined" /><button>测试检索</button>
          </form>
          <p v-if="hits && !hits.length">未命中，请核对发布状态或更换关键词。</p>
          <article v-for="(hit,i) in hits" :key="i">
            <strong>{{ i+1 }}　{{ hit.source }}</strong>　稀疏相似度 {{ hit.similarity }}
            <p>{{ hit.text }}</p>
          </article>
        </template>
        <p v-else-if="!versions.length">暂无文档<a href="#/documents">上传文档</a></p>
        <template v-else-if="page==='chunks'">
          <select v-model="selected" aria-label="文档版本" @change="run(loadChunks)">
            <option v-for="(v,i) in versions" :value="i" :key="i">{{ v.title }} v{{ v.rev }} · {{ labels[v.state] }}</option>
          </select>
          <p>仅草稿可编辑，停用的切片不参与检索。</p>
          <article v-for="(c,index) in chunks" :key="index">
            第 {{ c.page }} 页 · 切片 {{ index+1 }}
            <label><input type="checkbox" v-model="c.enabled" :disabled="current?.state!=='draft'"/>启用</label>
            <textarea v-model="c.text" maxlength="1000" :readonly="current?.state!=='draft'" />
            <button v-if="current?.state==='draft'" @click="run(async()=>{await call('edit',{title:current?.title,rev:current?.rev,index,...c})},'切片已保存')">保存切片</button>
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
