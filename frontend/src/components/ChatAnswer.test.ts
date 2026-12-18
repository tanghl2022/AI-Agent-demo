import {it,expect} from 'vitest'
import {createSSRApp} from 'vue'
import {renderToString} from 'vue/server-renderer'
import ChatAnswer from './ChatAnswer.vue'
import ChatTools from './ChatTools.vue'

it('渲染表格和引用，原文折叠且不解析为 HTML',async()=>{
  const text='**库存** [1]\n\n|物料|可用|\n|---|---|\n|MAT002|5|\n\n参考资料\n[1] 制度 v2 p1 §1\n<img src=x>'
  const html=await renderToString(createSSRApp(ChatAnswer,{text}))
  expect(html).toContain('<strong>库存</strong>')
  expect(html).toContain('<td>MAT002</td>')
  expect(html).toContain('<details')
  expect(html).toContain('[1] 制度 v2 p1 §1')
  expect(html).not.toContain('<img')
})
it('模型输出不能插入脚本、链接和远程图片',async()=>{
  const text='<script>alert(1)</script> ![x](https://example.org) [x](https://example.org)'
  const html=await renderToString(createSSRApp(ChatAnswer,{text}))
  expect(html).not.toMatch(/<script|<img|<a /)
})
it.each([true,false])('消息操作按角色显示并保护草稿 %s',async user=>{
  const html=await renderToString(createSSRApp(ChatTools,{user,canRetry:true,busy:false,draft:true,feedback:''}))
  expect(html).toContain('aria-label="复制"')
  expect(html).toContain(user?'重新编辑':'重新生成')
  expect(html).not.toContain(user?'重新生成':'重新编辑')
  expect(html).toContain('disabled')
})


it('按版本展示引用，历史原件缺失时保留片段且不重复展示旧文本',async()=>{
  const citation={index:1,seq:1,page:2,section:'复核',chunkId:'7',text:'<script>原文</script>',context:'上下文'}
  const doc={base:'制度',title:'缺货',rev:2,filename:'缺货.pdf',citations:[citation,{...citation,index:3}]}
  const html=await renderToString(createSSRApp(ChatAnswer,{text:'核对[1]\n\n参考资料\n[1] 旧引用',
    documents:[doc,{...doc,rev:1,filename:'',citations:[{...citation,index:2}]}]}))
  for(const label of ['2 份文档','缺货.pdf','第 2 页','[3]','无可用原件','&lt;script&gt;']) expect(html).toContain(label)
  expect(html).not.toContain('旧引用')
  expect(html.match(/下载原文件/g)).toHaveLength(1)
})


it.each([true,false])('旧消息按文档归并并区分候选，禁止通过文本下载 %s',async candidate=>{
  const text=(candidate?'以下为检索原文。':'按制度执行[1][2]')+
    '\n\n参考资料\n[1] 模拟立库规程 / 模拟缺货复核 v1 p1 §1\n复核数量\n[2] 模拟立库规程 / 模拟缺货复核 v1 p2 §3\n复核预占'
  const html=await renderToString(createSSRApp(ChatAnswer,{text}))
  expect(html).toContain((candidate?'检索候选':'参考资料')+' · 1 份文档')
  expect(html).toContain('模拟缺货复核')
  expect(html).toContain('复核预占')
  expect(html).not.toContain('下载原文件')
  expect(html).not.toContain('查看出处与原文')
})
