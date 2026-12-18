<template>
  <WorkspaceShell :lab="isLab" :loading="loading" @reset="resetWorkspace" @signed-in="restoreHistory" v-slot="{page,profile,codes}">
    <HealthPanel v-if="['home','report','alerts','slow','supply'].includes(page)"
      :key="conversationId" :page="page" :codes="codes" :conversation-id="conversationId"
      :disabled="loading || !!input.trim() || !codes.includes('chat')" @ask="askHealth" />
    <WarehouseViews v-if="viewCodes.includes(page)" :key="conversationId+page" :page="page" :warehouse="profile.warehouse" :codes="codes" :user="profile.user" />
    <DocumentBrowser :tenant="profile.tenant" :user="profile.user" :can-create="codes.includes('posting')" v-if="documentKinds.includes(page)" :key="conversationId+page" :kind="page" :warehouse="profile.warehouse" />
    <Workbench v-if="['ledger','posting','verify'].includes(page)" :key="conversationId+page" :page="page" :tenant="profile.tenant" :user="profile.user" :knowledge="codes.includes('bases')" />
    <BusinessPanel v-if="['activity','classification','transfers','reviews'].includes(page)" :page="page" :key="page" :user="profile.user" />
    <OperationsPanel v-if="['decisions','inbox','trends','aistatus'].includes(page)" :key="page" :page="page" :user="profile.user" />
    <ApprovalPanel v-if="page==='approval' || page==='request'" :key="page" :approve="page==='approval'" />

    <section v-if="page==='access'" class="module">
      <h2>{{ profile.userName }} · {{ profile.roleName }}</h2>
      <p>租户　{{ profile.tenantName }}（{{ profile.tenant }}）</p>
      <p>仓库　{{ profile.warehouseName }}（{{ profile.warehouse }}）</p>
      <h3>当前身份的菜单与权限</h3>
      <div v-for="m in profile.menus" :key="m.code" class="grant">
        <span>{{ m.section }} / {{ m.label }}</span><code>{{ m.permission }}</code>
      </div>
    </section>
    <AdminPanel v-if="['tenants','users','roles','permissions','warehouses','menus','dictionary','operations','logins'].includes(page)"
      :key="page" :page="page" :profile="profile" />
    <KnowledgeCenter v-if="['bases','documents','chunks','vectors','retrieval','versions','usage','strategies','comparison'].includes(page)"
      :key="page" :page="page" v-model:base="selectedBase" />
    <section v-if="page==='history'" class="module">
      <h2>历史会话</h2>
      <p>{{ persistent ? '当前账号最近 100 轮，最多展示 30 个会话' : '临时会话，刷新或退出后清空' }}</p>
      <p role="status">{{ historyStatus }}</p>
      <input v-model.trim="historyQuery" placeholder="搜索问题或回答" />
      <p v-if="!history.length">暂无会话</p>
      <div v-for="item in searchHistory(history,historyQuery)" :key="item.id" class="grant">
        <span>{{ item.rows[0]?.content.slice(0,60) }} · {{ item.time }}</span>
        <button class="secondary-button" :disabled="loading || !!input.trim() || !codes.includes('chat')" @click="resume(item)">继续会话</button>
      </div>
    </section>
    <SimulationPanel v-if="page==='simulation'" :disabled="loading || !!input.trim() || !codes.includes('chat')" @ask="useQuestion" />
    <section v-if="page==='faq'" class="module">
      <h2>选择问题后可在助手中修改再发送</h2>
      <p v-if="loading || input.trim()">请先完成当前对话或清空草稿。</p>
      <div v-for="q in examples" :key="q" class="grant">
        <button class="secondary-button" :disabled="loading || !!input.trim() || !codes.includes('chat')" @click="useQuestion(q)">{{ q }}</button>
      </div>
    </section>
    <section v-if="page==='evaluation'||page==='parameters'" class="module">
      <AiSettings :key="page" :mode="page" />
    </section>
    <OpsPanel v-if="page==='monitor'" />
    <section v-if="page==='knowledge'" class="module">
      <h2>按制度编码查询</h2>
      <p>查看已发布制度的版本和原文。按问题检索请使用<a href="#/chat">智能助手</a>。</p>
      <form @submit.prevent="askSop">
        <input v-model.trim="topic" aria-label="制度编码" pattern="[A-Za-z0-9_\-]{1,64}" required placeholder="制度编码，如 FREEZE" />
        <button class="secondary-button" :disabled="loading || !!input.trim() || !codes.includes('chat')">在助手中查询</button>
      </form>
      <p>常用主题　<button class="secondary-button" @click="topic='FREEZE'">冻结核查</button>
        <button class="secondary-button" @click="topic='SUPPLY'">补货复核</button></p>
    </section>
    <div v-show="page==='chat'" class="app-page">
    <header class="app-header">
      <div class="chat-heading">
        <strong>对话工作区</strong>
        <button v-if="codes.includes('history')" class="secondary-button" popovertarget="chat-history">历史会话 · {{ history.length }}</button>
      </div>
      <section v-if="page==='chat' && codes.includes('history')" id="chat-history" ref="historyPanel"
        popover="auto" aria-label="历史会话" @toggle="chatSearch=''">
        <div class="chat-heading">
          <strong>历史会话</strong>
          <button popovertarget="chat-history" popovertargetaction="hide" aria-label="关闭历史会话">关闭</button>
        </div>
        <input v-model="chatSearch" autofocus type="search" aria-label="搜索历史对话" placeholder="搜索问题、物料编码或回答" />
        <p role="status">{{ historyStatus || (persistent ? '当前账号、仓库和角色的最近会话' : '临时会话，刷新或切换账号后清空') }}</p>
        <p v-if="loading || input.trim()">请先完成本次对话或清空草稿，再切换会话。</p>
        <p v-if="!history.length && !historyStatus">暂无会话</p>
        <p v-else-if="history.length && !searchHistory(history,chatSearch).length">没有匹配的会话</p>
        <button v-for="item in searchHistory(history,chatSearch)" :key="item.id" class="thread"
          :aria-current="item.id===conversationId ? 'true' : undefined" :disabled="loading || !!input.trim()"
          @click="resume(item)">
          <b>{{ item.rows[0]?.content }}</b>
          <small>{{ item.id===conversationId ? '当前会话 · ' : '' }}{{ item.time }} · {{ item.rows.length / 2 }} 轮</small>
        </button>
      </section>
      <a v-if="codes.includes('faq')" href="#/faq">常用问题</a>
      <!-- 当前会话信息 -->
      <div class="conversation-panel">

        <div class="conversation-label">
          Conversation ID
        </div>

        <div class="conversation-row">

          <input
              v-model="conversationId" :disabled="loading"
              class="conversation-input"
          />

          <button
              class="secondary-button"
              :disabled="loading"
              @click="newConversation"
          >
            新会话
          </button>

        </div>

      </div>

    </header>
    <section class="workspace">

      <!-- ====================================================
           左侧：聊天
           ==================================================== -->
      <section class="chat-panel">

        <div class="panel-header">

          <div>
            <div class="panel-title">
              WMS 智能助手
            </div>

            <div class="panel-subtitle">
              查询库存和单据，或直接询问制度与操作流程。输入“查知识库 ”可指定知识库问答。
            </div>
          </div>

          <span class="connection-status">
            SSE
          </span>

        </div>


        <!-- 消息区域 -->
        <div class="messages">

          <!-- 空状态 -->
          <div
              v-if="messages.length === 0"
              class="empty-chat"
          >

            <div class="empty-title">
              开始一个 WMS Agent 会话
            </div>

            <div class="empty-description">
              你可以尝试：
            </div>

            <button class="example-button" v-for="q in examples.slice(0,3)" :key="q" @click="fillExample(q)">{{q}}</button>
          </div>


          <!-- 对话记录 -->
          <article
              v-for="(message,index) in messages"
              :key="message.id"
              :class="[
              'message',
              message.role
            ]"
          >

            <div class="message-role">
              {{ message.role === 'user'
                ? '用户'
                : 'WMS Agent'
              }}
              <ChatTools v-if="message.content && !message.streaming" :user="message.role==='user'"
                :busy="loading" :draft="!!input.trim()" :feedback="copyState.id===message.id?copyState.text:''"
                :can-retry="!!originalQuestion(index)" @copy="copyMessage(message)"
                @edit="editQuestion(message.content)" @retry="regenerate(index)" />
            </div>


            <div class="message-body">

              <!-- Agent 状态 -->
              <div
                  v-if="
                  message.role === 'assistant' &&
                  message.status && !['执行完成','Agent 执行结束'].includes(message.status)
                "
                  class="message-status"
              >
                {{ message.status }}
              </div>


              <div v-if="message.evidence" class="steps" aria-live="polite">
                <span v-for="(state,name) in message.evidence" :key="name">
                  {{ name }} · {{ state==='读取中' && !message.streaming ? '未完成' : state }}
                </span>
              </div>
              <ExecutionCard v-if="message.summary" :summary="message.summary" />
              <template v-if="message.health?.rows.length">
                <DiagnosisCard :report="message.health" :disabled="loading || !!input.trim()" @ask="fillExample" />
                <details :open="!message.health.rows.some(r=>r.diagnosis?.length) || !!message.activity"><summary>查看完整分析与建议</summary><ChatAnswer :text="message.content" /></details>
              </template>
              <KnowledgeReply v-else-if="message.knowledgeAnswer" :answer="message.knowledgeAnswer"
                :text="message.content" :question="originalQuestion(index)" :disabled="loading || !!input.trim()" @ask="fillExample"/>
              <ChatAnswer v-else-if="message.role==='assistant' && message.content && !message.streaming" :text="message.content" :documents="message.references" />
              <div
                  v-else-if="message.content"
                  class="message-content"
              >
                {{ message.content }}
              </div>


              <!-- Agent 还没产生 answer 时 -->
              <div
                  v-else-if="
                  message.role === 'assistant' &&
                  message.streaming
                "
                  class="generating"
              >
                <span class="loading-dot" />
                Agent 正在处理...
              </div>

              <div v-if="message.activity?.length" class="activity-chart">
                <b>超期行数 / 总行数</b>
                <div v-for="r in message.activity" :key="r.kind">
                  {{ taskNames[r.kind] }} <progress :value="r.late" :max="r.lines" /> {{ r.late }}/{{ r.lines }}
                </div>
              </div>
            </div>

          </article>

        </div>


        <!-- ==================================================
             输入区域
             ================================================== -->
        <div class="composer">

          <textarea
              ref="composer"
              v-model="input"
              class="composer-input"
              placeholder="例如：查询 MAT001 的库存，或入库上架流程是什么？"
              rows="4"
              @keydown.ctrl.enter.prevent="send"
          />


          <div class="composer-footer">

            <div class="composer-tip">
              Ctrl + Enter 发送
            </div>

            <button v-if="loading" class="secondary-button" @click="activeRequest?.abort()">停止接收</button>
            <button v-else
                class="primary-button"
                :disabled="
                loading ||
                !input.trim()
              "
                @click="send"
            >
              {{ loading
                ? 'Agent 执行中...'
                : '发送'
              }}
            </button>

          </div>

        </div>

      </section>


      <!-- ====================================================
           右侧：执行轨迹
           ==================================================== -->
      <section class="execution-panel">

        <div class="panel-header">
          <div>
            <div class="panel-title">
              Agent 执行轨迹
            </div>
            <div class="panel-subtitle">
              观察 Intent、Router、Tool、Workflow 与 Approval
            </div>
          </div>
          <button
              class="clear-button"
              :disabled="executionItems.length === 0"
              @click="clearExecution"
          >
            清空
          </button>

        </div>

        <!-- 没有轨迹 -->
        <div
            v-if="executionItems.length === 0"
            class="execution-empty"
        >
          发送一条消息后，这里会实时显示 Agent 执行过程。
        </div>


        <!-- Timeline -->
        <AgentTimeline
            v-else
            :items="executionItems"
        />

      </section>

    </section>


    <!-- ======================================================
         底部运行信息
         ====================================================== -->
    <footer class="runtime-footer">

      <span>
        Conversation:
        <strong>{{ conversationId }}</strong>
      </span>

      <span v-if="currentRequestId">
        Request:
        <strong>{{ currentRequestId }}</strong>
      </span>

      <span v-if="currentWorkflowInstanceId">
        Workflow:
        <strong>{{ currentWorkflowInstanceId }}</strong>
      </span>

    </footer>

    </div>
  </WorkspaceShell>
