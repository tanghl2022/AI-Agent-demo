# V54 切片分行存储

本机已升级。其他 V53 环境先备份，停 Java 写入，用库管理员在 wms_knowledge 执行 psql -v ON_ERROR_STOP=1 -d wms_knowledge -f upgrade.sql，部署 Java 3cf9c1c 和前端。脚本一次性执行，保存历史版本快照到 kb_backup_v53.versions，逐版本重组比对通过后移除 kb_version.body。备份由管理员按数据保留规则管理。需要退回时停写，执行 rollback.sql 再恢复 V53 应用，脚本会按现有分行重新生成正文。重试升级前需由管理员处理同名备份区。

在 Navicat 选择 wms_knowledge，刷新 public 表。按单据版本和 seq 排序，chunk_id 只用作独立标识。

```sql
SELECT chunk_id, title, rev, seq, page_no, enabled, section_path, parent_no, content
FROM public.kb_chunk
WHERE tenant='sim37' AND warehouse='WH001' AND base_id='入库订单规则'
ORDER BY title,rev,seq;
```

知识问答由 Java 过滤已发布、已启用且角色可访问的切片。Python 对标题、章节和正文计算 BM25 和词项相似度，再与正文向量排名合并。向量索引仍按版本和编码器保存在 kb_vector_index。未引入 pgvector。分行更新不改变检索范围，前端每页渲染 20 片，接口仍按版本获取切片。
