#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
统一路径解析模块

解决PyInstaller冻结模式下 Path(__file__).parent 指向临时目录的问题。
- app_dir(): 用户可读写目录（EXE同级 / 开发时__file__同级）
- resource_path(): 打包只读资源路径（_MEIPASS / 开发时__file__同级）
- get_base_dir(): 数据根目录（2026年/，EXE同级往上找 / 开发时__file__上三级）
"""

import sys
from pathlib import Path


def is_frozen() -> bool:
    """是否为PyInstaller冻结模式"""
    return getattr(sys, 'frozen', False)


def app_dir() -> Path:
    """
    用户可读写、持久化的目录。
    - 冻结模式：EXE所在目录（用户可在此放config.json等可修改文件）
    - 开发模式：__file__所在目录（01/自动化工具/）
    """
    if is_frozen():
        return Path(sys.executable).parent
    return Path(__file__).parent


def resource_path(rel: str = '') -> Path:
    """
    打包进EXE的只读资源路径。
    - 冻结模式：sys._MEIPASS（临时解压目录，含--add-data打包的资源）
    - 开发模式：__file__所在目录
    """
    base = getattr(sys, '_MEIPASS', str(Path(__file__).parent))
    return Path(base) / rel if rel else Path(base)


def get_base_dir() -> Path:
    """
    数据根目录（2026年/，包含01-08月份数据目录）。
    - 冻结模式：EXE所在目录（假设用户把EXE放在2026年/下，或通过GUI选择）
    - 开发模式：__file__.parent.parent.parent（自动化工具→01→2026年）
    """
    if is_frozen():
        # EXE模式：优先用EXE同级目录作为数据根目录
        return Path(sys.executable).parent
    # 开发模式：自动化工具 → 01 → 2026年
    return Path(__file__).parent.parent.parent


def get_output_dir() -> Path:
    """
    输出目录（生成的底稿等）。
    - 冻结模式：EXE同级/生成的底稿/
    - 开发模式：__file__同级/生成的底稿/
    """
    out = app_dir() / '生成的底稿'
    out.mkdir(parents=True, exist_ok=True)
    return out