</template>


<script setup lang="ts">
import AiSettings from './components/AiSettings.vue'
import SimulationPanel from './components/SimulationPanel.vue'
import DiagnosisCard from './components/DiagnosisCard.vue'
import ExecutionCard from './components/ExecutionCard.vue'
import KnowledgeReply from './components/KnowledgeReply.vue'
import ChatAnswer from './components/ChatAnswer.vue'
import ChatTools from './components/ChatTools.vue'

import { reactive, ref } from 'vue'
import BusinessPanel from './components/BusinessPanel.vue'

import { system } from './services/system'
import { conversations, searchHistory, type Conversation, type Turn } from './utils/history'
import KnowledgeCenter from './components/KnowledgeCenter.vue'
import WorkspaceShell from './components/WorkspaceShell.vue'
import AdminPanel from './components/AdminPanel.vue'
import OpsPanel from './components/OpsPanel.vue'
import DocumentBrowser from './components/DocumentBrowser.vue'
import WarehouseViews from './components/WarehouseViews.vue'
import {viewCodes} from './utils/views'
import {documentKinds} from './utils/documents'
import Workbench from './components/Workbench.vue'
import HealthPanel from './components/HealthPanel.vue'
import OperationsPanel from './components/OperationsPanel.vue'
import ApprovalPanel from './components/ApprovalPanel.vue'
import AgentTimeline from './components/AgentTimeline.vue'

