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
