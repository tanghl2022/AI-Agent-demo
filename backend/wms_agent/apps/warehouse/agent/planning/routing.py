"""识别复合目标、绑定范围并限制可选能力。"""
import re
from ..devices import CONTROL, IDENTIFIER
from ..order_inquiry import MATERIAL, release_simulation
from ..capabilities.selector import material_goals, multi_material_goal
from .contracts import VCS
from .policy import mixed, READ_APPROVAL, EXPLICIT, ORDER
from ...models.diagnosis import CUE_COUNT, MAX_CUE_LENGTH, MIN_DIAGNOSIS_CONFIDENCE


TODAY = re.compile("今天|今日|本日|当天")
WAREHOUSE = re.compile("仓库|本仓|全仓|仓储|库房|当前仓")
EQUIPMENT = re.compile("设备|堆垛机|输送线|传送带|活动告警|AGV|VCS|PLC", re.I)
IMPACT = re.compile("影响|导致|造成|拖慢|拖累|关联|原因|效率|为什么|是否有关")
JOIN = re.compile("顺便|同时|并且|另外|以及|再查|再看|还想|一起|[？?。；;，,]")


def grounded_pair(text, result):
    """模型必须给出两个独立原文片段。片段只用于核对，绝不作为工具参数。"""
    cues = result.diagnosis_cues
    if result.confidence < MIN_DIAGNOSIS_CONFIDENCE or len(cues) != CUE_COUNT:
        return None
    first, second = (cue.strip() for cue in cues)
    if not all(2 <= len(cue) <= MAX_CUE_LENGTH and cue in text for cue in (first, second)):
        return None
    if first in second or second in first:
        return None
    if not (text.index(first) + len(first) <= text.index(second)
            or text.index(second) + len(second) <= text.index(first)):
        return None
    return first, second


def grounded_goal(text, result):
    if not result.diagnosis_goal or not grounded_pair(text, result):
        return None
    # 设备类别不是单机编号，禁止由模型补造 ID。
    if result.diagnosis_goal == "device" and not IDENTIFIER.search(text):
        return None
    return result.diagnosis_goal.value


def material_pair(text, result):
    """双目标原文锚点只允许触发受限的物料视图选择，不直接授权任何动作。"""
    pair = grounded_pair(text, result)
    codes = MATERIAL.findall(text)
    return bool(pair and not result.diagnosis_goal and len(codes)==1
                and codes[0] == result.material_code and not IDENTIFIER.search(text)
                and all(not MATERIAL.search(cue) for cue in pair))


def requires_interpretation(text):
    """已识别单项时，若仍有独立子句或因果目标，交给模型核对完整意图。"""
    from ..daily import matches
    from ..devices import device_question

    text = text.strip().rstrip("？?。！!")
    # 多子句今日查询不能仅因一处命中知识词而截断业务目标。
    if release_simulation(text):
        return False
    if TODAY.search(text) and JOIN.search(text) and not CONTROL.search(text):
        return True
    if CONTROL.search(text) or not (matches(text) or device_question(text)):
        return False
    return bool(JOIN.search(text) or IMPACT.search(text) or "有关" in text)


def compound(text):
    from .handover import targets
    if targets(text):
        return True
    if EXPLICIT.match(text.strip()):
        return False
    if TODAY.search(text) and ORDER.search(text) and JOIN.search(text.rstrip("？?。！!")):
        return True
    if mixed(text) or multi_material_goal(text):
        return True
    device = EQUIPMENT.search(text) or IDENTIFIER.search(text)
    warehouse = TODAY.search(text) and WAREHOUSE.search(text)
    material = MATERIAL.search(text) and re.search("库存|库位|预占", text)
    if len(set(MATERIAL.findall(text)))>1 and "库存" in text:
        return True
    # 按独立业务维度计数，不枚举跨域配对。这里只判定是否需要规划。
    orders = set(ORDER.findall(text))
    operation = warehouse and re.search("概览|运行|整体|运营", text)
    if device and (warehouse or re.search("入库|出库|发货|收货",text)):
        return True
    if TODAY.search(text) and len(orders)>1:
        return True
    facets = (device,material,operation,orders and TODAY.search(text))
    return bool((device or JOIN.search(text.rstrip("？?。"))) and sum(map(bool,facets)) >= 2)


