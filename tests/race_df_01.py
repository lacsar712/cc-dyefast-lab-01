# -*- coding: utf-8 -*-
"""race_df_01 · 两路并发脚本打同一把定方占用锁。

用法：
    python tests/race_df_01.py
脚本自建临时库并播种，两名调液员（甲/乙）同时对同一已点收坯布批点定方。
事故态（未修）：两路都写进正式列 → 双成，脚本以非零码退出。
修复态：恰一成一拒，正式列仅一条定方 → 脚本退出 0。
"""
from __future__ import annotations

import os
import sys
import tempfile
import threading
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1] / "backend"
sys.path.insert(0, str(BACKEND))

# 仅在未被外部指定时自建临时库，保证可独立运行
os.environ.setdefault("DYEFAST_DATA", tempfile.mkdtemp(prefix="df_race_"))

from db import connect, ensure_db  # noqa: E402
from seed import seed_data  # noqa: E402
from services import recipe_svc  # noqa: E402

LOT = "LOT-靛蓝07"  # 已点收批：争用发生在两个合法定方请求之间


def _fixed_rows() -> list[dict]:
    with connect() as conn:
        return [dict(r) for r in conn.execute(
            "SELECT id, recipe_no, status FROM dye_recipe WHERE lot_no=? AND status='定方'", (LOT,)
        ).fetchall()]


def main() -> int:
    ensure_db()
    seed_data()
    barrier = threading.Barrier(2)
    results: list[dict] = []
    lock = threading.Lock()

    def worker(recipe_no: str, actor: str) -> None:
        barrier.wait()
        try:
            item = recipe_svc.create_item(
                {"recipe_no": recipe_no, "lot_no": LOT, "dye_code": "INDIGO-RACE", "status": "定方"},
                actor,
            )
            with lock:
                results.append({"actor": actor, "ok": True, "id": item["id"]})
        except ValueError as exc:
            with lock:
                results.append({"actor": actor, "ok": False, "reason": str(exc)})

    t1 = threading.Thread(target=worker, args=("RC-RACE-甲", "调液员甲"))
    t2 = threading.Thread(target=worker, args=("RC-RACE-乙", "调液员乙"))
    t1.start()
    t2.start()
    t1.join()
    t2.join()

    rows = _fixed_rows()
    race_rows = [r for r in rows if r["recipe_no"].startswith("RC-RACE-")]
    wins = [r for r in results if r["ok"]]
    print("并发结果:", results)
    print("同批定方正式行:", rows)

    # seed 自带 RC-靛蓝-A 一条基线；本次并发只允许再多恰好一条
    ok = len(wins) == 1 and len(race_rows) == 1 and len(results) == 2
    if ok:
        print("race_df_01 通过：恰一成一拒，定方唯一。")
        return 0
    print("race_df_01 失败：定方双成或结果异常。")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
