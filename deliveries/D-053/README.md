# V53 知识切片策略

配套 Java 2da876b。本机两个库均已升级，不要重复执行。其他 V52 环境先备份，在 wms_knowledge 执行 knowledge.sql，在 std_wms_ai 执行 menu.sql。用 psql -v ON_ERROR_STOP=1 -d 库名 -f 文件名。更新 Java、MCP、Agent、前端后重新登录。

## 管理员操作

1. 在知识中心 → 切片策略管理选择知识库，选内置策略或修改参数。保存模板在本库生效，可将当前组合设为本库默认。未设置时页面默认智能识别。旧上传接口未传配置时仍使用 480/60 固定窗口。
2. 文档管理选择上传文件或已有版本。可覆盖本库默认配置，先预览，再确认生成草稿。一次最多 4 MiB、500 片、5000 页及 100 万解析字符。PDF 逐页读取可提取文字，无 OCR。DOCX 按正文顺序解析标题、段落和表格行，TXT、Markdown 使用 UTF-8。
3. 智能识别按标题、问答和表格标志划分。段落保护优先寻找换行，超长内容使用重叠窗口。最小长度是寻找边界时的目标，页尾和独立结构允许更短。父段由相同组的启用子片拼接。语义边界优先使用本地模型，本机未配置神经语义模型时使用词项余弦近似。重叠不跨页。
4. 重新切片基于保存的解析文本，不含后续人工编辑。新切片默认启用，请核对草稿再发布。V53 之前的版本没有原文，需要以相同标题重新上传。切片效果对比可选两个版本和一个测试问题，查看前三条及预期原文包含情况，不会改变发布状态。知识版本管理可恢复归档版本。
5. kb_strategy 记录模板及 @default，kb_source 保存各版本的解析文本和策略快照，不保留二进制附件。kb_version.body 为 JSON 数组文本，kb_vector_index.vectors 使用文本编码。当前没有启用 pgvector。

## 只读查询

在 wms_knowledge 中执行，按实际授权范围调整过滤条件。

```sql
SELECT v.title, v.rev, v.state, c.seq, c.item->>'page' AS page,
       c.item->>'enabled' AS enabled, c.item->>'text' AS content
FROM kb_version v
CROSS JOIN LATERAL jsonb_array_elements(v.body::jsonb)
  WITH ORDINALITY AS c(item, seq)
WHERE v.tenant='sim37' AND v.warehouse='WH001'
  AND v.base_id='入库订单规则' AND v.title LIKE '%网点向金库领取现金%' AND v.rev=1
ORDER BY v.title, c.seq;
```

Verify.ps1 使用本机演练凭据调用管理路由，预览六种策略并在有两个版本时对比。不会写入知识文档。