def order_filter(text, key):
    """Only share a modifier if it precedes a coordinated list of orders."""
    text = re.sub(r"(?:还)?没(?:有)?完成|尚未完成|未发完|未收完", "未完成", text)
    text = re.sub("入库单|收货单", "入库订单", text)
    text = re.sub("出库单|发货单", "出库订单", text)
    label = "入库订单" if key == "receipts" else "出库订单"
    each = re.split(r"[，,。；;？?]|顺便|同时|另外", text)
    fragment = next((part for part in each if label in part), "")
    if "入库订单" in fragment and "出库订单" in fragment:
        parts = re.split("和|与|以及|、", fragment)
        own = next((part for part in parts if label in part), "")
        if re.search("未完成|已完成|缺货|库存不足", own) or re.search("订单.*(?:未完成|已完成|缺货|库存不足)",fragment):
            fragment = own
    flag = re.search("未完成|已完成|缺货|库存不足", fragment)
    return " " + flag[0] if flag else ""


EXCLUSION = re.compile(r"(?:不要|不用|不需要|无需|别|不)(?:再)?(?:查|看|核对|查询)([^，,。；;？?]+)")


def _excluded_clause(clause):
    """单个否定子句的物料视图、收发方向和对应补查动作。"""
    from ..capabilities.selector import FACETS
    from ...models.diagnosis import FOLLOW_UP_READS
    blocked = {key for key, words in FACETS.items() if any(word in clause for word in words)}
    for action, spec in FOLLOW_UP_READS.items():
        alias = "收货" if spec.kind == "receipts" else "发货"
        if spec.direction in clause or alias in clause:
            blocked.update((action.value, spec.kind))
    return blocked


def excluded_reads(text):
    return set().union(*(_excluded_clause(clause) for clause in EXCLUSION.findall(text)))


def restrict_review(text, options):
    """只有明确对象才局部排除。范围不明确时不扩大读取。"""
    if re.search("只查|只要|仅查|仅看|只看|仅限", text):
        return {}
    for clause in EXCLUSION.findall(text):
        if not _excluded_clause(clause):
            return {}
    other = EXCLUSION.sub("", text)
    # 调查方法指令并不否定工具调用。无法确认的否定要求仍停止自动扩展。
    other = re.sub(r"(?:不要|不用|不需要|无需|别)(?:预先|事先|直接|先|提前)?(?:认定|假设|下结论|预设|猜测|猜想|猜|断定|凭空推断)", "", other)
    other = re.sub(r"排除[^，,。；;？?]*(?:可能性|假设|的可能|的原因)", "", other)
    if re.search("不要|不用|不需要|无需|别再|排除(?:查询|库存|预占|库位|入库|出库)", other):
        return {}
    blocked = excluded_reads(text)
    return {key: label for key, label in options.items()
            if key not in blocked}


