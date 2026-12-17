"""Fixed Java inventory view contracts. Exclude free text and personal fields."""
import re
from typing import Literal, get_args
import httpx

Kind = Literal["boxstock", "lotstock", "movements", "freezes"]
FIELDS = {
    "boxstock": ("料箱","分格","库位","批次","数量"),
    "lotstock": ("批次","数量","料箱数"),
    "movements": ("过账时间","单号","作业","批次","料箱","分格","作业数量","期初","期末","作业号"),
    "freezes": ("申请时间","编号","数量","状态"),
}


async def fetch_records(client, identity, kind, material, page):
    if (kind not in get_args(Kind) or not isinstance(material, str)
            or not re.fullmatch("[A-Za-z0-9_-]{1,64}", material)
            or type(page) is not int or not 1 <= page <= 100000):
        return {"success": False, "status": 400}
    try:
        response = await client.get("api/wms/records/" + kind, headers=identity,
                                    params={"material": material, "page": page})
        if response.status_code != 200:
            return {"success": False, "status": response.status_code}
        data = response.json()
        rows, more, warehouse = data["rows"], data["more"], data["warehouse"]
        if (not isinstance(warehouse, str) or not warehouse.strip() or type(more) is not bool
                or not isinstance(rows, list) or len(rows) > 20 or (more and len(rows) != 20)):
            raise ValueError
        clean = []
        for row in rows:
            if row["物料"] != material:
                raise ValueError
            item = {key: row[key] for key in FIELDS[kind]}
            for key, value in item.items():
                if key in {"数量","料箱数","作业数量","期初","期末"}:
                    if type(value) is not int:
                        raise ValueError
                elif value is not None and type(value) not in (str, int):
                    raise ValueError
            clean.append(item)
        return {"success": True, "data": dict(warehouse=warehouse, material=material, kind=kind,
                                               page=page, rows=clean, more=more)}
    except httpx.TimeoutException:
        return {"success": False, "error": "UPSTREAM_TIMEOUT"}
    except httpx.HTTPError:
        return {"success": False, "error": "UPSTREAM_UNAVAILABLE"}
    except (ValueError, TypeError, KeyError):
        return {"success": False, "error": "INVALID_RESPONSE"}