import {
  streamAgentChat
} from './services/agent'

import type {
  AgentEvent,
  BusinessFailedEventData,
  DoneEventData,
  SystemFailedEventData,
  TokenEventData
} from './types/agent'

import type {
  ChatMessage
} from './types/chat'

import type {
  AgentExecutionItem
} from './types/execution'

import {
  applyAgentEvent
} from './utils/agentExecution'


/* ============================================================
 * 页面状态
 * ============================================================ */


/**
 * 对话消息。
 */
const messages = ref<ChatMessage[]>([])
const activeRequest=ref<AbortController>()
const taskNames:Record<string,string>={inbound:'入库',outbound:'出库',purchase:'采购',counting:'盘点'}
const copyState=ref({id:'',text:''})
const composer=ref<HTMLTextAreaElement>()
function editQuestion(question:string) {
  if (loading.value || input.value.trim()) return
  input.value=question
  composer.value?.focus()
}
function originalQuestion(index:number) {
  const previous=messages.value[index-1]
  return previous?.role==='user' ? previous.content : ''
}
function regenerate(index:number) {
  const question=originalQuestion(index)
  if (!question || loading.value || input.value.trim()) return
  input.value=question
  void send()
}
let copyTimer:ReturnType<typeof setTimeout>
async function copyMessage(message:ChatMessage) {
  try {
    await navigator.clipboard.writeText(message.content)
    copyState.value={id:message.id,text:'已复制'}
  } catch { copyState.value={id:message.id,text:'请手动复制'} }
  clearTimeout(copyTimer)
  copyTimer=setTimeout(()=>{copyState.value={id:'',text:''}},1800)
}


