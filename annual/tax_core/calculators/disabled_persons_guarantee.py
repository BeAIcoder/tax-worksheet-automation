# -*- coding: utf-8 -*-
# 【自动生成】由 税金底稿/sync_tax_core.py 从 税金底稿自动填报/tax_core 同步，禁止手改。
# 修改计算逻辑请改权威源后重新执行同步脚本。
"""
残疾人就业保障金计算模块
提供残保金的计算功能
"""

from decimal import Decimal
from typing import Dict, Any, Optional
import logging
from annual.tax_core.config.manager import ConfigManager
from annual.tax_core.exceptions import ValidationError


logger = logging.getLogger(__name__)


class DisabledPersonsGuarantee:
    """
    残疾人就业保障金计算器
    计算企业应缴纳的残保金
    """

    def __init__(self, config_path: Optional[str] = None, config_manager: Optional[ConfigManager] = None):
        """
        初始化残保金计算器

        Args:
            config_path: 配置文件路径
            config_manager: 配置管理器实例（可选，如果提供则使用此实例而不是创建新的）
        """
        if config_manager is not None:
            self.config = config_manager
        else:
            self.config = ConfigManager(config_path)

    def calculate_disabled_persons_guarantee(
        self,
        previous_year_employees: int,
        actual_disabled_employees: int,
        previous_year_average_wage: float,
        local_policy: str = "standard",
    ) -> Dict[str, Any]:
        """
        计算残疾人就业保障金

        计算公式：
        残保金 = (上年用人单位在职职工人数 × 1.5% - 上年用人单位实际安排的残疾人就业人数)
                × 上年用人单位在职职工年平均工资

        Args:
            previous_year_employees: 上年用人单位在职职工人数
            actual_disabled_employees: 上年用人单位实际安排的残疾人就业人数
            previous_year_average_wage: 上年用人单位在职职工年平均工资
            local_policy: 地方政策 ('standard' 标准，'tiered' 分档优惠)

        Returns:
            dict: 包含残保金计算结果
        """
        # 参数验证
        if previous_year_employees < 0:
            raise ValidationError(
                "上年在职职工人数不能为负数",
                "previous_year_employees",
                previous_year_employees,
            )

        if actual_disabled_employees < 0:
            raise ValidationError(
                "实际安排残疾人人数不能为负数",
                "actual_disabled_employees",
                actual_disabled_employees,
            )

        if previous_year_average_wage < 0:
            raise ValidationError(
                "年平均工资不能为负数",
                "previous_year_average_wage",
                previous_year_average_wage,
            )

        # 转换为 Decimal 确保精度
        employees = Decimal(str(previous_year_employees))
        disabled = Decimal(str(actual_disabled_employees))
        avg_wage = Decimal(str(previous_year_average_wage))

        # 法定残疾人就业比例：1.5%
        required_ratio = Decimal("0.015")

        # 计算应安排残疾人人数
        required_disabled = (employees * required_ratio).quantize(Decimal("0.01"))

        # 计算差额（未达到安排人数）
        shortfall = required_disabled - disabled

        # 如果已达标，无需缴纳
        if shortfall <= 0:
            return {
                "previous_year_employees": previous_year_employees,
                "actual_disabled_employees": actual_disabled_employees,
                "required_ratio": float(required_ratio),
                "required_disabled": float(required_disabled),
                "shortfall": 0,
                "previous_year_average_wage": previous_year_average_wage,
                "guarantee_fund": Decimal("0.00"),
                "exemption_reason": "已达到法定残疾人就业比例，无需缴纳残保金",
                "note": f"应安排{float(required_disabled):.2f}人，实际安排{actual_disabled_employees}人，已达标",
            }

        # 小微企业优惠政策：30 人以下企业暂免征收
        if employees <= 30:
            return {
                "previous_year_employees": previous_year_employees,
                "actual_disabled_employees": actual_disabled_employees,
                "required_ratio": float(required_ratio),
                "required_disabled": float(required_disabled),
                "shortfall": float(shortfall),
                "previous_year_average_wage": previous_year_average_wage,
                "guarantee_fund": Decimal("0.00"),
                "exemption_reason": "30 人以下小微企业暂免征收残保金",
                "note": "享受小微企业免征政策",
            }

        # 计算残保金
        guarantee_fund = (shortfall * avg_wage).quantize(Decimal("0.01"))

        # 地方优惠政策
        if local_policy == "tiered":
            # 其他优惠政策可以在这里添加
            pass

        return {
            "previous_year_employees": previous_year_employees,
            "actual_disabled_employees": actual_disabled_employees,
            "required_ratio": float(required_ratio),
            "required_disabled": float(required_disabled),
            "shortfall": float(shortfall),
            "previous_year_average_wage": previous_year_average_wage,
            "guarantee_fund": float(guarantee_fund),
            "calculation_formula": "(上年职工人数×1.5% - 实际残疾人数) × 年平均工资",
            "note": f"应安排{float(required_disabled):.2f}人，实际安排{actual_disabled_employees}人，差额{float(shortfall):.2f}人",
        }

    def calculate_tiered_guarantee(
        self,
        previous_year_employees: int,
        actual_disabled_employees: int,
        previous_year_average_wage: float,
    ) -> Dict[str, Any]:
        """
        计算分档残保金（考虑地方优惠政策）

        优惠政策：
        - 30 人以下企业：暂免征收
        - 1.5% 比例未达标：按差额缴纳

        Args:
            previous_year_employees: 上年在职职工人数
            actual_disabled_employees: 实际安排残疾人人数
            previous_year_average_wage: 年平均工资

        Returns:
            dict: 残保金计算结果
        """
        return self.calculate_disabled_persons_guarantee(
            previous_year_employees,
            actual_disabled_employees,
            previous_year_average_wage,
            local_policy="tiered",
        )

    def get_policy_info(self) -> Dict[str, Any]:
        """
        获取残保金政策信息

        Returns:
            dict: 政策信息
        """
        return {
            "legal_basis": "《残疾人就业条例》、《残疾人就业保障金征收使用管理办法》",
            "required_ratio": "1.5%",
            "formula": "(上年用人单位在职职工人数×1.5% - 实际安排残疾人人数) × 年平均工资",
            "exemptions": [
                "30 人以下小微企业暂免征收",
                "已安排残疾人就业达到法定比例的免征",
                "遇不可抗力等特殊情况可申请减免",
            ],
            "payment_period": "按年申报缴纳",
            "penalty": "逾期缴纳按日加收万分之五滞纳金",
        }


# 别名，保持向后兼容
DisabledPersonsGuaranteeCalculator = DisabledPersonsGuarantee
