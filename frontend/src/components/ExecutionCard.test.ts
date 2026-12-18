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

it('展示知识证据、分数和阶段，安全转义片段',async()=>{
  const html=await renderToString(h(ExecutionCard,{summary:{calls:1,tools:3,tokens:100,missing:0,steps:[],
    knowledge:{stages:[{label:'知识检索',detail:'BM25',ms:12,ok:true}],
      sources:[{index:1,source:'制度 p2',preview:'<script>x</script>',chars:18,sent:true,cited:true,scores:{RRF:0.03}}]}}}))
  for(const value of ['知识检索过程','12 ms','RRF 0.03','已引用','&lt;script&gt;']) expect(html).toContain(value)
})


it('区分联合核查与单独知识检索',async()=>{
  const html=await renderToString(h(ExecutionCard,{summary:{calls:1,tools:2,tokens:100,missing:0,steps:[],
    goals:[{label:'企业知识检索',capability:'knowledge',covered:true,supplemental:false}],
    knowledge:{stages:[],sources:[]}}}))
  expect(html).toContain('查看联合核查过程')
  expect(html).toContain('企业知识检索')
})


it('展示能力筛选和实际补查',async()=>{
  const html=await renderToString(h(ExecutionCard,{summary:{calls:2,tools:2,tokens:10,missing:0,steps:[],
    selection:{eligible:9,candidates:['库存','预占'],chosen:['库存'],added:['预占'],stop:'本轮计划结束'}}}))
  for(const s of ['候选能力 2 / 9','首轮选择','追加核查','本轮计划结束']) expect(html).toContain(s)
})