/**
 * 输入框。
 */
const isLab = document.querySelector('meta[name=wms-lab]') !== null
const input = ref('')


/**
 * 当前是否正在执行 Agent。
 *
 * 当前 Demo：
 *
 * 同一个页面同一时间只允许一个 Agent 请求。
 *
 * 后面如果实现多任务并行，
 * 可以进一步改成 request 级状态。
 */
const loading = ref(false)


/**
 * Main Agent 会话 ID。
 *
 * 对应：
 *
 * LangGraph Main Graph
 *
 * config = {
 *   configurable: {
 *     thread_id: conversationId
 *   }
 * }
 */
const conversationId = ref(
    createConversationId()
)


/**
 * 当前右侧显示的执行轨迹。
 *
 * 当前设计：
 *
 * 只显示“最近一次 Agent 请求”的执行过程。
 *
 * 这样右侧不会因为多轮对话无限堆积。
 */
const executionItems =
    ref<AgentExecutionItem[]>([])


/**
 * 当前一次 SSE Request ID。
 *
 * 用于调试。
 */
const currentRequestId =
    ref<string | null>(null)


/**
 * 当前业务 Workflow 实例 ID。
 *
 * 普通查询一般为空。
 *
 * 冻结库存时会存在。
 */
const currentWorkflowInstanceId =
    ref<string | null>(null)



/* ============================================================
 * ID
 * ============================================================ */


/**
 * 创建前端消息 ID。
 */
function createMessageId(): string {

  return crypto.randomUUID()
}


/**
 * 创建一个新的 conversationId。
 */
function createConversationId(): string {

  return `wms-${Date.now()}-${crypto.randomUUID().slice(0, 8)}`
}



/* ============================================================
 * 会话控制
 * ============================================================ */


/**
 * 开启一个全新的 Agent 会话。
 *
 * 注意：
 *
 * 新 conversationId
 *
 * =
 *
 * 后端不会继续恢复之前 Main Graph Checkpoint。
 */
function newConversation(): void {

  if (loading.value) {
    return
  }


  conversationId.value =
      createConversationId()


  messages.value = []

  executionItems.value = []

  currentRequestId.value = null

  currentWorkflowInstanceId.value = null

  input.value = ''
}


/**
 * 清空右侧执行轨迹。
 *
 * 注意：
 *
 * 这里只清前端展示，
 * 不会删除 LangGraph Checkpoint。
 */
function clearExecution(): void {

  executionItems.value = []

  currentRequestId.value = null

  currentWorkflowInstanceId.value = null
}


/**
 * 示例问题快速填充。
 */
function fillExample(
    example: string
): void {

  input.value = example
}



/* ============================================================
 * AgentEvent 处理
 * ============================================================ */


/**
 * 每收到一个 SSE AgentEvent，
 * 都会进入这里一次。
 *
 * 这是 App.vue 中非常重要的方法。
 *
 * 可以把它理解成：
 *
 * SSE Event Dispatcher
 */
