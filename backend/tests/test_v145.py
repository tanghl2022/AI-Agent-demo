from wms_agent.apps.warehouse.agent.planning.investigation_skills import choices, decision_prompt


def test_progressive_handover_reference():
    options = choices(["open_outbound"], "发货")
    brief = decision_prompt(options, "发货")
    detail = decision_prompt(options, "交接核对")
    assert "停止条件" in brief and "子任务" not in brief
    assert "子任务" in detail and "上架任务" not in detail
    assert len(brief) < len(detail)
