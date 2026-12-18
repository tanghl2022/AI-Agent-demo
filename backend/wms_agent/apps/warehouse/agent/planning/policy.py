"""识别同时需要现场事实和制度解释的请求，不为每对能力定义工作流。"""
import re
from .contracts import KNOWLEDGE

POLICY = re.compile("制度|规程|规范|管理办法|操作流程|处理流程|知识库|审批|如何处理|怎么处理")
ORDER = re.compile("(?:出库|入库)订?单|发货单|收货单")
READ_APPROVAL = re.compile(r"(?:需要|需不需要|是否要|是否需|要不要|须|需|要|是否由)(?:由)?(?:主管|领导|经理|人工)?审批|审批(?:条件|依据|规定|制度|流程|规则)")


def mixed(text):
    """仅提供复合候选，范围及动作由候选绑定阶段再次校验。"""
    from .routing import TODAY, EQUIPMENT
    from ..order_inquiry import MATERIAL, POLICY as ORDER_POLICY, HOLD
    from ..capabilities.selector import material_goals
    if not POLICY.search(text):
        return False
    if not TODAY.search(text) and ORDER_POLICY.search(text) and (ORDER.search(text) or HOLD.search(text)):
        # 保留原有不限定日期的物料预占与出库缺口联合调查。
        return False
    return bool((TODAY.search(text) and (ORDER.search(text) or re.search("概览|运行情况|运营情况", text)))
                or (MATERIAL.search(text) and any(material_goals(text)) and not ORDER.search(text))
                or (EQUIPMENT.search(text) and re.search("当前|今天|状态|告警", text)))


def bind_policy(text, access, required, notes):
    if not mixed(text):
        return
    if not getattr(access, "rag", None):
        notes.append("当前未启用知识检索，未核实制度依据。")
    elif required or not notes:
        required.append(KNOWLEDGE)