def candidates(text, access, semantic_goal=None):
    choices, required, notes = [], [], []
    codes = set(MATERIAL.findall(text))
    ids = set(IDENTIFIER.findall(text.upper()))
    has_devices = EQUIPMENT.search(text) or ids
    unbound = IDENTIFIER.sub("", MATERIAL.sub("", text))
    if re.search(r"[0-9]|(?<![a-zA-Z])(?:OUT|IN|CK|PO|MV)-", unbound, re.I):
        return [], [], ["存在无法安全绑定的单号、日期或数量，请分开查询。"]
    if len(text) > 1200 or re.search(
            r"历史|上次|前日|昨日|明日|上季度|跨仓|各仓|所有仓|全部仓|其他仓|全公司|每个仓|号仓|WH[0-9]|昨天|昨日|前天|明天|上周|本周|月|季度|去年|最近|过去|近.{1,3}天|\d{4}[-年]",text,re.I):
        return [], [], ["请限定当前仓、今日业务或当前状态，其他日期和跨仓查询请分开提出。"]
    action = READ_APPROVAL.sub("", text)
    if CONTROL.search(text) or re.search("释放|冻结|解冻|扣减|过账|提交|审批|移库|确认出库|调整库存|发起调拨",action):
        return [], [], ["复合分析只读，不发送设备指令或办理库存操作。请单独说明查询目标。"]
    if semantic_goal:
        if (codes or len(ids) > 1 or bool(ids) != (semantic_goal == "device")
                or semantic_goal not in VCS
                or re.search("比较|制度|流程|知识库|/rag|操作方法", text)):
            return [], [], ["请确认是否需要核查当前仓今日作业与演练设备状态。"]
        required.append("warehouse")
        has_devices = True
    elif TODAY.search(text) and WAREHOUSE.search(text) and re.search("概览|运行|整体|情况|风险|怎么样|运营", text):
        required.append("warehouse")
    elif has_devices and re.search("效率|延误|延迟|影响|拖慢", text) and re.search("出库|发货|入库|收货",text):
        choices.append("warehouse")
    if re.search("入库订单|入库单|收货单",text):
        required.append("receipts")
    if re.search("出库订单|出库单|发货单",text):
        required.append("shipments")
    if codes:
        if len(codes)>1:
            if len(codes)>3 or re.search("库位|预占|批次|订单|流水|冻结",text):
                return [], [], ["多物料请求支持最多三种物料的库存查询，请将其他查询分开。"]
            required.append("stock")
        else:
            keys, _ = material_goals(text)
            required.extend(keys)
    blocked = excluded_reads(text)
    required = [key for key in required if key not in blocked]
    if has_devices:
        if len(ids)>1:
            notes.append("请一次指定一台设备或查询设备概览。")
        elif ids:
            required.append("device")
        else:
            if semantic_goal:
                required.append(semantic_goal)
            else:
                choices.extend(["devices","alarms"])
    if not access.documents and any(t in choices+required for t in ("warehouse","receipts","shipments","holds")):
        notes.append("当前未启用仓库单据查询。")
        choices = [k for k in choices if k!="warehouse"]
        required = [k for k in required if k not in {"warehouse","receipts","shipments","holds"}]
    if not access.investigation and any(k in required for k in ("stock","locations")):
        notes.append("当前未启用物料查询。")
        required = [k for k in required if k not in {"stock","locations"}]
    if not access.devices and VCS.intersection(choices+required):
        notes.append("当前未启用 VCS 设备演练，未取得现场设备数据。")
        choices = [k for k in choices if k not in VCS]
        required = [k for k in required if k not in VCS]
    return choices+required, required, notes


def omitted(state):
    """原文排除只做集合减法，始终叠加确定性否定规则。"""
    from ...models.diagnosis import FOLLOW_UP_READS
    from .contracts import LABELS
    blocked = excluded_reads(state["text"])
    for item in state.get("draft", {}).get("exclusions", ()):
        key, cue = item["capability"], item["cue"]
        if not cue.strip() or cue not in state["text"] or key not in LABELS:
            raise ValueError("无法确认排除项")
        blocked.add(key)
    blocked.update(action.value for action, spec in FOLLOW_UP_READS.items() if spec.kind in blocked)
    return blocked


def warehouse_anchor(state):
    """已绑定概览的原文片段可替代仓库关键词。保留日期、实体和范围核验。"""
    from ..daily import supported_scope
    cue = state.get("scopes", {}).get("warehouse", "")
    return bool(cue and cue in state["text"] and TODAY.search(cue)
                and not MATERIAL.search(cue) and (WAREHOUSE.search(cue) or supported_scope(cue)))
