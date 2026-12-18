import {it,expect} from 'vitest'
import {createSSRApp} from 'vue'
import {renderToString} from 'vue/server-renderer'
import KnowledgeReply from './KnowledgeReply.vue'

it('岗位澄清提供追问和反馈提示',async()=>{
  const html=await renderToString(createSSRApp(KnowledgeReply,{answer:{status:'NEED_CLARIFICATION',
    body:'请确认岗位',followup:'管库岗的操作流程是什么？'},text:'',question:'库管员操作流程',disabled:false}))
  expect(html).toContain('请确认岗位')
  expect(html).toContain('管库岗的操作流程')
  expect(html).toContain('知识管理员')
})
