<script setup lang="ts">
import {computed,onMounted,ref,watch} from 'vue'
type Version={title:string;rev:number;state:string;count:number}
type Config={mode:string;size:number;minimum:number;overlap:number;parent:number;threshold:number;tables:boolean;qa:boolean;semantic:boolean;paragraphs:boolean;engine?:string}
type Preview={config:Config;digest:string;chunks:{text:string;page:number;kind:string;section:string;parent:number}[]}
type Hit={source:string;text:string;similarity:number;context?:string}
const props=defineProps<{page:string;versions:Version[];call:<T>(action:string,data?:object)=>Promise<T>;refresh:()=>Promise<void>}>()
const busy=defineModel<boolean>('busy',{required:true})
const initial:Config={mode:'auto',size:800,minimum:100,overlap:80,parent:2000,threshold:.45,tables:true,qa:true,semantic:false,paragraphs:true}
const settings=ref({...initial}),templates=ref<{name:string;config:Config}[]>([])
const presets:Record<string,Config>={
  智能识别:initial,
  制度章节:{...initial,mode:'heading'},
  操作手册:{...initial,mode:'paragraph'},
  问答对:{...initial,mode:'qa'},
  语义分段:{...initial,mode:'semantic'},
  固定窗口:{...initial,mode:'fixed',size:480,minimum:0,overlap:60,paragraphs:false,tables:false,qa:false,parent:0}
}
const labels:Record<string,string>={auto:'智能识别',heading:'标题层级',paragraph:'段落',fixed:'固定长度',qa:'问答对',semantic:'语义分段'}
const title=ref(''),file=ref<File>(),preview=ref<Preview>(),notice=ref(''),error=ref(''),name=ref('')
const source=ref(-1),choice=ref('default'),left=ref(0),right=ref(1),query=ref(''),expected=ref(''),results=ref<Hit[][]>()
const selected=computed(()=>props.versions[source.value])
const options=computed(()=>[...Object.entries(presets).map(([name,config])=>({name,config})),...templates.value.filter(t=>t.name!=='@default')])
const defaultConfig=computed(()=>templates.value.find(t=>t.name==='@default')?.config||initial)
const strategies=computed(()=>props.page==='strategies')
const compare=computed(()=>props.page==='comparison')
const limit=ref(5)
const original=ref<Config>()
function apply(){
  settings.value={...(choice.value==='default'?defaultConfig.value:options.value[Number(choice.value)]?.config||initial)}
}
watch([settings,choice,title,source,file],()=>{preview.value=undefined;limit.value=5},{deep:true})
watch([left,right,query],()=>results.value=undefined)
async function run(fn:()=>Promise<void>){
  if(busy.value)return
  error.value=notice.value='';busy.value=true
  try{await fn()}catch(e){error.value=e instanceof Error?e.message:'操作未完成'}finally{busy.value=false}
}
async function read(){
  templates.value=await props.call('strategies')
  apply()
}
async function save(key:string){
  if(!key||key in presets)throw Error('请填写不与系统模板重名的模板名')
  if(templates.value.some(t=>t.name===key)&&!confirm('确认覆盖当前配置？已生成的切片不受影响。'))return
  await props.call('save-strategy',{name:key,config:settings.value})
  choice.value='default'
  await read()
  notice.value=key==='@default'?'已更新本库默认配置':'模板已保存'
}
async function inspect(){
  original.value=undefined
  if(!selected.value)return
  const data=await props.call<{config:Config}[]>('source',{title:selected.value.title,rev:selected.value.rev})
  if(!data.length)throw Error('此版本未保存解析原文。请切换至上传文件，重新上传原文件并使用相同标题。')
  original.value=data[0].config
}
function choose(e:Event){
  file.value=(e.target as HTMLInputElement).files?.[0]
  if(file.value)title.value=file.value.name.replace(/\.[^.]+$/,'')
}
async function processDoc(commit=false){
  const payload:Record<string,unknown>={config:settings.value,useDefault:choice.value==='default'}
  if(selected.value){
    Object.assign(payload,{title:selected.value.title,rev:selected.value.rev})
  }else{
    const doc=file.value
    if(!doc||doc.size>4194304||!title.value)throw Error('请选择 4 MB 内的文件并输入标题')
    const content=await new Promise<string>((resolve,reject)=>{
      const reader=new FileReader()
      reader.onload=()=>resolve(String(reader.result).split(',')[1])
      reader.onerror=()=>reject(Error('无法读取文件'))
      reader.readAsDataURL(doc)
    })
    Object.assign(payload,{title:title.value,filename:doc.name,content})
  }
  if(!commit){preview.value=await props.call('preview',payload);return}
  if(!preview.value)return
  const result=await props.call<{rev:number}>('upload',{...payload,digest:preview.value.digest})
  preview.value=undefined;source.value=-1;original.value=undefined
  notice.value='已生成《'+payload.title+'》v'+result.rev+' 草稿。发布后才参与问答。'
  await props.refresh()
}
async function test(){
  if(left.value===right.value)throw Error('请选择两个不同版本')
  results.value=await props.call('compare',{versions:[props.versions[left.value],props.versions[right.value]],query:query.value})
}
onMounted(()=>{if(!compare.value)void read().catch(e=>{error.value=e.message})})
</script>
<template>
<section class="studio">
<p v-if="error" role="alert">{{error}}</p><p role="status" v-if="notice">{{notice}}</p>
<template v-if="compare">
  <p v-if="versions.length<2">请先生成两个版本，再对比切片效果。</p>
  <template v-else>
    <p>对同一问题分别检索两个版本的启用切片，包括草稿。结果仅在此页面显示。</p>
    <div class="row">
      <label>版本 A<select v-model="left"><option v-for="(v,i) in versions" :key="i" :value="i">{{v.title}} v{{v.rev}} · {{v.count}} 片</option></select></label>
      <label>版本 B<select v-model="right"><option v-for="(v,i) in versions" :key="i" :value="i">{{v.title}} v{{v.rev}} · {{v.count}} 片</option></select></label>
    </div>
    <form class="row" @submit.prevent="run(test)">
      <input required maxlength="300" placeholder="测试问题" v-model.trim="query">
      <input placeholder="预期原文片段（可选）" v-model.trim="expected">
      <button>对比前三条</button>
    </form>
    <div class="columns"><section v-for="(hits,i) in results" :key="i">
      <b>版本 {{i?'B':'A'}} · {{hits.length}} 条结果</b>
      <p v-if="expected">{{hits.some(h=>h.text.includes(expected))?'前三条含预期原文':'前三条不含预期原文'}}</p>
      <article v-for="h in hits" :key="h.source">{{h.source}} · 词项相似度 {{h.similarity}}<p>{{h.text}}</p>
        <details v-if="h.context"><summary>父段上下文</summary>{{h.context}}</details>
      </article>
    </section></div>
  </template>
