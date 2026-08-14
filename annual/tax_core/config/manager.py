# -*- coding: utf-8 -*-
"""
配置管理模块
负责读取、验证和管理税务配置参数
"""

import json
import os
import threading
from typing import Dict, Any, Optional
from pathlib import Path
import logging
from annual.tax_core.exceptions import ConfigurationError, ValidationError
from annual.tax_core.config.validator import verify_config_integrity

logger = logging.getLogger(__name__)


class ConfigManager:
    """
    配置管理器类
    负责加载和管理税务计算相关配置
    
    使用多实例单例模式：每个配置文件路径对应一个单例实例
    """
    
    _instances: Dict[str, 'ConfigManager'] = {}
    _lock = threading.Lock()
    
    def __new__(cls, config_path: Optional[str] = None):
        if config_path is None:
            instance_key = 'default'
        else:
            instance_key = str(Path(config_path).resolve())
        
        if instance_key in cls._instances:
            return cls._instances[instance_key]
        
        with cls._lock:
            if instance_key not in cls._instances:
                instance = super().__new__(cls)
                instance._initialized = False
                instance._instance_key = instance_key
                cls._instances[instance_key] = instance
                logger.debug("创建新的ConfigManager实例: %s", instance_key)
        
        return cls._instances[instance_key]
    
    def __init__(self, config_path: Optional[str] = None):
        """
        初始化配置管理器
        
        Args:
            config_path: 配置文件路径，默认使用内置配置文件
        """
        # 如果已经初始化，直接返回
        if self._initialized:
            return
        
        # 确定配置文件路径
        if config_path is None:
            current_dir = Path(__file__).parent
            config_path = current_dir / 'defaults.json'
        
        self.config_path = Path(config_path)
        self._config: Optional[Dict[str, Any]] = None
        
        # 加载配置
        self._load_config()
        
        # 标记为已初始化
        self._initialized = True
        logger.info("ConfigManager初始化完成: %s", self.config_path)
    
    def _load_config(self) -> None:
        """
        加载配置文件
        
        Raises:
            ConfigurationError: 配置文件不存在或格式错误
        """
        if not self.config_path.exists():
            raise ConfigurationError(
                f"配置文件不存在: {self.config_path}",
                config_key='config_path',
                config_value=str(self.config_path)
            )
        
        try:
            with open(self.config_path, 'r', encoding='utf-8') as f:
                self._config = json.load(f)
            logger.debug("成功加载配置文件: %s", self.config_path)
        except json.JSONDecodeError as e:
            raise ConfigurationError(
                f"配置文件格式错误: {e.msg}",
                config_key='config_file',
                config_value=str(self.config_path)
            )
        except Exception as e:
            raise ConfigurationError(
                f"读取配置文件失败: {str(e)}",
                config_key='config_file',
                config_value=str(self.config_path)
            )
        
        # 验证配置
        if not verify_config_integrity(str(self.config_path)):
            logger.warning("配置文件完整性校验未通过，将继续使用但建议检查配置文件")
        self._validate_config()
    
    def _validate_config(self) -> None:
        """
        验证配置文件的完整性和有效性
        
        Raises:
            ConfigurationError: 配置验证失败
        """
        if self._config is None:
            raise ConfigurationError("配置未加载")
        
        # 验证必填字段
        required_keys = ['tax_rates', 'deduction_limits']
        for key in required_keys:
            if key not in self._config:
                raise ConfigurationError(
                    f"配置文件缺少必要字段: {key}",
                    config_key=key
                )
        
        # 验证税率配置
        self._validate_tax_rates()
        
        # 验证扣除限额配置
        self._validate_deduction_limits()
        
        logger.debug("配置验证通过")
    
    def _validate_tax_rates(self) -> None:
        """验证税率配置"""
        tax_rates = self._config.get('tax_rates', {})
        
        # 验证增值税税率
        if 'vat' in tax_rates:
            vat_rates = tax_rates['vat'].get('rates', {})
            for rate_type, rate in vat_rates.items():
                if not isinstance(rate, (int, float)):
                    raise ConfigurationError(
                        f"增值税税率必须是数值: {rate_type}={rate}",
                        config_key=f'tax_rates.vat.rates.{rate_type}',
                        config_value=rate
                    )
                if not 0 <= rate <= 1:
                    raise ConfigurationError(
                        f"增值税税率必须在0-1之间: {rate_type}={rate}",
                        config_key=f'tax_rates.vat.rates.{rate_type}',
                        config_value=rate
                    )
        
        # 验证企业所得税税率
        if 'income_tax' in tax_rates:
            income_rates = tax_rates['income_tax'].get('rates', {})
            for rate_type in ['standard', 'high_tech']:
                if rate_type in income_rates:
                    rate = income_rates[rate_type]
                    if not isinstance(rate, (int, float)):
                        raise ConfigurationError(
                            f"企业所得税税率必须是数值: {rate_type}={rate}",
                            config_key=f'tax_rates.income_tax.rates.{rate_type}',
                            config_value=rate
                        )
                    if not 0 <= rate <= 1:
                        raise ConfigurationError(
                            f"企业所得税税率必须在0-1之间: {rate_type}={rate}",
                            config_key=f'tax_rates.income_tax.rates.{rate_type}',
                            config_value=rate
                        )
        
        # 验证附加税率
        if 'surcharges' in tax_rates:
            surcharge_rates = tax_rates['surcharges'].get('rates', {})
            for surcharge_type, rate in surcharge_rates.items():
                if isinstance(rate, dict):
                    # 城建税等有多个地区税率
                    for location, location_rate in rate.items():
                        if not isinstance(location_rate, (int, float)):
                            raise ConfigurationError(
                                f"附加税率必须是数值: {surcharge_type}.{location}={location_rate}",
                                config_key=f'tax_rates.surcharges.rates.{surcharge_type}.{location}',
                                config_value=location_rate
                            )
                        if not 0 <= location_rate <= 1:
                            raise ConfigurationError(
                                f"附加税率必须在0-1之间: {surcharge_type}.{location}={location_rate}",
                                config_key=f'tax_rates.surcharges.rates.{surcharge_type}.{location}',
                                config_value=location_rate
                            )
                elif isinstance(rate, (int, float)):
                    if not 0 <= rate <= 1:
                        raise ConfigurationError(
                            f"附加税率必须在0-1之间: {surcharge_type}={rate}",
                            config_key=f'tax_rates.surcharges.rates.{surcharge_type}',
                            config_value=rate
                        )
    
    def _validate_deduction_limits(self) -> None:
        """验证扣除限额配置"""
        deduction_limits = self._config.get('deduction_limits', {})
        limits = deduction_limits.get('limits', {})
        
        for expense_type, limit_config in limits.items():
            if isinstance(limit_config, dict):
                # 验证rate字段
                if 'rate' in limit_config:
                    rate = limit_config['rate']
                    if not isinstance(rate, (int, float)):
                        raise ConfigurationError(
                            f"扣除比例必须是数值: {expense_type}.rate={rate}",
                            config_key=f'deduction_limits.limits.{expense_type}.rate',
                            config_value=rate
                        )
                    if not 0 <= rate <= 1:
                        raise ConfigurationError(
                            f"扣除比例必须在0-1之间: {expense_type}.rate={rate}",
                            config_key=f'deduction_limits.limits.{expense_type}.rate',
                            config_value=rate
                        )
                
                # 验证rate1, rate2字段
                for rate_key in ['rate1', 'rate2']:
                    if rate_key in limit_config:
                        rate = limit_config[rate_key]
                        if not isinstance(rate, (int, float)):
                            raise ConfigurationError(
                                f"扣除比例必须是数值: {expense_type}.{rate_key}={rate}",
                                config_key=f'deduction_limits.limits.{expense_type}.{rate_key}',
                                config_value=rate
                            )
                        if not 0 <= rate <= 1:
                            raise ConfigurationError(
                                f"扣除比例必须在0-1之间: {expense_type}.{rate_key}={rate}",
                                config_key=f'deduction_limits.limits.{expense_type}.{rate_key}',
                                config_value=rate
                            )
    
    def get_vat_rate(self, rate_type: str = 'general') -> float:
        """
        获取增值税税率
        
        Args:
            rate_type: 税率类型 (general/simplified/small_scale)
            
        Returns:
            float: 增值税税率
        """
        return self._config['tax_rates']['vat']['rates'].get(rate_type, 0.13)
    
    def get_income_tax_rate(self, tax_type: str = 'standard') -> float:
        """
        获取企业所得税税率
        
        Args:
            tax_type: 税率类型 (standard/high_tech)
            
        Returns:
            float: 企业所得税税率
        """
        rates = self._config['tax_rates']['income_tax']['rates']
        if tax_type in ['standard', 'high_tech']:
            return rates.get(tax_type, 0.25)
        return 0.25
    
    def get_small_micro_tax_rates(self) -> Dict[str, Any]:
        """
        获取小微企业分档税率
        
        Returns:
            dict: 小微企业税率配置
        """
        return self._config['tax_rates']['income_tax']['rates']['small_micro']
    
    def get_surcharge_rate(self, surcharge_type: str, location_type: str = 'city') -> float:
        """
        获取附加税费率
        
        Args:
            surcharge_type: 附加税类型 (urban_construction/education_surcharge/local_education_surcharge)
            location_type: 地区类型 (city/county/town)，仅城建税需要
            
        Returns:
            float: 附加税费率
        """
        rates = self._config['tax_rates']['surcharges']['rates']
        
        if surcharge_type == 'urban_construction':
            return rates['urban_construction'].get(location_type, 0.07)
        else:
            return rates.get(surcharge_type, 0.0)
    
    def get_stamp_duty_rate(self, contract_type: str) -> float:
        """
        获取印花税税率
        
        Args:
            contract_type: 合同类型
            
        Returns:
            float: 印花税税率
        """
        return self._config['tax_rates']['stamp_duty']['rates'].get(contract_type, 0.0)
    
    def get_deduction_limit(self, expense_type: str) -> Dict[str, Any]:
        """
        获取扣除限额配置
        
        Args:
            expense_type: 费用类型
            
        Returns:
            dict: 扣除限额配置
        """
        limits = self._config['deduction_limits']['limits']
        return limits.get(expense_type, {})
    
    def get_small_micro_policy(self) -> Dict[str, Any]:
        """
        获取小微企业优惠政策配置
        
        Returns:
            dict: 小微企业优惠政策
        """
        return self._config.get('small_micro_enterprise', {})
    
    def get_validation_rules(self) -> Dict[str, Any]:
        """
        获取验证规则配置
        
        Returns:
            dict: 验证规则
        """
        return self._config.get('validation_rules', {})
    
    def reload_config(self, config_path: Optional[str] = None) -> None:
        """
        重新加载配置文件
        
        Args:
            config_path: 新的配置文件路径（可选）
        """
        if config_path:
            # 如果提供了新路径，更新路径
            self.config_path = Path(config_path)
            logger.info("配置路径更新为: %s", self.config_path)
        
        # 清空当前配置
        self._config = None
        
        # 重新加载
        self._load_config()
        
        logger.info("配置重新加载完成")
    
    def get_config(self) -> Dict[str, Any]:
        """
        获取完整配置的副本
        
        Returns:
            dict: 完整配置字典的副本
        """
        if self._config is None:
            raise ConfigurationError("配置未加载")
        return self._config.copy()
    
    @staticmethod
    def validate_numeric_field(value: Any, field_name: str) -> float:
        """
        验证数值字段
        
        Args:
            value: 字段值
            field_name: 字段名称
            
        Returns:
            float: 验证后的数值
            
        Raises:
            ValueError: 数值无效时抛出异常
        """
        if value is None:
            return 0.0
        
        try:
            if isinstance(value, str):
                value = value.strip().replace(',', '').replace(' ', '')
                if value == '':
                    return 0.0
            return float(value)
        except (ValueError, TypeError):
            raise ValueError(f"字段 '{field_name}' 的值无效: {value}")
    
    @staticmethod
    def validate_required_fields(data: Dict[str, Any], required_fields: list) -> None:
        """
        验证必填字段
        
        Args:
            data: 数据字典
            required_fields: 必填字段列表
            
        Raises:
            ValueError: 缺少必填字段时抛出异常
        """
        missing_fields = []
        for field in required_fields:
            if field not in data or data[field] is None:
                missing_fields.append(field)
        
        if missing_fields:
            raise ValueError(f"缺少必填字段: {', '.join(missing_fields)}")
