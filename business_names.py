# -*- coding: utf-8 -*-
"""业务名称配置（示例值入库 / 真实值外置）。

仓库内只保留脱敏示例值；本机真实业务名称放 local_business.json
（.gitignore 排除，不入库）。加载顺序：

  1. 环境变量 TAX_BUSINESS_EXAMPLE=1 → 强制示例值（单元测试用）
  2. local_business.json（程序目录 / EXE 同级）
  3. 内置示例值
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

_EXAMPLE: dict = {
    "company_full": "示例商业管理有限公司",
    "company_short": "示例",
    "books": ["示例分公司", "茶溪", "园洲", "金湾"],
}


def _app_dir() -> Path:
    """冻结模式取 EXE 同级目录，开发模式取本模块目录。"""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


def _load() -> tuple[dict, bool]:
    """返回 (档案字典, 是否示例模式)。"""
    if os.getenv("TAX_BUSINESS_EXAMPLE", "").strip().lower() in ("1", "true", "yes"):
        return dict(_EXAMPLE), True
    f = _app_dir() / "local_business.json"
    try:
        if f.exists():
            data = json.loads(f.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                merged = dict(_EXAMPLE)
                merged.update(data)
                return merged, False
    except Exception:
        pass
    return dict(_EXAMPLE), True


PROFILE, IS_EXAMPLE = _load()

#: 公司全称（用于报表/界面默认值）
COMPANY_FULL: str = PROFILE["company_full"]
#: 公司简称（用于文件名关键词匹配，如「<简称>12月税金底稿.xlsx」）
COMPANY_SHORT: str = PROFILE["company_short"]
#: 核算账簿名称列表（同一法人、合并申报）
BOOKS: list = list(PROFILE.get("books", []))
