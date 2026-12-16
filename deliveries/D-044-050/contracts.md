前端 GET /api/system/documents/{kind}，Agent 调用 wms_documents → GET /api/wms/documents/{kind}。返回 total、rows、summary、day、warehouse。权限 inventory:read，调拨额外限制来源仓及授权。
