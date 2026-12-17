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
