<script setup lang="ts">
export interface ToolInfo {
  server?: string
  name: string
  description?: string | null
  permission: string
  risk: string
  available: boolean | null
  managed?: boolean
  plannable?: boolean
  inputSchema?: Record<string, unknown> | null
  outputSchema?: Record<string, unknown> | null
}
defineProps<{tools: ToolInfo[]}>()
</script>

<template>
  <h3>MCP 能力目录</h3>
  <p>每次刷新重新发现工具。动态规划只使用已审核的只读适配器，实际调用仍需当前账号授权。</p>
  <div class="catalog">
    <table>
      <thead><tr><th>来源</th><th>工具与契约</th><th>权限</th><th>操作类型</th><th>发现状态</th><th>接入方式</th></tr></thead>
      <tbody>
        <tr v-for="tool in tools" :key="[tool.server,tool.name].join('/')">
          <td>{{ tool.server || '—' }}</td>
          <td><strong>{{ tool.name }}</strong>
            <div>{{ tool.description }}</div>
            <details v-if="tool.inputSchema || tool.outputSchema">
              <summary>查看参数与返回结构</summary>
              <pre>{{ JSON.stringify({输入:tool.inputSchema, 输出:tool.outputSchema}, null, 2) }}</pre>
            </details>
          </td>
          <td>{{ tool.permission }}</td><td>{{ tool.risk }}</td>
          <td>{{ tool.available === null ? '连接失败' : tool.available ? '已发现' : '未发现' }}</td>
          <td>{{ tool.managed === false ? '未审批' : tool.plannable ? '动态规划' : '受管工具' }}</td>
        </tr>
      </tbody>
    </table>
  </div>
</template>

<style scoped>
.catalog {overflow-x:auto}
td:nth-child(2) {min-width:15rem;max-width:32rem;overflow-wrap:anywhere}
summary {cursor:pointer;color:#245f90}
pre {max-height:18rem;overflow:auto;white-space:pre-wrap}
</style>
