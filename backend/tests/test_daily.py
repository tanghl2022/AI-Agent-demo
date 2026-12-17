from datetime import date
from unittest.mock import AsyncMock
from wms_agent.apps.warehouse.agent.daily import matches, overview


def test_daily_route():
    assert matches("帮我分析一下今天仓库的运行情况，看看有没有需要我重点关注的问题。")
    assert matches("今日全仓运营概览")
    assert not matches("今天仓库 MAT002 情况")
    assert not matches("所有仓库今天运行情况")


async def test_overview_partial():
    async def read(kind, filters):
        if kind=="counts":
            raise TimeoutError()
        return dict(success=True,data=dict(day=str(date.today()),warehouse="W",rows=[],total=0))
    reader=AsyncMock(side_effect=read)
    result=await overview(reader,"W",[])
    assert result["status"]=="PARTIAL"
    assert "今日入库 0 行" in result["answer"] and "未取得数据：今日盘点差异" in result["answer"]
    assert not any(c.args[0]=="transferlog" for c in reader.await_args_list)
    assert reader.await_count==7