function handleAgentEvent(
    event: AgentEvent,
    assistant: ChatMessage
): void {

  /**
   * 保存当前请求 ID。
   *
   * 同一次请求中的所有 Event：
   *
   * requestId 应保持一致。
   */
  currentRequestId.value =
      event.requestId


  /**
   * 如果产生 Workflow，
   * 保存 workflowInstanceId。
   */
  if (event.workflowInstanceId) {

    currentWorkflowInstanceId.value =
        event.workflowInstanceId
  }


  /**
   * 第一件事：
   *
   * 所有可观察事件统一交给：
   *
   * AgentEvent
   *      ↓
   * applyAgentEvent()
   *      ↓
   * AgentExecutionItem[]
   *
   * 然后右侧 Timeline 自动刷新。
   */
  applyAgentEvent(
      executionItems.value,
      event
  )


  /**
   * 第二件事：
   *
   * 部分 Event 还需要影响左侧聊天区域。
   */
  if (event.node==='investigation' && (event.eventType==='tool_start' || event.eventType==='tool_end')) {
    const step=event.data as {toolName?:string;success?:boolean}
    if (step.toolName) {
      assistant.evidence ??= {}
      assistant.evidence[step.toolName]=event.eventType==='tool_start' ? '读取中'
        : event.status==='PARTIAL' ? '部分返回' : step.success ? '已返回' : '不可用'
    }
  }
  switch (event.eventType) {


      /* --------------------------------------------------------
       * Agent 开始
       * -------------------------------------------------------- */

    case 'agent_start':

      assistant.status =
          'Agent 已开始执行'

      break


      /* --------------------------------------------------------
       * 意图识别
       * -------------------------------------------------------- */

    case 'intent_start':

      assistant.status =
          '正在识别业务意图...'

      break


    case 'intent_result':

      assistant.status =
          '意图识别完成'

      break


      /* --------------------------------------------------------
       * 参数校验
       * -------------------------------------------------------- */

    case 'parameter_validation':

      assistant.status =
          '正在校验业务参数'

      break


      /* --------------------------------------------------------
       * Router
       * -------------------------------------------------------- */

    case 'route':

      assistant.status =
          'Agent 已完成业务路由'

      break


      /* --------------------------------------------------------
       * Tool
       * -------------------------------------------------------- */

    case 'tool_start':

      assistant.status =
          '正在核对 · '+((event.data as {toolName?:string}).toolName || 'WMS 数据')

      break


    case 'tool_end':

      assistant.status =
          (event.data as { success?: boolean }).success === false
              ? 'WMS 查询未成功，正在核实可用证据'
              : 'WMS Tool 调用完成'

      break


      /* --------------------------------------------------------
       * Workflow
       * -------------------------------------------------------- */

    case 'workflow_start':

      assistant.status =
          '业务工作流已启动'

      break


    case 'approval_required':

      assistant.status =
          '工作流等待人工审批'

      break


    case 'approval_result':

      assistant.status =
          '人工审批已处理'

      break


      /* --------------------------------------------------------
       * Retry
       * -------------------------------------------------------- */

    case 'retry':

      assistant.status =
          '系统异常，正在重试...'

      break


      /* --------------------------------------------------------
       * Token
       * -------------------------------------------------------- */

    case 'token': {

      const data =
          event.data as TokenEventData


      /**
       * Token 不进入 Timeline。
       *
       * 它应该追加到左侧回答。
       */
      assistant.content +=
          data.content ?? ''

      assistant.status =
          'Agent 正在生成回答...'

      break
    }


      /* --------------------------------------------------------
       * Business Failed
       * -------------------------------------------------------- */

    case 'business_failed': {

      const data =
          event.data as BusinessFailedEventData


      assistant.streaming = false

      assistant.status =
          '业务执行失败'

      assistant.content =
          data.message ||
          '业务执行失败'

      break
    }


      /* --------------------------------------------------------
       * System Failed
       * -------------------------------------------------------- */

    case 'system_failed': {

      const data =
          event.data as SystemFailedEventData


      assistant.streaming = false

      assistant.status =
          '系统执行异常'

      assistant.content =
          data.message ||
          '系统执行异常'

      break
    }


      /* --------------------------------------------------------
       * Done
       * -------------------------------------------------------- */

    case 'done': {

      const data =
          event.data as DoneEventData
      if(data.card?.version===1 && data.card.type==='execution' && Array.isArray(data.execution?.steps)){
        assistant.summary=data.execution
        assistant.references=data.knowledgeAnswer?.documents
        assistant.knowledgeAnswer=data.intent==='knowledge' ? data.knowledgeAnswer : undefined
      }
      assistant.activity=data.activity
      assistant.health=data.health


      assistant.streaming = false

      assistant.status =
          getDoneStatusText(
              event.status
          )


      /**
       * 当前如果后端没有发送 token，
       * 最终答案通常放在：
       *
       * done.data.answer
       *
       * 因此：
       *
       * 如果前面已经通过 token 生成内容，
       * 就不要重复覆盖；
       *
       * 如果没有 token，
       * 就使用最终 answer。
       */
      if (
          !assistant.content &&
          data.answer
      ) {

        assistant.content =
            data.answer
      }

      break
    }


    default:
      break
  }
}



/* ============================================================
 * Done 状态文字
 * ============================================================ */

function getDoneStatusText(
    status?: string | null
): string {

  switch (status) {

    case 'INSUFFICIENT_EVIDENCE':
      return '查询证据不足'

    case 'PARTIAL':
      return '部分查询完成，仍有待核实信息'

    case 'WAITING_APPROVAL':

      return '等待人工审批'


    case 'CLARIFICATION_REQUIRED':

      return '需要补充信息'


    case 'BUSINESS_FAILED':

      return '业务执行失败'


    case 'SYSTEM_FAILED':

      return '系统执行异常'


    case 'SUCCESS':

      return '执行完成'


    default:

      return 'Agent 执行结束'
  }
}



/* ============================================================
 * 发送消息
 * ============================================================ */

