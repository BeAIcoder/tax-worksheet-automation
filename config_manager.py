# -*- coding: utf-8 -*-
"""
配置管理模块
提供安全的配置加载、验证和路径管理功能
"""

import json
import os
from pathlib import Path
from typing import Any, Dict, Optional

from app_paths import app_dir


class ConfigManager:
    """配置管理器"""

    def __init__(self, config_path: Optional[str] = None):
        if config_path is None:
            # 冻结模式: EXE同级目录; 开发模式: __file__同级
            config_path = str(app_dir() / 'config.json')
        self.config_path = Path(config_path)
        self.config = self._load_config()
    
    def _load_config(self) -> Dict[str, Any]:
        """加载配置文件"""
        if not self.config_path.exists():
            raise FileNotFoundError(f"配置文件不存在: {self.config_path}")
        
        try:
            with open(self.config_path, 'r', encoding='utf-8') as f:
                return json.load(f)
        except json.JSONDecodeError as e:
            raise ValueError(f"配置文件格式错误: {e}")
        except Exception as e:
            raise RuntimeError(f"加载配置文件失败: {e}")
    
    def get(self, key: str, default: Any = None) -> Any:
        """获取配置值"""
        keys = key.split('.')
        value = self.config
        try:
            for k in keys:
                value = value[k]
            return value
        except (KeyError, TypeError):
            return default
    
    def is_safe_path(self, base_path: str, target_path: str) -> bool:
        """
        验证路径安全性，防止路径遍历攻击

        Args:
            base_path: 基准路径
            target_path: 目标路径

        Returns:
            如果目标路径在基准路径下返回True，否则返回False
        """
        try:
            base = Path(base_path).resolve()
            target = Path(target_path).resolve()
            # 使用is_relative_to按路径组件比较，避免startswith的边界缺陷
            return target.is_relative_to(base)
        except Exception:
            # is_relative_to在Python<3.9不可用，fallback到startswith
            try:
                base = Path(base_path).resolve()
                target = Path(target_path).resolve()
                return str(target).startswith(str(base) + os.sep) or target == base
            except Exception:
                return False
    
    def check_file_access(self, file_path: str, mode: str = 'r') -> bool:
        """检查文件访问权限"""
        try:
            if mode == 'r':
                return os.access(file_path, os.R_OK)
            elif mode == 'w':
                return os.access(file_path, os.W_OK)
            return False
        except Exception:
            return False
    
    def validate_file(self, file_path: str, allowed_extensions: Optional[list] = None, max_size_mb: int = 100) -> bool:
        """验证文件"""
        try:
            path = Path(file_path)
            
            if not path.exists():
                return False
            
            if not path.is_file():
                return False
            
            if allowed_extensions:
                ext = path.suffix.lower()
                if ext not in allowed_extensions:
                    return False
            
            file_size_mb = path.stat().st_size / (1024 * 1024)
            if file_size_mb > max_size_mb:
                return False
            
            return True
        except Exception:
            return False
    
    def get_tax_rate(self, rate_name: str) -> float:
        """
        获取税率。
        如果配置中不存在该税率名，返回-1.0表示"未配置"，
        区分合法的0%税率（配置中明确为0）和未配置的税率。
        调用方应检查返回值<0时使用默认值（注意：合法0%返回0.0，不应替换）。
        """
        rates = self.get('tax_rates', {})
        if rate_name not in rates:
            return -1.0  # 未配置
        return float(rates[rate_name])
    
    def get_file_path(self, path_name: str) -> str:
        """获取文件路径"""
        paths = self.get('file_paths', {})
        return paths.get(path_name, '')
    
    def get_validation_config(self) -> Dict[str, Any]:
        """获取验证配置"""
        return self.get('validation', {})

    # ==================== 年度税种配置（annual 段，阶段B统一配置源） ====================
    # 由 annual/tax_core 的 ConfigManager 迁移而来；配置数据在 config.json 的 annual 段。

    def get_vat_rate(self, rate_type: str = 'general') -> float:
        """获取增值税税率 (annual.vat)"""
        rates = self.get('annual.tax_rates.vat.rates', {})
        return float(rates.get(rate_type, 0.13))

    def get_income_tax_rate(self, tax_type: str = 'standard') -> float:
        """获取企业所得税税率 (annual.income_tax)"""
        rates = self.get('annual.tax_rates.income_tax.rates', {})
        if tax_type in ('standard', 'high_tech'):
            return float(rates.get(tax_type, 0.25))
        return 0.25

    def get_small_micro_tax_rates(self) -> Dict[str, Any]:
        """获取小微企业分档税率"""
        return self.get('annual.tax_rates.income_tax.rates.small_micro', {})

    def get_surcharge_rate(self, surcharge_type: str, location_type: str = 'city') -> float:
        """获取附加税费率 (annual.surcharges)"""
        rates = self.get('annual.tax_rates.surcharges.rates', {})
        if surcharge_type == 'urban_construction':
            return float(rates.get('urban_construction', {}).get(location_type, 0.07))
        return float(rates.get(surcharge_type, 0.0))

    def get_stamp_duty_rate(self, contract_type: str) -> float:
        """获取印花税税率 (annual.stamp_duty)"""
        rates = self.get('annual.tax_rates.stamp_duty.rates', {})
        return float(rates.get(contract_type, 0.0))

    def get_deduction_limit(self, expense_type: str) -> Dict[str, Any]:
        """获取扣除限额配置 (annual.deduction_limits.limits)"""
        limits = self.get('annual.deduction_limits.limits', {})
        return limits.get(expense_type, {})

    def get_small_micro_policy(self) -> Dict[str, Any]:
        """获取小微企业优惠政策 (annual.small_micro_enterprise)"""
        return self.get('annual.small_micro_enterprise', {})

    def get_validation_rules(self) -> Dict[str, Any]:
        """获取年度验证规则 (annual.validation_rules)"""
        return self.get('annual.validation_rules', {})


# 全局配置管理器实例
_config_manager: Optional[ConfigManager] = None
_config_lock = __import__('threading').Lock()


def get_config_manager(config_path: Optional[str] = None) -> ConfigManager:
    """获取全局配置管理器实例（R22修复：加锁防止竞态条件）"""
    global _config_manager
    if _config_manager is None:
        with _config_lock:
            # 双重检查，避免两个线程都通过第一次检查
            if _config_manager is None:
                _config_manager = ConfigManager(config_path)
    return _config_manager


if __name__ == '__main__':
    print("配置管理模块测试")
    try:
        config = get_config_manager()
        print(f"城市维护建设税税率: {config.get_tax_rate('city_maintenance')}")
        print(f"验证配置: {config.get_validation_config()}")
        print("✅ 配置管理模块加载成功")
    except Exception as e:
        print(f"❌ 配置管理模块加载失败: {e}")
