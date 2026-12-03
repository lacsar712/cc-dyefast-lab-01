# -*- coding: utf-8 -*-
"""测试隔离：每个用例钉到独立临时库。

db.py 的库路径惰性求值（连接时按当前 DYEFAST_DATA 现算），
因此用例内 monkeypatch DYEFAST_DATA 即可即时切换，无需 reload 模块。
此处仅在收集阶段预置一个可写默认目录，避免 import 时落到不可写的 /data。
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1] / "backend"
sys.path.insert(0, str(BACKEND))

_DEFAULT = Path(__file__).resolve().parent / ".df_test_default"
_DEFAULT.mkdir(parents=True, exist_ok=True)
os.environ.setdefault("DYEFAST_DATA", str(_DEFAULT))
