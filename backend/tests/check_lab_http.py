"""Explicit smoke test against the local H2 lab. Uses the configured LLM."""
import json
import uuid

import httpx

BASE = "http://127.0.0.1:8010"
CASES = [
    ("/kb 锁库", ["FREEZE v1"]),
    ("/investigate MAT001 冻结", ["可用 100", "A-01", "FREEZE v1"]),
    ("MAT001被预占了多少", ["预占 20"]),
    ("查询制度 FREEZE", ["FREEZE v1"]),
    ("MAT001未来7天需要补多少货", ["建议补货 300", "最大缺口 50"]),
    ("查询MAT002补货建议及制度", ["最大缺口 15", "建议补货 0", "SUPPLY v2"]),
    ("为什么MAT002有100个库存却只有5个能用", ["可用 5，预占 80，冻结 15。", "[E1]"]),
]


def main():
    with httpx.Client(base_url=BASE, trust_env=False, timeout=80) as client:
        assert "wms-lab" in client.get("/").text
        for message, expected in CASES:
            response = client.post("/api/agent/chat/stream", headers={"Origin": BASE},
                json={"message": message, "conversationId": str(uuid.uuid4())})
            response.raise_for_status()
            events = [json.loads(line[6:]) for line in response.text.splitlines() if line.startswith("data: ")]
            answer = events[-1]["data"].get("answer", "")
            print(message, events[-1].get("status"), answer[:360])
            assert events[-1]["status"] == "SUCCESS"
            assert all(fragment in answer for fragment in expected) and "%" not in answer


if __name__ == "__main__":
    main()
