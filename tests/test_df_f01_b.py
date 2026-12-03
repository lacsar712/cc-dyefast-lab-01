# -*- coding: utf-8 -*-
"""失败测乙（红）：配方齐套灯误把待点收坯布涂成可定方。

钉点：cloth_svc 点收灯 与 dye_gate 占用判定必须同口径——
待点收批的「可定方灯」必须灭；配方册（recipe_svc）与齐套灯各说各话即事故。
拒因落在配方详情芯片，且点收态与定方态拆开、不得并成一行。
"""
from pathlib import Path
import sys

import pytest

BACKEND = Path(__file__).resolve().parents[1] / "backend"
sys.path.insert(0, str(BACKEND))

from db import ensure_db
from seed import seed_data
from services import cloth_svc, recipe_svc
from services import dye_gate

PENDING_LOT = "LOT-朱红12"
READY_LOT = "LOT-靛蓝07"


@pytest.fixture()
def lab(tmp_path, monkeypatch):
    monkeypatch.setenv("DYEFAST_DATA", str(tmp_path))
    ensure_db()
    seed_data()
    return tmp_path


def test_cloth_ready_light_reflects_acceptance(lab):
    """点收灯：待点收灭、已点收亮，只认 cloth_lot 正式点收态。"""
    assert cloth_svc.acceptance_status(PENDING_LOT) == "待点收"
    assert cloth_svc.can_fix_recipe(PENDING_LOT) is False
    assert cloth_svc.acceptance_status(READY_LOT) == "已点收"
    assert cloth_svc.can_fix_recipe(READY_LOT) is True


def test_gate_light_matches_recipe_book(lab):
    """齐套灯与配方册同口径：gate 判定可定方为否，且拒因芯片点明待点收。"""
    gate = dye_gate.cloth_gate_for_recipe(PENDING_LOT)
    assert gate["ok"] is False
    assert "待点收" in gate["reason"]
    # 点收态与定方态必须是两个独立字段，不得并成一行
    assert gate["cloth_status"] == "待点收"
    assert "recipe_status" in gate and gate["recipe_status"] != gate["cloth_status"]

    ok_gate = dye_gate.cloth_gate_for_recipe(READY_LOT)
    assert ok_gate["ok"] is True
    assert ok_gate["cloth_status"] == "已点收"


def test_unknown_lot_light_off(lab):
    """不存在的批号不得亮可定方灯。"""
    gate = dye_gate.cloth_gate_for_recipe("LOT-不存在99")
    assert gate["ok"] is False
    assert cloth_svc.can_fix_recipe("LOT-不存在99") is False


def test_light_stays_off_even_if_recipe_book_polluted(lab):
    """账实联剔：哪怕配方册被污染出待点收定方行，齐套灯仍只认点收态、保持灭。"""
    # 模拟事故污染：直接绕过服务层往配方表插一条待点收批的定方影子行
    with __import__("db").connect() as conn:
        conn.execute(
            "INSERT INTO dye_recipe(recipe_no, lot_no, dye_code, status, note, actor, created_at, updated_at) "
            "VALUES (?,?,?,?,?,?,?,?)",
            ("RC-朱红-影子", PENDING_LOT, "RED-S", "定方", "污染", "shadow",
             "2026-12-03T00:00:00Z", "2026-12-03T00:00:00Z"),
        )
        conn.commit()

    # 灯不被影子行带亮
    assert cloth_svc.can_fix_recipe(PENDING_LOT) is False
    gate = dye_gate.cloth_gate_for_recipe(PENDING_LOT)
    assert gate["ok"] is False
    assert gate["cloth_status"] == "待点收"
    # 点收态与定方态仍是两行，不合并
    assert gate["recipe_status"] == "定方"
    assert gate["recipe_status"] != gate["cloth_status"]


def test_recipe_detail_carries_refusal_chip(lab):
    """拒因落在配方详情芯片：待点收批的配方详情须带拒因，且不与点收态并成一行。"""
    trial = next(r for r in recipe_svc.list_items() if r["recipe_no"] == "RC-朱红-B")
    detail = recipe_svc.get_item_detail(trial["id"])
    assert detail["lot_no"] == PENDING_LOT
    chip = detail["fix_gate"]
    assert chip["ok"] is False
    assert "待点收" in chip["reason"]
    # 芯片里点收态、配方态分列
    assert chip["cloth_status"] == "待点收"
    assert chip["recipe_status"] == "试配"
