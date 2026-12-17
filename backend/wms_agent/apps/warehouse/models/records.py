"""库存记录的应用端契约。与独立 MCP 服务通过协议测试校验一致性。"""
RECORDS_BINDING = "records"
TOPICS = {"料箱分格": "boxstock", "料箱库存": "boxstock", "批次库存": "lotstock",
          "库存流水": "movements", "冻结申请记录": "freezes", "冻结记录": "freezes"}
MATERIAL_PATTERN = r"[A-Za-z0-9_-]{1,64}"
MAX_PAGE = 100000
