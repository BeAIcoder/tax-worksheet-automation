#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
统一日志配置模块
为核心模块提供 logging 替代 print，支持日志分级和文件输出。

R30增强：DEBUG日志功能
  - RotatingFileHandler：日志文件自动轮转(10MB×5份)，防止无限增长
  - DEBUG级别切换：通过环境变量TAX_DEBUG=1或参数启用DEBUG日志
  - 日志文件位置：app_dir()/logs/tax_tool.log（EXE同级/logs/目录）

用法:
  from log_config import get_logger
  logger = get_logger(__name__)
  logger.info("信息")
  logger.debug("调试信息（DEBUG级别时显示）")

启用DEBUG:
  set TAX_DEBUG=1          # 环境变量启用
  # 或在代码中:
  setup_logging(level=logging.DEBUG)
"""

import logging
import logging.handlers
import os
import sys
from pathlib import Path

# 日志格式
LOG_FORMAT = '%(asctime)s [%(levelname)s] %(name)s: %(message)s'
DATE_FORMAT = '%Y-%m-%d %H:%M:%S'

# DEBUG日志格式（含文件名和行号，方便定位bug）
DEBUG_FORMAT = '%(asctime)s [%(levelname)s] %(name)s (%(filename)s:%(lineno)d): %(message)s'

# 是否已初始化
_initialized = False

# 默认日志文件路径（EXE同级或脚本同级的logs/目录）
def _default_log_file():
    """获取默认日志文件路径"""
    try:
        from app_paths import app_dir
        return app_dir() / "logs" / "tax_tool.log"
    except Exception:
        return Path("logs") / "tax_tool.log"


def _is_debug_enabled():
    """检查是否启用了DEBUG模式（环境变量TAX_DEBUG=1）"""
    return os.environ.get('TAX_DEBUG', '').lower() in ('1', 'true', 'yes', 'on')


def setup_logging(level=None, log_file=None, enable_debug=None):
    """
    初始化日志系统。

    Args:
        level: 日志级别（默认INFO，若TAX_DEBUG=1则用DEBUG）
        log_file: 日志文件路径（可选，默认在app_dir()/logs/tax_tool.log，
                  使用RotatingFileHandler自动轮转10MB×5份）
        enable_debug: 强制启用DEBUG（None=自动检测TAX_DEBUG环境变量）

    R30增强：
        - log_file改用RotatingFileHandler(maxBytes=10MB, backupCount=5)
        - DEBUG模式下日志格式含文件名和行号
        - 默认日志路径在app_dir()/logs/下，方便EXE用户找到
    """
    global _initialized
    if _initialized:
        return
    _initialized = True

    # 确定日志级别
    if enable_debug is None:
        enable_debug = _is_debug_enabled()
    if level is None:
        level = logging.DEBUG if enable_debug else logging.INFO
    # 支持字符串级别（如"WARNING"）
    if isinstance(level, str):
        level = getattr(logging, level.upper(), logging.INFO)

    # 确定日志格式（DEBUG模式含文件名行号）
    fmt = DEBUG_FORMAT if (enable_debug or level <= logging.DEBUG) else LOG_FORMAT

    root = logging.getLogger()
    root.setLevel(level)

    # 控制台处理器
    console = logging.StreamHandler(sys.stdout)
    console.setLevel(level)
    console.setFormatter(logging.Formatter(fmt, DATE_FORMAT))
    root.addHandler(console)

    # 文件处理器（RotatingFileHandler，R30增强：自动轮转防无限增长）
    if log_file is None:
        log_file = _default_log_file()
    if log_file:
        try:
            log_path = Path(log_file)
            log_path.parent.mkdir(parents=True, exist_ok=True)
            file_handler = logging.handlers.RotatingFileHandler(
                str(log_path),
                maxBytes=10 * 1024 * 1024,   # 10MB
                backupCount=5,                # 保留5个历史文件
                encoding='utf-8'
            )
            file_handler.setLevel(level)
            file_handler.setFormatter(logging.Formatter(fmt, DATE_FORMAT))
            root.addHandler(file_handler)
        except Exception as e:
            # 日志文件创建失败不应阻断主流程
            sys.stderr.write(f"⚠️  日志文件创建失败({e})，仅输出到控制台\n")


def get_logger(name: str) -> logging.Logger:
    """
    获取命名 logger。首次调用时自动初始化日志系统。

    Args:
        name: 模块名（通常传 __name__）

    Returns:
        logging.Logger 实例
    """
    if not _initialized:
        setup_logging()
    return logging.getLogger(name)


def get_log_file_path():
    """获取当前日志文件路径（供GUI显示或用户查看）"""
    return _default_log_file()


if __name__ == '__main__':
    # 自测
    logger = get_logger('test')
    logger.debug("调试信息（默认不显示，需TAX_DEBUG=1）")
    logger.info("信息")
    logger.warning("警告")
    logger.error("错误")
    print(f"✅ 日志模块正常工作")
    print(f"   日志文件: {get_log_file_path()}")
    print(f"   DEBUG模式: {'启用' if _is_debug_enabled() else '未启用（set TAX_DEBUG=1启用）'}")