const selectedBase = ref('')
const examples=[
  '今天仓库整体运行情况怎么样？顺便帮我判断一下设备故障有没有影响出库效率。',
  ...(import.meta.env.VITE_VCS_DEMO === 'true'
    ? ['演练设备概览', '演练仓哪些设备有告警？', '演练设备 ST02 正在执行什么任务？', '演练设备 AGV02 在线吗？']
    : []),
  '今天仓库运行情况怎么样，有什么重点风险？','查询 MAT001 的库存','今天有哪些入库订单没有完成？为什么？','哪些出库订单因为库存不足无法执行？',
  '查询 MAT001 的库位','近30天综合运营诊断','经营诊断，分析缺货原因和呆滞原因，对比加急与跨仓调拨方案',
  '分析库存健康并结合制度给出跨仓调拨建议','MAT002 的预占库存分别被哪些订单占用？',
  '批次 B-MAT002 什么时候入库，经过哪些库位？','调拨单为什么还没有执行完成？','哪些盘点差异可能是出入库操作导致的？',
  '模拟释放 MAT002 超期预占对今天出库的影响','查知识库 入库操作流程是什么？'
]
const persistent = ref(false)
const historyStatus = ref('')
const historyQuery = ref('')
const chatSearch = ref('')
const historyPanel = ref<HTMLElement>()
let generation = 0
async function restoreHistory() {
  const current = generation
  persistent.value = true
  historyStatus.value = '正在恢复…'
  try {
    const saved = conversations(await system<Turn[]>('manage/history'))
    if (current !== generation) return
    const existing = new Set(history.value.map(h=>h.id))
    history.value = [...history.value,...saved.filter(h=>!existing.has(h.id))].slice(0,30)
    historyStatus.value = ''
  } catch {
    if (current === generation) historyStatus.value = '加载历史失败，请重新登录或检查服务。'
  }
}
const history = ref<Conversation[]>([])
function resetWorkspace() {
  generation++
  activeRequest.value?.abort()
  persistent.value = false
  historyStatus.value = historyQuery.value = chatSearch.value = ''
  loading.value = false
  history.value = []
  selectedBase.value = ''
  topic.value = 'FREEZE'
  newConversation()
}
function resume(item: Conversation) {
  if (loading.value || input.value.trim()) return
  historyPanel.value?.hidePopover()
  if (item.id === conversationId.value && messages.value.length) {
    location.hash = '/chat'
    return
  }
  newConversation()
  conversationId.value = item.id
  messages.value = [...item.rows]
  location.hash = '/chat'
}
function useQuestion(question:string) {
  if (loading.value || input.value.trim()) return
  location.hash='/chat'
  editQuestion(question)
}

const topic = ref('FREEZE')
function askSop() {
  if (loading.value || input.value.trim()) return
  location.hash = '/chat'
  input.value = '/sop ' + topic.value
  void send()
}

function askHealth(code: string) {
  location.hash = '/chat'
  if (loading.value || input.value.trim()) return
  input.value = "查询物料 " + code + " 的库存健康"
  void send()
}

async function send(): Promise<void> {

  /**
   * trim：
   *
   * 去掉输入内容两端空格。
   */
  const question =
      input.value.trim()


  /**
   * 空消息不发送。
   */
  if (!question) {
    return
  }


  /**
   * 当前已有 Agent 在执行，
   * 暂时不允许重复发送。
   */
  if (loading.value) {
    return
  }


  /**
   * 创建用户消息。
   */
  const origin = generation
  const userMessage: ChatMessage = {

    id: createMessageId(),

    role: 'user',

    content: question
  }


  /**
   * 创建 Agent 消息占位。
   *
   * 请求刚发出去时：
   *
   * content 为空
   * streaming = true
   *
   * 页面会显示：
   *
   * Agent 正在处理...
   */
  const assistantMessage = reactive<ChatMessage>({

    id: createMessageId(),

    role: 'assistant',

    content: '',

    status: '正在连接 Agent...',

    streaming: true
  })


  /**
   * 添加到聊天记录。
   */
  messages.value.push(
      userMessage,
      assistantMessage
  )


  /**
   * 清空输入框。
   */
  input.value = ''


  /**
   * 每一次新的用户请求，
   * 右侧只显示本次执行链。
   */
  executionItems.value = []

  currentRequestId.value = null

  currentWorkflowInstanceId.value = null


  const controller = new AbortController()
  activeRequest.value = controller
  loading.value = true


  try {

    /**
     * 调用 SSE Agent API。
     */
    await streamAgentChat(
        {
        conversationId:
        conversationId.value,
          message: question},


        /**
         * 每收到一个 AgentEvent，
         * callback 就执行一次。
         */
        event => {

          if (origin !== generation) return
          handleAgentEvent(
              event,
              assistantMessage
          )
        }, controller.signal
    )


  } catch (error) {

    assistantMessage.streaming =
        false

    if (controller.signal.aborted) {
      assistantMessage.status='已停止接收'
      assistantMessage.content+='\n已停止接收，已提交的业务操作请在审批记录中核对。'
      return
    }
    assistantMessage.status =
        '请求失败'


    assistantMessage.content =
        error instanceof Error
            ? error.message
            : 'Agent 请求发生未知异常'

  } finally {
    if (origin !== generation) return
    activeRequest.value = undefined
    const id = conversationId.value
    history.value = [{id, rows:[...messages.value], time:new Date().toLocaleString()},
      ...history.value.filter(item => item.id !== id)].slice(0,30)
    if (persistent.value && assistantMessage.content) {
      try {
        await system('manage/history',{thread:id,id:userMessage.id,question,answer:assistantMessage.content})
      } catch {
        if (origin === generation) historyStatus.value = '部分记录保存失败，当前页面仍可查看。'
      }
    }
    if (origin === generation) loading.value = false
  }
}

