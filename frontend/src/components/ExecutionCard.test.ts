import {it,expect} from 'vitest'
import {renderToString} from 'vue/server-renderer'
import {h} from 'vue'
import ExecutionCard from './ExecutionCard.vue'
it('显示证据状态并转义标签',async()=>{
  const html=await renderToString(h(ExecutionCard,{summary:{calls:2,tools:8,tokens:100,missing:0,
    steps:[{label:'<b>影响</b>',status:'INSUFFICIENT_EVIDENCE'}]}}))
  expect(html).toContain('证据不足')
  expect(html).toContain('&lt;b&gt;')
})

it('部分目标无证据时展示覆盖与补查',async()=>{
  const html=await renderToString(h(ExecutionCard,{summary:{calls:1,tools:2,tokens:100,missing:0,steps:[],
    goals:[{label:'库存',capability:'stock',covered:false,supplemental:true},
           {label:'库位',capability:'locations',covered:true,supplemental:false}]}}))
  expect(html).toContain('目标完成 1/2')
  expect(html).toContain('补查')
})

it('显示 MCP 实际调用耗时与部分失败',async()=>{
  const html=await renderToString(h(ExecutionCard,{summary:{calls:1,tools:1,tokens:100,missing:0,steps:[],
    mcp:[{name:'wms_overview',ms:128,ok:false}]}}))
  expect(html).toContain('wms_overview')
  expect(html).toContain('未完整返回 · 128 ms')
})
