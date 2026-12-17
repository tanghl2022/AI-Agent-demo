# V54 后续升级 · 语义向量与混合检索

本机已部署 Java 51a723a、MCP、Agent 和前端。pgvector 0.8.7 来自 [上游源码](https://github.com/pgvector/pgvector/tree/v0.8.7)，提交 f37c13f68b57d2c3472b2214fbcff699d6d34876。在 PostgreSQL 16 x64 环境编译并安装至 D:/software/postgresql，wms_knowledge 已执行 upgrade.sql。不要重复运行。其他环境先备份并完成 D-054，再安装支持迭代扫描的 pgvector 0.8.x，执行 psql -v ON_ERROR_STOP=1 -d wms_knowledge -f upgrade.sql，部署服务并用 scripts/start-postgres.ps1 启动。

## 模型配置

本机配置文件为 deliveries/pg-full/local/semantic.json，已排除 Git。新环境复制本目录 semantic.example.json 到该位置。生产启动脚本设置 WMS_SEMANTIC_CONFIG。每次调用会重读文件。不要提交密钥。

1. 推荐配置推理服务。embedding.url 填完整的 OpenAI 兼容 embeddings 接口地址，embedding.model 填服务端 BGE-M3 名称。请求含 model、input 字符串数组，响应 data 数组中每项含 index、embedding，必须为 1024 维非零有限浮点向量。向量服务会接收问题和切片正文，选择获准处理这些数据的服务。
2. reranker.url 填完整的 rerank 接口地址，reranker.model 填 BGE-Reranker 名称。请求含 model、query、documents、top_n，响应 results 中每项含 index、relevance_score。精排接收最多 12 条授权候选。仅支持 HTTPS 或本机回环 HTTP，无重定向。
3. 如需 Bearer 认证，在 Agent 进程环境设置 WMS_EMBEDDING_API_KEY 与 WMS_RERANK_API_KEY。keyEnv 填环境变量名。变更进程环境后重启 Agent。
4. 也可使用本地目录模式。安装 backend/requirements-local.txt 中的可选依赖，将对应 localPath 填为本地模型绝对目录并清空 url，使用 CPU 和本地文件。本机未预装这些可选依赖或权重。修改本地模型文件时增加 revision 并重启 Agent。两种模型分别配置。
5. 模型名、地址、路径或 revision 变化会产生新的编码器标识。同一地址更换权重必须增加 embedding.revision。旧向量不会用于新模型。
6. 登录知识管理员，在知识中心 → 检索测试选择知识库，刷新进度，点击补齐历史向量。每批最多 8 片，优先已发布启用行，包含草稿和归档。每个库分别执行。页面关闭或异常中断可重新点击继续。新上传、重新切片、编辑或发布后会在当前授权会话中尝试自动补齐，进程重启、会话过期或服务故障后可手动续跑。模型名称仅表示已配置，成功写入以覆盖率为准。

## 检索与验证

正式问答按授权筛选启用库、live 版本和启用切片。BM25 按标题、章节、正文生成中文双字及英文词项。数据库各取最多 40 个关键词和向量候选，余弦距离上限 0.55，RRF 常数 60。最多 12 条交精排，前三条带父段上下文进入原有 DeepSeek 问答。无模型时只走 BM25。精排失败保留融合结果。版本对比仍在隔离的候选版本内运行，不能代替正式检索测试。

kb_embedding 存储向量及模型标识。kb_terms、kb_lengths 随正文写入更新。文本变化时触发器失效该片所有向量，旧 kb_vector_index 哈希数据不导入。HNSW 可用性验证不代表真实数据量下每次都由优化器选择该索引。

运行 Verify.ps1 进行演练账号查询，回填后可用下列语句核对。

```sql
SELECT model_name, encoder_id, vector_dims(embedding), count(*)
FROM kb_embedding GROUP BY 1,2,3;
```
