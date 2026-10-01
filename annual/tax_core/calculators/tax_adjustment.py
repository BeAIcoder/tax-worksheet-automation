# -*- coding: utf-8 -*-
# 【自动生成】由 税金底稿/sync_tax_core.py 从 税金底稿自动填报/tax_core 同步，禁止手改。
# 修改计算逻辑请改权威源后重新执行同步脚本。
"""
税务调整模块
提供业务招待费、广告费、福利费等纳税调整项目计算功能
"""

from decimal import Decimal
from typing import Dict, Any, List, Optional
import logging
from pathlib import Path

from annual.tax_core.config.manager import ConfigManager
from annual.tax_core.exceptions import TaxCalculationError, ValidationError
from annual.tax_core.helpers import round_money, safe_float

logger = logging.getLogger(__name__)


class TaxAdjustment:
    """
    税务调整计算类
    计算各类纳税调整项目
    """

    def __init__(self, config_path: Optional[str] = None, config_manager: Optional[ConfigManager] = None):
        """
        初始化税务调整计算器

        Args:
            config_path: 配置文件路径
            config_manager: 配置管理器实例（可选，如果提供则使用此实例而不是创建新的）
        """
        if config_manager is not None:
            self.config = config_manager
        else:
            self.config = ConfigManager(config_path)

    def calculate_entertainment_expense_adjustment(
        self, actual_expense: float, sales_revenue: float
    ) -> Dict[str, Any]:
        """
        计算业务招待费纳税调整

        扣除标准：实际发生额的60%与销售收入的5‰孰低

        Args:
            actual_expense: 业务招待费实际发生额
            sales_revenue: 销售收入（营业收入）

        Returns:
            dict: 包含调整额、扣除限额等信息
        """
        expense = Decimal(str(actual_expense))
        revenue = Decimal(str(sales_revenue))

        limit_config = self.config.get_deduction_limit("entertainment_expense")
        rate1 = Decimal(str(limit_config.get("rate1", 0.6)))  # 60%
        rate2 = Decimal(str(limit_config.get("rate2", 0.005)))  # 5‰

        # 两个限额：实际发生额×60% 和 销售收入×5‰
        limit1 = round_money(expense * rate1)
        limit2 = round_money(revenue * rate2)

        # 取孰低作为扣除限额
        deduction_limit = min(limit1, limit2)

        # 调整额 = 扣除限额 - 实际发生额（负数表示调增，正数表示调减）
        adjustment = deduction_limit - expense

        return {
            "actual_expense": round_money(expense),
            "sales_revenue": round_money(revenue),
            "limit_by_percentage": limit1,
            "limit_by_revenue": limit2,
            "deduction_limit": deduction_limit,
            "adjustment": adjustment,
            "adjustment_type": "调增" if adjustment < 0 else "无需调整",
            "note": f"实际发生额×60%={limit1}, 销售收入×5‰={limit2}, 取孰低={deduction_limit}",
        }

    def calculate_advertising_expense_adjustment(
        self,
        actual_expense: float,
        sales_revenue: float,
        previous_carry_forward: float = 0,
    ) -> Dict[str, Any]:
        """
        计算广告费纳税调整

        扣除标准：销售收入的15%，超过部分可结转以后年度扣除

        Args:
            actual_expense: 广告费实际发生额
            sales_revenue: 销售收入
            previous_carry_forward: 以前年度结转扣除额

        Returns:
            dict: 包含调整额、扣除限额、结转额等信息
        """
        expense = Decimal(str(actual_expense))
        revenue = Decimal(str(sales_revenue))
        carry_forward = Decimal(str(previous_carry_forward))

        limit_config = self.config.get_deduction_limit("advertising_expense")
        rate = Decimal(str(limit_config.get("rate", 0.15)))  # 15%

        # 扣除限额 = 销售收入 × 15%
        deduction_limit = round_money(revenue * rate)

        # 可用扣除额 = 本年扣除限额 + 以前年度结转
        available_deduction = deduction_limit + carry_forward

        if expense <= available_deduction:
            # 实际发生额 ≤ 可用扣除额，无需调整
            deduction = expense
            adjustment = Decimal("0.00")
            new_carry_forward = available_deduction - expense
        else:
            # 实际发生额 > 可用扣除额，需要调增
            deduction = available_deduction
            adjustment = deduction - expense  # 负数
            new_carry_forward = Decimal("0.00")

        return {
            "actual_expense": round_money(expense),
            "sales_revenue": round_money(revenue),
            "deduction_limit": deduction_limit,
            "previous_carry_forward": round_money(carry_forward),
            "available_deduction": round_money(available_deduction),
            "actual_deduction": round_money(deduction),
            "adjustment": adjustment,
            "adjustment_type": "调增" if adjustment < 0 else "无需调整",
            "new_carry_forward": round_money(new_carry_forward),
        }

    def calculate_welfare_expense_adjustment(
        self, actual_expense: float, total_wages: float
    ) -> Dict[str, Any]:
        """
        计算职工福利费纳税调整

        扣除标准：工资薪金总额的14%

        Args:
            actual_expense: 职工福利费实际发生额
            total_wages: 工资薪金总额

        Returns:
            dict: 包含调整额、扣除限额等信息
        """
        expense = Decimal(str(actual_expense))
        wages = Decimal(str(total_wages))

        limit_config = self.config.get_deduction_limit("welfare_expense")
        rate = Decimal(str(limit_config.get("rate", 0.14)))  # 14%

        # 扣除限额 = 工资总额 × 14%
        deduction_limit = round_money(wages * rate)

        # 实际扣除额 = min(实际发生额, 扣除限额)
        actual_deduction = min(expense, deduction_limit)

        # 调整额 = 实际扣除额 - 实际发生额
        adjustment = actual_deduction - expense

        return {
            "actual_expense": round_money(expense),
            "total_wages": round_money(wages),
            "deduction_limit": deduction_limit,
            "actual_deduction": round_money(actual_deduction),
            "adjustment": adjustment,
            "adjustment_type": "调增" if adjustment < 0 else "无需调整",
        }

    def calculate_union_expense_adjustment(
        self, actual_expense: float, total_wages: float
    ) -> Dict[str, Any]:
        """
        计算工会经费纳税调整

        扣除标准：工资薪金总额的2%

        Args:
            actual_expense: 工会经费实际发生额
            total_wages: 工资薪金总额

        Returns:
            dict: 包含调整额、扣除限额等信息
        """
        expense = Decimal(str(actual_expense))
        wages = Decimal(str(total_wages))

        limit_config = self.config.get_deduction_limit("union_expense")
        rate = Decimal(str(limit_config.get("rate", 0.02)))  # 2%

        deduction_limit = round_money(wages * rate)
        actual_deduction = min(expense, deduction_limit)
        adjustment = actual_deduction - expense

        return {
            "actual_expense": round_money(expense),
            "total_wages": round_money(wages),
            "deduction_limit": deduction_limit,
            "actual_deduction": round_money(actual_deduction),
            "adjustment": adjustment,
            "adjustment_type": "调增" if adjustment < 0 else "无需调整",
        }

    def calculate_education_expense_adjustment(
        self,
        actual_expense: float,
        total_wages: float,
        previous_carry_forward: float = 0,
    ) -> Dict[str, Any]:
        """
        计算职工教育经费纳税调整

        扣除标准：工资薪金总额的8%，超过部分可结转以后年度扣除

        Args:
            actual_expense: 职工教育经费实际发生额
            total_wages: 工资薪金总额
            previous_carry_forward: 以前年度结转扣除额

        Returns:
            dict: 包含调整额、扣除限额、结转额等信息
        """
        expense = Decimal(str(actual_expense))
        wages = Decimal(str(total_wages))
        carry_forward = Decimal(str(previous_carry_forward))

        limit_config = self.config.get_deduction_limit("education_expense")
        rate = Decimal(str(limit_config.get("rate", 0.08)))  # 8%

        deduction_limit = round_money(wages * rate)
        available_deduction = deduction_limit + carry_forward

        if expense <= deduction_limit:
            # 实际发生额 ≤ 当年扣除限额，无需调整
            deduction = expense
            adjustment = Decimal("0.00")
            # 以前年度结转的可用额度继续使用，剩余额度结转
            new_carry_forward = carry_forward  # 以前年度结转未使用部分
        elif expense <= available_deduction:
            # 实际发生额 > 当年限额但 ≤ 可用扣除额（使用了以前年度结转）
            deduction = expense
            adjustment = Decimal("0.00")
            # 使用了部分以前年度结转，剩余结转
            new_carry_forward = available_deduction - expense
        else:
            # 实际发生额 > 可用扣除额，需要调增
            deduction = available_deduction
            adjustment = deduction - expense  # 负数，表示调增
            # 超出部分可以结转以后年度扣除
            new_carry_forward = expense - available_deduction

        return {
            "actual_expense": round_money(expense),
            "total_wages": round_money(wages),
            "deduction_limit": deduction_limit,
            "previous_carry_forward": round_money(carry_forward),
            "available_deduction": round_money(available_deduction),
            "actual_deduction": round_money(deduction),
            "adjustment": adjustment,
            "adjustment_type": "调增" if adjustment < 0 else "无需调整",
            "new_carry_forward": round_money(new_carry_forward),
        }

    def calculate_donation_expense_adjustment(
        self,
        actual_expense: float,
        total_profit: float,
        previous_carry_forward: float = 0,
    ) -> Dict[str, Any]:
        """
        计算公益性捐赠纳税调整

        扣除标准：利润总额的12%，超过部分可结转以后年度扣除

        Args:
            actual_expense: 公益性捐赠实际发生额
            total_profit: 利润总额
            previous_carry_forward: 以前年度结转扣除额

        Returns:
            dict: 包含调整额、扣除限额、结转额等信息
        """
        expense = Decimal(str(actual_expense))
        profit = Decimal(str(total_profit))
        carry_forward = Decimal(str(previous_carry_forward))

        limit_config = self.config.get_deduction_limit("donation_expense")
        rate = Decimal(str(limit_config.get("rate", 0.12)))  # 12%

        deduction_limit = round_money(profit * rate)
        available_deduction = deduction_limit + carry_forward

        if expense <= available_deduction:
            deduction = expense
            adjustment = Decimal("0.00")
            new_carry_forward = available_deduction - expense
        else:
            deduction = available_deduction
            adjustment = deduction - expense
            new_carry_forward = Decimal("0.00")

        return {
            "actual_expense": round_money(expense),
            "total_profit": round_money(profit),
            "deduction_limit": deduction_limit,
            "previous_carry_forward": round_money(carry_forward),
            "available_deduction": round_money(available_deduction),
            "actual_deduction": round_money(deduction),
            "adjustment": adjustment,
            "adjustment_type": "调增" if adjustment < 0 else "无需调整",
            "new_carry_forward": round_money(new_carry_forward),
        }

    def calculate_rd_deduction(self, actual_rd_expense: float) -> Dict[str, Any]:
        """
        计算研发费用加计扣除

        加计扣除比例：100%（2023年起）

        Args:
            actual_rd_expense: 实际发生的研发费用

        Returns:
            dict: 包含加计扣除金额等信息
        """
        expense = Decimal(str(actual_rd_expense))

        limit_config = self.config.get_deduction_limit("rd_deduction")
        rate = Decimal(str(limit_config.get("rate", 1.0)))  # 100%

        # 加计扣除金额 = 实际研发费用 × 100%
        additional_deduction = round_money(expense * rate)

        return {
            "actual_rd_expense": round_money(expense),
            "deduction_rate": rate,
            "additional_deduction": additional_deduction,
            "note": "研发费用在据实扣除基础上，可再加计扣除100%",
        }

    def calculate_all_adjustments(
        self, financial_data: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        综合计算所有纳税调整项目

        Args:
            financial_data: 财务数据字典，包含:
                - sales_revenue: 销售收入（营业收入）
                - total_wages: 工资薪金总额
                - total_profit: 利润总额
                - entertainment_expense: 业务招待费
                - advertising_expense: 广告费
                - welfare_expense: 职工福利费
                - union_expense: 工会经费
                - education_expense: 职工教育经费
                - donation_expense: 公益性捐赠
                - rd_expense: 研发费用
                - previous_carry_forwards: 以前年度结转（可选）

        Returns:
            dict: 包含所有纳税调整计算结果
        """
        result = {}

        sales_revenue = financial_data.get("sales_revenue", 0)
        total_wages = financial_data.get("total_wages", 0)
        total_profit = financial_data.get("total_profit", 0)

        # 以前年度结转
        carry_forwards = financial_data.get("previous_carry_forwards", {})

        # 业务招待费调整
        entertainment = financial_data.get("entertainment_expense", 0)
        result["entertainment_expense"] = (
            self.calculate_entertainment_expense_adjustment(
                entertainment, sales_revenue
            )
        )

        # 广告费调整
        advertising = financial_data.get("advertising_expense", 0)
        result["advertising_expense"] = self.calculate_advertising_expense_adjustment(
            advertising, sales_revenue, carry_forwards.get("advertising_expense", 0)
        )

        # 职工福利费调整
        welfare = financial_data.get("welfare_expense", 0)
        result["welfare_expense"] = self.calculate_welfare_expense_adjustment(
            welfare, total_wages
        )

        # 工会经费调整
        union = financial_data.get("union_expense", 0)
        result["union_expense"] = self.calculate_union_expense_adjustment(
            union, total_wages
        )

        # 职工教育经费调整
        education = financial_data.get("education_expense", 0)
        result["education_expense"] = self.calculate_education_expense_adjustment(
            education, total_wages, carry_forwards.get("education_expense", 0)
        )

        # 公益性捐赠调整
        donation = financial_data.get("donation_expense", 0)
        result["donation_expense"] = self.calculate_donation_expense_adjustment(
            donation, total_profit, carry_forwards.get("donation_expense", 0)
        )

        # 研发费用加计扣除
        rd_expense = financial_data.get("rd_expense", 0)
        result["rd_deduction"] = self.calculate_rd_deduction(rd_expense)

        # 计算总调整额
        total_adjustment = Decimal("0.00")
        adjustment_details = []

        for item_name, item_result in result.items():
            if item_name == "rd_deduction":
                # 研发费用加计扣除是调减
                total_adjustment -= item_result.get(
                    "additional_deduction", Decimal("0.00")
                )
                if item_result.get("additional_deduction", 0) > 0:
                    adjustment_details.append(
                        {
                            "item": "研发费用加计扣除",
                            "type": "调减",
                            "amount": item_result["additional_deduction"],
                        }
                    )
            else:
                adj = item_result.get("adjustment", Decimal("0.00"))
                total_adjustment += adj
                if adj < 0:
                    adjustment_details.append(
                        {"item": item_name, "type": "调增", "amount": abs(adj)}
                    )

        result["summary"] = {
            "total_adjustment": round_money(total_adjustment),
            "adjustment_type": "调增"
            if total_adjustment < 0
            else "调减"
            if total_adjustment > 0
            else "无调整",
            "adjustment_details": adjustment_details,
        }

        return result

    def generate_adjustment_report(self, adjustment_result: Dict[str, Any]) -> str:
        """
        生成纳税调整报告（文本格式）

        Args:
            adjustment_result: 纳税调整计算结果

        Returns:
            str: 文本格式的调整报告
        """
        lines = []
        lines.append("=" * 60)
        lines.append("纳税调整明细报告")
        lines.append("=" * 60)
        lines.append("")

        # 业务招待费
        if "entertainment_expense" in adjustment_result:
            item = adjustment_result["entertainment_expense"]
            lines.append("【业务招待费调整】")
            lines.append(f"  实际发生额: {item['actual_expense']:,.2f}")
            lines.append(f"  销售收入: {item['sales_revenue']:,.2f}")
            lines.append(f"  扣除限额(60%): {item['limit_by_percentage']:,.2f}")
            lines.append(f"  扣除限额(5‰): {item['limit_by_revenue']:,.2f}")
            lines.append(f"  实际扣除限额: {item['deduction_limit']:,.2f}")
            lines.append(
                f"  调整额: {item['adjustment']:,.2f} ({item['adjustment_type']})"
            )
            lines.append("")

        # 广告费
        if "advertising_expense" in adjustment_result:
            item = adjustment_result["advertising_expense"]
            lines.append("【广告费调整】")
            lines.append(f"  实际发生额: {item['actual_expense']:,.2f}")
            lines.append(f"  销售收入: {item['sales_revenue']:,.2f}")
            lines.append(f"  扣除限额(15%): {item['deduction_limit']:,.2f}")
            lines.append(f"  以前年度结转: {item['previous_carry_forward']:,.2f}")
            lines.append(f"  实际扣除额: {item['actual_deduction']:,.2f}")
            lines.append(
                f"  调整额: {item['adjustment']:,.2f} ({item['adjustment_type']})"
            )
            lines.append(f"  结转以后年度: {item['new_carry_forward']:,.2f}")
            lines.append("")

        # 职工福利费
        if "welfare_expense" in adjustment_result:
            item = adjustment_result["welfare_expense"]
            lines.append("【职工福利费调整】")
            lines.append(f"  实际发生额: {item['actual_expense']:,.2f}")
            lines.append(f"  工资总额: {item['total_wages']:,.2f}")
            lines.append(f"  扣除限额(14%): {item['deduction_limit']:,.2f}")
            lines.append(
                f"  调整额: {item['adjustment']:,.2f} ({item['adjustment_type']})"
            )
            lines.append("")

        # 工会经费
        if "union_expense" in adjustment_result:
            item = adjustment_result["union_expense"]
            lines.append("【工会经费调整】")
            lines.append(f"  实际发生额: {item['actual_expense']:,.2f}")
            lines.append(f"  工资总额: {item['total_wages']:,.2f}")
            lines.append(f"  扣除限额(2%): {item['deduction_limit']:,.2f}")
            lines.append(
                f"  调整额: {item['adjustment']:,.2f} ({item['adjustment_type']})"
            )
            lines.append("")

        # 职工教育经费
        if "education_expense" in adjustment_result:
            item = adjustment_result["education_expense"]
            lines.append("【职工教育经费调整】")
            lines.append(f"  实际发生额: {item['actual_expense']:,.2f}")
            lines.append(f"  工资总额: {item['total_wages']:,.2f}")
            lines.append(f"  扣除限额(8%): {item['deduction_limit']:,.2f}")
            lines.append(
                f"  调整额: {item['adjustment']:,.2f} ({item['adjustment_type']})"
            )
            lines.append(f"  结转以后年度: {item['new_carry_forward']:,.2f}")
            lines.append("")

        # 公益性捐赠
        if "donation_expense" in adjustment_result:
            item = adjustment_result["donation_expense"]
            lines.append("【公益性捐赠调整】")
            lines.append(f"  实际发生额: {item['actual_expense']:,.2f}")
            lines.append(f"  利润总额: {item['total_profit']:,.2f}")
            lines.append(f"  扣除限额(12%): {item['deduction_limit']:,.2f}")
            lines.append(
                f"  调整额: {item['adjustment']:,.2f} ({item['adjustment_type']})"
            )
            lines.append(f"  结转以后年度: {item['new_carry_forward']:,.2f}")
            lines.append("")

        # 研发费用加计扣除
        if "rd_deduction" in adjustment_result:
            item = adjustment_result["rd_deduction"]
            lines.append("【研发费用加计扣除】")
            lines.append(f"  实际研发费用: {item['actual_rd_expense']:,.2f}")
            lines.append(f"  加计扣除比例: {float(item['deduction_rate']) * 100}%")
            lines.append(f"  加计扣除金额: {item['additional_deduction']:,.2f} (调减)")
            lines.append("")

        # 汇总
        if "summary" in adjustment_result:
            summary = adjustment_result["summary"]
            lines.append("=" * 60)
            lines.append("【调整汇总】")
            lines.append(
                f"  总调整额: {summary['total_adjustment']:,.2f} ({summary['adjustment_type']})"
            )
            lines.append("")
            lines.append("  调整明细:")
            for detail in summary["adjustment_details"]:
                lines.append(
                    f"    - {detail['item']}: {detail['type']} {detail['amount']:,.2f}"
                )
            lines.append("=" * 60)

        return "\n".join(lines)


# 别名，保持向后兼容
TaxAdjustmentCalculator = TaxAdjustment