</script>


<style scoped>

/* ============================================================
   页面
   ============================================================ */

.module { background:white;padding:24px;border-radius:12px;border:1px solid #eee9e3 }
.module input { padding:10px;border:1px solid #ddd;border-radius:7px;margin-right:10px;max-width:100% }
.grant { display:flex;justify-content:space-between;flex-wrap:wrap;padding:12px 0;border-top:1px solid #eee }
.steps { display:flex;flex-wrap:wrap;gap:6px;margin-bottom:8px }
.steps span { font-size:12px;background:#e4edf7;color:#225379;border-radius:4px;padding:3px 7px }
.activity-chart { padding:12px 0;line-height:2 }
.activity-chart progress { margin:0 10px;accent-color:#e16d24;max-width:45% }
@media (hover:hover) and (pointer:fine) {
  .message:not(:hover):not(:focus-within) .chat-tools { opacity:0;pointer-events:none }
}
.app-page {
  min-height: 650px;
  height: calc(100vh - 165px);

  display: flex;
  flex-direction: column;

  background: #f3f4f6;

  color: #111827;
}


/* ============================================================
   Header
   ============================================================ */

.app-header {
  padding: 18px 24px;

  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 24px;

  border-bottom: 1px solid #e5e7eb;

  background: #ffffff;
}

.chat-heading { display:flex;align-items:center;gap:14px;flex-wrap:wrap }
#chat-history { width:min(440px,90vw);max-height:72vh;overflow:auto;box-sizing:border-box;border:1px solid #e4e7eb;border-radius:14px;padding:20px;color:#253447;box-shadow:0 12px 46px #18243426 }
#chat-history::backdrop { background:#19253530 }
#chat-history .chat-heading { justify-content:space-between }
#chat-history button { border:0;border-radius:8px;padding:10px;background:#f6f7f9;cursor:pointer;color:inherit }
#chat-history input { width:100%;padding:10px;margin-top:12px;border:1px solid #cbd5e1;border-radius:8px }
#chat-history .thread { display:block;text-align:left;width:100%;margin-top:6px;background:white }
#chat-history .thread b { display:block;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;margin-bottom:5px }
#chat-history .thread:hover,#chat-history .thread[aria-current] { background:#fff1e7;color:#ad4607 }
#chat-history .thread:disabled { opacity:.65;cursor:default }
#chat-history small { color:#667586 }
.app-header h1 {
  margin: 0;

  font-size: 22px;
}

.app-header p {
  margin: 4px 0 0;

  font-size: 12px;
  color: #6b7280;
}


.conversation-panel {
  min-width: 360px;
}

.conversation-label {
  margin-bottom: 5px;

  font-size: 11px;
  color: #6b7280;
}

.conversation-row {
  display: flex;
  gap: 8px;
}

.conversation-input {
  flex: 1;

  min-width: 0;

  padding: 8px 10px;

  border: 1px solid #d1d5db;
  border-radius: 8px;

  font-family:
      Consolas,
      Monaco,
      monospace;

  font-size: 12px;
}


/* ============================================================
   Workspace
   ============================================================ */

.workspace {
  flex: 1;

  min-height: 0;

  display: grid;

  grid-template-columns:
    minmax(0, 1fr)
    minmax(290px, 0.55fr);

  gap: 16px;

  padding: 16px 20px;
}


/* ============================================================
   Panel
   ============================================================ */

.chat-panel,
.execution-panel {
  min-height: 0;

  display: flex;
  flex-direction: column;

  overflow: hidden;

  border: 1px solid #e5e7eb;
  border-radius: 14px;

  background: #ffffff;
}

.panel-header {
  padding: 14px 16px;

  display: flex;
  justify-content: space-between;
  align-items: flex-start;
  gap: 12px;

  border-bottom: 1px solid #e5e7eb;
}

.panel-title {
  font-size: 15px;
  font-weight: 700;
}

.panel-subtitle {
  margin-top: 3px;

  font-size: 11px;
  color: #6b7280;
}

.connection-status {
  padding: 3px 8px;

  border-radius: 999px;

  background: #dcfce7;
  color: #15803d;

  font-size: 10px;
  font-weight: 700;
}


/* ============================================================
   Messages
   ============================================================ */

.messages {
  gap:0;
  flex: 1;

  min-height: 0;

  overflow-y: auto;

  padding: 18px;
}

.message {
  margin:0 0 10px;
  padding:0;
  background:transparent;
}

.message-role {
  display:flex;
  align-items:center;
  gap:8px;
  min-height:26px;
  margin-bottom:2px;

  font-size: 11px;
  font-weight: 600;

  color: #6b7280;
}

.message-body {
  box-sizing:border-box;
  width:fit-content;
  max-width: 82%;

  padding: 9px 13px;

  border-radius: 12px;

  font-size: 14px;
  line-height: 1.7;
}

.message.user {
  margin-left:0;
  background:transparent;
  display: flex;
  flex-direction: column;
  align-items: flex-end;
}

.message.user .message-body {
  background: #2563eb;
  color: #ffffff;
}

.message.assistant .message-body:has(.diagnosis) { width:100%; max-width:100%; box-sizing:border-box }
.message.assistant .message-body {
  background: #f3f4f6;
  color: #111827;
}

.message-status {
  margin-bottom: 6px;

  font-size: 11px;

  opacity: 0.7;
}

.message-content {
  white-space: pre-wrap;
  word-break: break-word;
}


/* ============================================================
   Empty chat
   ============================================================ */

.empty-chat {
  height: 100%;

  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;

  gap: 10px;

  color: #6b7280;
}

.empty-title {
  font-size: 18px;
  font-weight: 700;
  color: #111827;
}

.empty-description {
  font-size: 12px;
}

.example-button {
  min-width: 240px;

  padding: 8px 12px;

  border: 1px solid #d1d5db;
  border-radius: 8px;

  background: #ffffff;

  cursor: pointer;
}

.example-button:hover {
  background: #f9fafb;
}


/* ============================================================
   Generating
   ============================================================ */

.generating {
  display: flex;
  align-items: center;

  gap: 8px;

  color: #6b7280;
}

.loading-dot {
  width: 8px;
  height: 8px;

  border-radius: 50%;

  background: #2563eb;

  animation: pulse 1s infinite;
}


/* ============================================================
   Composer
   ============================================================ */

.composer {
  padding: 14px;

  border-top: 1px solid #e5e7eb;
}

.composer-input {
  width: 100%;

  box-sizing: border-box;

  resize: vertical;

  padding: 10px 12px;

  border: 1px solid #d1d5db;
  border-radius: 10px;

  font-family: inherit;
  font-size: 14px;

  outline: none;
}

.composer-input:focus {
  border-color: #2563eb;
}

.composer-footer {
  margin-top: 8px;

  display: flex;
  justify-content: space-between;
  align-items: center;
}

.composer-tip {
  font-size: 11px;
  color: #9ca3af;
}


/* ============================================================
   Execution
   ============================================================ */

.execution-panel {
  overflow-y: auto;
}

.execution-panel :deep(.timeline) {
  margin: 14px;
}

.execution-empty {
  flex: 1;

  display: flex;
  align-items: center;
  justify-content: center;

  padding: 32px;

  color: #9ca3af;

  font-size: 13px;
  text-align: center;
}


/* ============================================================
   Buttons
   ============================================================ */

.primary-button,
.secondary-button,
.clear-button {
  border: 0;
  border-radius: 8px;

  cursor: pointer;

  font-weight: 600;
}

.primary-button {
  padding: 9px 18px;

  background: #2563eb;
  color: #ffffff;
}

.secondary-button {
  padding: 8px 12px;

  border: 1px solid #d1d5db;

  background: #ffffff;
  color: #374151;
}

.clear-button {
  padding: 5px 9px;

  background: #f3f4f6;
  color: #6b7280;

  font-size: 11px;
}

button:disabled {
  cursor: not-allowed;
  opacity: 0.5;
}


/* ============================================================
   Runtime
   ============================================================ */

.runtime-footer {
  padding: 8px 20px;

  display: flex;
  flex-wrap: wrap;

  gap: 20px;

  border-top: 1px solid #e5e7eb;

  background: #ffffff;

  font-size: 10px;
  color: #6b7280;
}

.runtime-footer strong {
  font-family:
      Consolas,
      Monaco,
      monospace;

  color: #374151;
}


/* ============================================================
   Animation
   ============================================================ */

@keyframes pulse {

  0% {
    opacity: 0.3;
  }

  50% {
    opacity: 1;
  }

  100% {
    opacity: 0.3;
  }
}


/* ============================================================
   小屏幕
   ============================================================ */

@media (
max-width: 1100px
) {

  .app-header {
    align-items: stretch;
    flex-direction: column;
  }

  .conversation-panel {
    min-width: 0;
  }

  .workspace {
    grid-template-columns: 1fr;
  }

  .execution-panel {
    min-height: 500px;
  }
}

</style>
