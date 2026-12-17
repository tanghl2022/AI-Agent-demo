from evaluations.regressions import evaluate, replay


def test_regressions():
    assert all(r["passed"] for r in evaluate())


def test_missing_or_forbidden_detected():
    row=replay(dict(id="test",text="查 MAT001 库存流水和库位",intent="COMPOUND_READ",
                    required=["fake"], forbidden=["locations"]))
    assert not row["passed"] and row["missing"]==["fake"] and row["forbidden"]==["locations"]