</template>
<template v-else>
  <template v-if="!strategies">
    <label>文档来源<select v-model="source" @change="run(inspect)">
      <option :value="-1">上传文件</option>
      <option v-for="(v,i) in versions" :key="i" :value="i">重新切片 · {{v.title}} v{{v.rev}}</option>
    </select></label>
    <div v-if="!selected" class="row">
      <small>发布后，有权阅读该知识库的用户可下载原文件。请先检查批注、隐藏内容和附件。</small>
        <input type="file" accept=".docx,.pdf,.txt,.md" @change="choose">
      <input v-model.trim="title" maxlength="100" placeholder="文档标题">
    </div>
    <p v-else>重切使用该版本的解析原文，不含后续手工修改。请检查新草稿的启用状态再发布。</p>
    <details v-if="original"><summary>原策略 · {{labels[original.mode]}} · {{original.size}} 字符</summary>{{original}}</details>
  </template>
  <div class="row"><label>切片策略<select v-model="choice" @change="apply">
    <option value="default">知识库默认 · {{labels[defaultConfig.mode]}}</option>
    <option v-for="(t,i) in options" :key="i" :value="String(i)">{{t.name}}</option>
    <option value="custom">自定义组合</option>
  </select></label><a v-if="!strategies" href="#/strategies">管理策略</a></div>
  <fieldset :disabled="!strategies && choice==='default'" @input="choice='custom'">
    <div class="row">
      <label>基础策略<select v-model="settings.mode"><option v-for="(v,k) in labels" :key="k" :value="k">{{v}}</option></select></label>
      <label>最大字符<input type="number" min="80" max="1000" v-model.number="settings.size"></label>
      <label>最小目标<input type="number" min="0" v-model.number="settings.minimum"></label>
      <label>重叠字符<input type="number" min="0" v-model.number="settings.overlap"></label>
      <label>父段上限（0 关闭）<input type="number" min="0" max="6000" v-model.number="settings.parent"></label>
      <label>相似度阈值<input type="number" min="0" max="1" step=".05" v-model.number="settings.threshold"></label>
    </div>
    <label><input type="checkbox" v-model="settings.paragraphs">保护段落</label>
    <label><input type="checkbox" v-model="settings.tables">独立表格</label>
    <label><input type="checkbox" v-model="settings.qa">识别问答</label>
    <label><input type="checkbox" v-model="settings.semantic">语义边界</label>
  </fieldset>
  <p>智能识别按标题、段落和启用的增强项切分。仅超长段落内使用重叠。没有本地语义模型时使用词项近似。</p>
  <div v-if="strategies" class="row">
    <input v-model.trim="name" placeholder="本库模板名称" maxlength="64">
    <button :disabled="!name||name==='@default'" @click="run(()=>save(name))">保存模板</button>
    <button @click="run(()=>save('@default'))">设为本库默认</button>
  </div>
  <template v-else>
    <button @click="run(()=>processDoc())">预览切片</button>
    <button v-if="preview" @click="run(()=>processDoc(true))">确认生成草稿</button>
    <template v-if="preview">
      <h4>{{preview.chunks.length}} 片 · {{labels[preview.config.mode]}} · 语义边界 {{preview.config.engine}}</h4>
      <article v-for="(c,i) in preview.chunks.slice(0,limit)" :key="i">
        <b>第 {{c.page}} 页 · #{{i+1}} · {{c.kind}} · {{c.text.length}} 字符 {{c.parent?' · 父段 '+c.parent:''}}</b>
        <small>{{c.section}}</small><p>{{c.text}}</p>
      </article>
      <button v-if="limit<preview.chunks.length" @click="limit+=10">查看更多</button>
    </template>
  </template>
</template>
</section>
</template>
<style scoped>
.studio{margin:16px 0;color:#213850}.row{display:flex;align-items:end;flex-wrap:wrap;gap:12px;margin:14px 0}
.row label{display:grid;gap:5px}input,select,button{font:inherit;padding:9px 12px;border:1px solid #d5dee7;border-radius:8px;max-width:100%;box-sizing:border-box}
select{max-width:min(430px,65vw)}input[type=number]{width:120px}fieldset{min-width:0;border:1px solid #e0e6ed;border-radius:12px;background:#f7fafc;padding:14px}label{font-size:14px;margin-right:12px}
button{color:white;background:#b7480b;cursor:pointer;margin-right:8px}button:disabled{opacity:.5}p{white-space:pre-wrap}small{display:block}a,[role=status]{color:#a84812}[role=alert]{color:#b42318}
article{padding:14px;border:1px solid #dee6ed;border-radius:10px;margin:12px 0;overflow-wrap:anywhere}.columns{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(340px,100%),1fr));gap:18px}
</style>
