<script setup lang="ts">
import {ref,nextTick,computed} from 'vue'
import type {ReferenceDocument} from '../types/agent'
import {readReference} from '../services/reference'
defineProps<{documents:ReferenceDocument[];candidates?:boolean}>()
type Citation=ReferenceDocument['citations'][number]
const pages=ref<string[]>([]),page=ref(1),title=ref(''),needle=ref('')
const modal=ref<HTMLDialogElement>(),highlight=ref<HTMLElement>()
const busy=ref(false),error=ref('')
const current=computed(()=>pages.value[page.value-1]||'')
const offset=computed(()=>needle.value ? current.value.indexOf(needle.value) : -1)
async function openFile(doc:ReferenceDocument,c:Citation,mode:'preview'|'download'){
  if(busy.value) return
  busy.value=true
  error.value=''
  try{
    const result=await readReference(doc,c.seq,mode)
    if(mode==='download') return
    pages.value=result
    title.value=doc.filename
    page.value=Math.min(Math.max(c.page,1),result.length)
    needle.value=c.text
    await nextTick()
    modal.value?.showModal()
    highlight.value?.scrollIntoView({block:'center'})
  }catch{error.value='无法读取原件，请确认文档仍已发布且当前账号有权访问。'}
  finally{busy.value=false}
}
</script>
<template>
  <section class="references">
    <strong>{{candidates?'检索候选':'参考资料'}} · {{documents.length}} 份文档</strong>
    <article v-for="doc in documents" :key="JSON.stringify([doc.base,doc.title,doc.rev])">
      <header>{{doc.filename || doc.title}} <small>V{{doc.rev}}</small></header>
      <div class="meta">{{doc.base}}<template v-if="doc.filename && doc.filename!==doc.title"> · {{doc.title}}</template></div>
      <div class="actions" v-if="doc.filename && doc.citations[0]">
        <button :disabled="busy" @click="openFile(doc,doc.citations[0],'preview')">预览原文</button>
        <button :disabled="busy" @click="openFile(doc,doc.citations[0],'download')">下载原文件</button>
      </div>
      <small v-else>此版本无可用原件，可展开查看片段。</small>
      <details v-for="c in doc.citations" :key="c.index">
        <summary>[{{c.index}}] {{c.section || (candidates?'候选片段':'引用片段')}}<template v-if="doc.filename.toLowerCase().endsWith('.pdf')"> · 第 {{c.page}} 页</template> · §{{c.seq}}</summary>
        <p>{{c.text}}</p>
        <details v-if="c.context!==c.text"><summary>查看上下文</summary><p>{{c.context}}</p></details>
        <button v-if="doc.filename" :disabled="busy" @click="openFile(doc,c,'preview')">定位到原文</button>
      </details>
    </article>
    <span role="status">{{busy?'正在读取原件…':error}}</span>
    <dialog ref="modal" aria-label="原文预览" @close="pages=[]">
      <header>{{title}} · 文本预览<button @click="modal?.close()">关闭</button></header>
      <div v-if="pages.length>1" class="actions">
        <button :disabled="page<=1" @click="page--">上一页</button>{{page}} / {{pages.length}}
        <button :disabled="page>=pages.length" @click="page++">下一页</button>
      </div>
      <p v-if="offset>=0">{{current.slice(0,offset)}}<mark ref="highlight">{{needle}}</mark>{{current.slice(offset+needle.length)}}</p>
      <p v-else>{{current || '本页无可提取文本'}}</p>
    </dialog>
  </section>
</template>
<style scoped>
.references{margin-top:1rem;border-top:1px solid #d8e1ec;padding-top:.8rem;white-space:normal;font-size:.92rem}
article{margin-top:.6rem;padding:.8rem;border:1px solid #d8e1ec;background:#fff;border-radius:10px}
header{font-weight:650;color:#183858;overflow-wrap:anywhere}
small,.meta{color:#56687f;font-size:.84rem}
.actions{display:flex;align-items:center;gap:.6rem;flex-wrap:wrap;margin:.5rem 0}
button{cursor:pointer;color:#195397;background:#edf5ff;border:1px solid #c9def6;border-radius:6px;padding:.28rem .55rem}
button:disabled{opacity:.55;cursor:default}
summary{cursor:pointer;color:#1c5592;padding:.3rem 0}
p{white-space:pre-wrap;overflow-wrap:anywhere;line-height:1.7}
dialog{width:min(760px,85vw);max-height:78vh;border:none;border-radius:14px;color:#172740}
dialog::backdrop{background:#0c1d3766}
dialog header{position:sticky;top:0;background:white;display:flex;justify-content:space-between;gap:.5rem;padding:.5rem 0}
</style>
