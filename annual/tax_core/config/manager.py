# -*- coding: utf-8 -*-
"""
统一配置管理（阶段B）
自 v6.2 根 config_manager.py 重导出，单一 ConfigManager 实现、单一 config.json 配置源。
年度配置（tax_rates/deduction_limits/small_micro_enterprise/validation_rules）位于 config.json 的 annual 段。
"""
from config_manager import ConfigManager, get_config_manager

__all__ = ["ConfigManager", "get_config_manager"]
