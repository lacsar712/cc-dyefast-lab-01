# -*- coding: utf-8 -*-
"""争用失败测（红）：两名调液员同时给同一坯布批定方，禁止双成。

钉点：dye_gate 占用锁。两路并发脚本 race_df_01 打同一把按坯布批指纹的锁，
只允许一路成功写定方，另一路必须拒回刷；禁止同窗并写两份定方。
"""
from pathlib import Path
import sys
import threading

import pytest

BACKEND = Path(__file__).resolve().parents[1] / "backend"
sys.path.insert(0, str(BACKEND))

from db import ensure_db, connect
from seed import seed_data
from services import recipe_svc
from services import dye_gate

READY_LOT = "LOT-靛蓝07"  # 已点收，可定方；争用发生在两个合法定方请求之间


@pytest.fixture()
def lab(tmp_path, monkeypatch):
    monkeypatch.setenv("DYEFAST_DATA", str(tmp_path))
    ensure_db()
    seed_data()
    return tmp_path


def _fixed_rows(lot_no: str) -> list[dict]:
    with connect() as conn:
        return [dict(r) for r in conn.execute(
            "SELECT id, recipe_no, status FROM dye_recipe WHERE lot_no=? AND status='定方'", (lot_no,)
        ).fetchall()]


def test_concurrent_fix_only_one_wins(lab):
    """两路并发定方同一批：恰一成一拒，正式列只新增一条定方。"""
    barrier = threading.Barrier(2)
    outcomes: list[dict] = []
    out_lock = threading.Lock()

    def worker(recipe_no: str, actor: str) -> None:
        barrier.wait()  # 尽量让两写口同时撞锁
        try:
            item = recipe_svc.create_item(
                {"recipe_no": recipe_no, "lot_no": READY_LOT, "dye_code": "INDIGO-R", "status": "定方"},
                actor,
            )
            with out_lock:
                outcomes.append({"actor": actor, "ok": True, "id": item["id"]})
        except ValueError as exc:
            with out_lock:
                outcomes.append({"actor": actor, "ok": False, "reason": str(exc)})

    t1 = threading.Thread(target=worker, args=("RC-并发-甲", "调液员甲"))
    t2 = threading.Thread(target=worker, args=("RC-并发-乙", "调液员乙"))
    t1.start(); t2.start()
    t1.join(); t2.join()

    wins = [o for o in outcomes if o["ok"]]
    loses = [o for o in outcomes if not o["ok"]]
    assert len(wins) == 1, f"必须恰有一路定方成功，实际成功：{outcomes}"
    assert len(loses) == 1, f"必须恰有一路被拒，实际：{outcomes}"
    # 被拒一路的回刷拒因要能点明占用/待点收语义
    assert "占用" in loses[0]["reason"] or "待点收" in loses[0]["reason"]

    rows = _fixed_rows(READY_LOT)
    race_rows = [r for r in rows if r["recipe_no"].startswith("RC-并发-")]
    # seed 自带 RC-靛蓝-A 一条定方；本次并发只允许再多恰好一条
    assert len(race_rows) == 1, f"同批并发定方正式行必须唯一，实际：{rows}"
    assert len(rows) == 2, f"含 seed 基线在内定方行数异常：{rows}"
    assert race_rows[0]["recipe_no"] in ("RC-并发-甲", "RC-并发-乙")


def test_fix_lock_is_keyed_by_lot_fingerprint(lab):
    """占用锁按坯布批指纹：锁登记后同批再定方必拒，不影响别的已点收批。"""
    first = recipe_svc.create_item(
        {"recipe_no": "RC-锁-首", "lot_no": READY_LOT, "dye_code": "INDIGO-1", "status": "定方"},
        "调液员甲",
    )
    assert first["status"] == "定方"
    assert dye_gate.fix_lock_held(READY_LOT) is True

    # 同批第二个定方，即使换 recipe_no 也必须被锁挡下
    with pytest.raises(ValueError):
        recipe_svc.create_item(
            {"recipe_no": "RC-锁-再", "lot_no": READY_LOT, "dye_code": "INDIGO-2", "status": "定方"},
            "调液员乙",
        )

    # 别的已点收批不受这把锁影响
    other = recipe_svc.create_item(
        {"recipe_no": "RC-秋香-补", "lot_no": "LOT-秋香03", "dye_code": "OLIVE-9", "status": "定方"},
        "调液员甲",
    )
    assert other["status"] == "定方"
    assert dye_gate.fix_lock_held("LOT-秋香03") is True


def test_pending_lot_never_acquires_fix_lock(lab):
    """待点收批连占用锁都拿不到：锁账册里不得登记待点收指纹。"""
    with pytest.raises(ValueError):
        recipe_svc.create_item(
            {"recipe_no": "RC-朱红-抢锁", "lot_no": "LOT-朱红12", "dye_code": "RED-1", "status": "定方"},
            "调液员甲",
        )
    assert dye_gate.fix_lock_held("LOT-朱红12") is False
