import { describe, expect, test } from 'vitest'
import { applyAgentEvent } from './agentExecution'
import type { AgentEvent } from '../types/agent'
import type { AgentExecutionItem } from '../types/execution'

const envelope = (eventType: AgentEvent['eventType'], sequence: number, data: unknown): AgentEvent => ({
  eventType, eventId: `e${sequence}`, conversationId: 'c1', requestId: 'r1', sequence,
  timestamp: '2026-09-25T00:00:00Z', data
})

describe('agentExecution projection', () => {
  test('TOOL_END 通过 toolCallId 更新原 TOOL_START', () => {
    const items: AgentExecutionItem[] = []
    applyAgentEvent(items, envelope('tool_start', 1, { toolCallId: 'run-1', toolName: 'query_stock' }))
    applyAgentEvent(items, envelope('tool_end', 2, { toolCallId: 'run-1', toolName: 'query_stock', success: true, durationMs: 57 }))
    expect(items).toHaveLength(1)
    expect(items[0].status).toBe('SUCCESS')
    expect(items[0].durationMs).toBe(57)
  })
  test('同名 MCP 工具乱序完成时按调用 ID 配对，并保留失败与查询结果', () => {
    const items: AgentExecutionItem[] = []
    applyAgentEvent(items, envelope('tool_start', 1, { toolCallId: 'a', toolName: 'wms_query_stock', args: { material_code: 'M001' } }))
    applyAgentEvent(items, envelope('tool_start', 2, { toolCallId: 'b', toolName: 'wms_query_stock', args: { material_code: 'M002' } }))
    applyAgentEvent(items, envelope('tool_end', 3, { toolCallId: 'a', toolName: 'wms_query_stock', success: false, summary: '查询超时', durationMs: 20 }))
    applyAgentEvent(items, envelope('tool_end', 4, { toolCallId: 'b', toolName: 'wms_query_stock', success: true, output: { data: { available_qty: 12 } } }))
    expect(items).toHaveLength(2)
    expect(items[0].id).not.toBe(items[1].id)
    expect(items[0].status).toBe('FAILED')
    expect(items[0].description).toBe('查询超时')
    expect(items[0].toolArgs).toEqual({ material_code: 'M001' })
    expect(items[1].status).toBe('SUCCESS')
    expect(items[1].toolResult).toEqual({ data: { available_qty: 12 } })
    expect(items[0].title).toBe('库存查询（MCP）')
  })
  test('证据不足不能显示为成功', () => {
    const items: AgentExecutionItem[] = []
    applyAgentEvent(items, { ...envelope('done', 1, { answer: '证据不足' }), status: 'INSUFFICIENT_EVIDENCE' })
    expect(items[0].status).toBe('INSUFFICIENT_EVIDENCE')
  })
})

test('识别轨迹显示查询关注点', () => {
  const items: AgentExecutionItem[] = []
  applyAgentEvent(items, envelope('intent_result', 1, {
    intent: 'QUERY_STOCK', source: 'rule', queryFocus: ['FROZEN_QTY', 'RESERVED_QTY']
  }))
  expect(items[0].description).toContain('（规则），关注：冻结、预占')
})

test('全仓概览展示中文意图和识别来源', () => {
  const items: AgentExecutionItem[] = []
  applyAgentEvent(items, envelope('intent_result', 1, {intent: 'DAILY_OVERVIEW', source: 'model'}))
  expect(items[0].description).toContain('今日全仓概览（模型）')
})

test('识别轨迹显示库存记录', () => {
  const items: AgentExecutionItem[] = []
  applyAgentEvent(items, envelope('intent_result', 1, {intent: 'INVENTORY_RECORDS', source: 'rule'}))
  expect(items[0].description).toContain('库存记录（规则）')
})

test('设备演练轨迹明确区别于生产数据', () => {
  const items: AgentExecutionItem[] = []
  applyAgentEvent(items, envelope('intent_result', 1, {intent: 'VCS_DEMO', source: 'rule'}))
  expect(items[0].description).toContain('设备演练（规则）')
})

test('复合问答显示规划入口', () => {
  const items: AgentExecutionItem[] = []
  applyAgentEvent(items, envelope('intent_result', 1, {intent: 'COMPOUND_READ', source: 'rule'}))
  expect(items[0].description).toContain('复合问题')
})

test('部分完成显示本次调用统计，执行节点不重复回答', () => {
  const items: AgentExecutionItem[] = []
  applyAgentEvent(items,envelope('agent_start',1,{}))
  applyAgentEvent(items,{...envelope('done',2,{answer:'完整回答',execution:{
    calls:2,tools:9,tokens:123,missing:1,steps:[{label:'影响判断',status:'INSUFFICIENT_EVIDENCE'}]
  }}),status:'PARTIAL'})
  expect(items.map(i=>i.status)).toEqual(['PARTIAL','PARTIAL'])
  expect(items[0].title).toBe('Agent 执行结束')
  expect(items[0].description).toContain('模型 2 次 · MCP 9 次')
  expect(items[0].description).toContain('123 + 未知')
  expect(items[0].description).toContain('影响判断 · 证据不足')
  expect(JSON.stringify(items)).not.toContain('完整回答')
})
test.each(['CLARIFICATION_REQUIRED','WAITING_APPROVAL','SUCCESS','FAILED'])('保留终态 %s',status=>{
  const items: AgentExecutionItem[] = []
  applyAgentEvent(items,{...envelope('done',1,{}),status})
  expect(items[0].status).toBe(status)
})

test('专业任务显示分工，部分返回不标记为失败',()=>{
  const items: AgentExecutionItem[]=[]
  const task={toolName:'今日仓库概览',specialist:'仓库运营'}
  applyAgentEvent(items,envelope('tool_start',1,task))
  applyAgentEvent(items,{...envelope('tool_end',2,{...task,success:false}),status:'PARTIAL'})
  expect(items).toHaveLength(1)
  expect(items[0].title).toBe('仓库运营 · 今日仓库概览')
  expect(items[0].status).toBe('PARTIAL')
})

test.each(['停止补查 · 模型判断无需补查', '补查今日未完成入库'])('执行摘要保留决策 %s', label => {
  const items: AgentExecutionItem[] = []
  applyAgentEvent(items, envelope('agent_start', 1, {}))
  applyAgentEvent(items, {...envelope('done', 2, {execution: {
    calls: 2, tools: 9, tokens: 900, missing: 0, steps: [{label, status: 'SUCCESS'}]
  }}), status: 'PARTIAL'})
  expect(items[0].description).toContain(label)
  expect(items[0].status).toBe('PARTIAL')
})

test('复合意图展示目标列表', () => {
  const items: AgentExecutionItem[] = []
  applyAgentEvent(items, envelope('intent_result',1,{intent:'COMPOUND_READ',goals:['物料库存','物料库位']}))
  expect(items[0].description).toContain('目标：物料库存、物料库位')
})
