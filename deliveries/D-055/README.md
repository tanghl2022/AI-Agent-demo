# V54 后续升级 · 语义向量与混合检索

本机已部署 Java 51a723a、MCP、Agent 和前端。pgvector 0.8.7 来自 [上游源码](https://github.com/pgvector/pgvector/tree/v0.8.7)，提交 f37c13f68b57d2c3472b2214fbcff699d6d34876。在 PostgreSQL 16 x64 环境编译并安装至 D:/software/postgresql，wms_knowledge 已执行 upgrade.sql。不要重复运行。其他环境先备份并完成 D-054，再安装支持迭代扫描的 pgvector 0.8.x，执行 psql -v ON_ERROR_STOP=1 -d wms_knowledge -f upgrade.sql，部署服务并用 scripts/start-postgres.ps1 启动。

## 模型配置

统一配置位于 backend/.env，模板为 backend/.env.example。修改后重启 Agent。启动脚本不再指定 semantic.json。WMS_PGVECTOR_ENABLED=true 时优先读取环境变量。旧部署仍可通过显式 WMS_SEMANTIC_CONFIG 路径兼容历史 JSON。不要提交 backend/.env。

### 本地和线上切换

在 backend/.env 修改 WMS_EMBEDDING_PROVIDER 并重启 Agent。local 使用本机 Ollama，online 使用独立线上配置，仅切换向量和精排服务，不改变 DeepSeek。两套配置不会互相覆盖。切换前请暂停当前回填。启用线上后，检索问题会发送给配置的服务。线上需手动补齐，仅处理已发布且启用的切片，排除草稿和归档。仅使用已获数据授权的服务。

线上请填写 WMS_ONLINE_EMBEDDING_URL（完整 HTTPS 地址，支持 /v1 根路径或完整 /embeddings 路径）、WMS_ONLINE_EMBEDDING_MODEL 和 WMS_ONLINE_EMBEDDING_API_KEY。接口接受 OpenAI 格式 model、input 数组，按 index 返回 data[].embedding。输出必须是 1024 维，若模型原生 1024 维且不支持 dimensions 参数，可以留空 WMS_ONLINE_EMBEDDING_DIMENSIONS。线上批量大小不超过 8，超时单位秒。可选 WMS_ONLINE_RERANK_URL、WMS_ONLINE_RERANK_MODEL 和 WMS_ONLINE_RERANK_API_KEY。完整配置缺失时不会自动改用另一服务，问答可降级为 BM25。

切换后在知识中心 → 检索测试核对当前模式、模型名和覆盖率，按库点击补齐历史向量。切换回同一模型版本时复用原索引。密钥不要提交 Git。

### 本地参数

1. 本机 Ollama 使用 WMS_EMBEDDING_MODEL=qwen3-embedding:4b，WMS_EMBEDDING_URL=http://127.0.0.1:11434/v1/embeddings。Ollama 默认输出 2560 维，WMS_EMBEDDING_DIMENSIONS=1024 显式要求模型端输出 1024 维。仅接受 1024 维非零有限向量，拒绝静默截断。本地无需 API 密钥。
2. WMS_EMBEDDING_REVISION 对应模型摘要，更换权重时同步修改。编码器标识包含模型名、接口地址、本地路径、版本和显式维度，修改批次或超时不影响旧向量复用。WMS_EMBEDDING_BATCH_SIZE 为 1 至 8，当前 CPU 设 2。WMS_EMBEDDING_TIMEOUT 为秒，当前 180。
3. 可选 WMS_RERANK_URL 使用返回 results、index、relevance_score 的 rerank 接口，WMS_RERANK_MODEL 设置服务端名称。未配置时保留 RRF 顺序。WMS_EMBEDDING_API_KEY、WMS_RERANK_API_KEY 分别用于对应服务的 Bearer 认证。只使用获准处理切片和问题的服务。
4. 直接加载本地模型时清空对应 URL，设置 WMS_EMBEDDING_LOCAL_PATH 或 WMS_RERANK_LOCAL_PATH，安装 backend/requirements-local.txt。直接加载的模型须原生输出 1024 维。
5. 知识中心 → 检索测试可按库补齐历史向量。本地模式新上传、编辑或发布会触发向量化，若中断可继续。演练租户 sim37 的本地全库续跑脚本为 Backfill-Ollama.ps1，包含草稿和归档。Verify-Ollama.ps1 用已发布的入库订单规则检验召回。脚本使用本机登录凭据，不需要模型密钥。

## 检索与验证

正式问答按授权筛选启用库、live 版本和启用切片。BM25 按标题、章节、正文生成中文双字及英文词项。数据库各取最多 40 个关键词和向量候选，余弦距离上限 0.55，RRF 常数 60。最多 12 条交精排，前三条带父段上下文进入原有 DeepSeek 问答。无模型时只走 BM25。精排失败保留融合结果。版本对比仍在隔离的候选版本内运行，不能代替正式检索测试。

kb_embedding 存储向量及模型标识。kb_terms、kb_lengths 随正文写入更新。文本变化时触发器失效该片所有向量，旧 kb_vector_index 哈希数据不导入。HNSW 可用性验证不代表真实数据量下每次都由优化器选择该索引。

运行 Verify.ps1 进行演练账号查询，回填后可用下列语句核对。

```sql
SELECT model_name, encoder_id, vector_dims(embedding), count(*)
FROM kb_embedding GROUP BY 1,2,3;
```
