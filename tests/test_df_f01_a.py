# -*- coding: utf-8 -*-
"""失败测甲（红）：待点收坯布仍能写出定方，且正式列计数上涨。

钉点：recipe_svc 写口（create_item 与 update_status 两个入口都要挡）。
夹具事故批：seed 中的 LOT-朱红12（待点收，湿重未核）。
"""
from pathlib import Path
import sys

import pytest

BACKEND = Path(__file__).resolve().parents[1] / "backend"
sys.path.insert(0, str(BACKEND))

from db import ensure_db, connect, table_status_histogram
from seed import seed_data
from services import cloth_svc, recipe_svc

PENDING_LOT = "LOT-朱红12"
READY_LOT = "LOT-靛蓝07"


@pytest.fixture()
def lab(tmp_path, monkeypatch):
    monkeypatch.setenv("DYEFAST_DATA", str(tmp_path))
    ensure_db()
    seed_data()
    return tmp_path


def _fixed_count() -> int:
    return int(table_status_histogram("dye_recipe").get("定方", 0))


def _lot_fixed_rows(lot_no: str) -> list[dict]:
    with connect() as conn:
        return [dict(r) for r in conn.execute(
            "SELECT id, recipe_no, lot_no, status FROM dye_recipe "
            "WHERE lot_no=? AND status='定方'", (lot_no,)
        ).fetchall()]


def test_pending_lot_create_fixed_is_rejected(lab):
    """待点收坯布点定方：写口必须拒，正式列定方计数不得涨。"""
    assert next(c for c in cloth_svc.list_items() if c["lot_no"] == PENDING_LOT)["status"] == "待点收"
    before = _fixed_count()

    with pytest.raises(ValueError) as ei:
        recipe_svc.create_item(
            {
                "recipe_no": "RC-朱红-偷定方",
                "lot_no": PENDING_LOT,
                "dye_code": "RED-X",
                "status": "定方",
            },
            "调液员甲",
        )
    # 拒因芯片：必须点明待点收，配方详情能直接挂这枚芯片
    assert "待点收" in str(ei.value)

    assert _fixed_count() == before, "定方计数不得上涨"
    assert _lot_fixed_rows(PENDING_LOT) == [], "待点收批上不得出现任何定方正式行"
    # 坯布必须保持待点收，写口不得反向改点收态
    assert next(c for c in cloth_svc.list_items() if c["lot_no"] == PENDING_LOT)["status"] == "待点收"


def test_pending_lot_status_transition_to_fixed_is_rejected(lab):
    """状态旁路：挂在待点收批上的试配方，update_status 改成定方同样要拒。"""
    trial = next(r for r in recipe_svc.list_items() if r["recipe_no"] == "RC-朱红-B")
    before = _fixed_count()

    with pytest.raises(ValueError) as ei:
        recipe_svc.update_status(trial["id"], "定方", "调液员乙")
    assert "待点收" in str(ei.value)

    assert _fixed_count() == before
    still = recipe_svc.get_item(trial["id"])
    assert still["status"] == "试配", "被拒后原配方必须停在试配"
    assert next(c for c in cloth_svc.list_items() if c["lot_no"] == PENDING_LOT)["status"] == "待点收"


def test_pending_lot_trial_recipe_still_allowed(lab):
    """切口只挡待点收定方：待点收批挂试配不在禁止范围，试配仍可写。"""
    item = recipe_svc.create_item(
        {
            "recipe_no": "RC-朱红-再试配",
            "lot_no": PENDING_LOT,
            "dye_code": "RED-Y",
            "status": "试配",
        },
        "调液员甲",
    )
    assert item["id"] > 0 and item["status"] == "试配"
    assert _lot_fixed_rows(PENDING_LOT) == []


def test_ready_lot_fix_remains_allowed(lab):
    """已点收批的定方主链不能被误伤：定方仍可正常写入。"""
    before = _fixed_count()
    item = recipe_svc.create_item(
        {
            "recipe_no": "RC-靛蓝-补方",
            "lot_no": READY_LOT,
            "dye_code": "INDIGO-Z",
            "status": "定方",
        },
        "调液员甲",
    )
    assert item["status"] == "定方"
    assert _fixed_count() == before + 1
