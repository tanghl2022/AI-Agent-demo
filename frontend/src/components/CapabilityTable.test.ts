import {expect, it} from 'vitest'
import {h} from 'vue'
import {renderToString} from 'vue/server-renderer'
import CapabilityTable from './CapabilityTable.vue'

it('区分同名工具来源、发现及规划准入，远端描述仅渲染为文本', async () => {
  const item = {name:'read', permission:'inventory:read', risk:'READ', available:true}
  const html = await renderToString(h(CapabilityTable, {tools:[
    {...item, server:'WMS', plannable:true, inputSchema:{type:'object'}},
    {...item, server:'VCS', managed:false, description:'<script>bad</script>'},
    {...item, name:'offline', available:null}
  ]}))
  for (const word of ['WMS','VCS','未审批','动态规划','连接失败','object','&lt;script&gt;']) {
    expect(html).toContain(word)
  }
})
