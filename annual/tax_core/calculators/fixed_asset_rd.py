# -*- coding: utf-8 -*-
# 【自动生成】由 税金底稿/sync_tax_core.py 从 税金底稿自动填报/tax_core 同步，禁止手改。
# 修改计算逻辑请改权威源后重新执行同步脚本。
"""
固定资产税务处理及加计扣除模块

提供固定资产折旧会计税法差异计算、研发费用加计扣除、残疾人工资加计扣除等功能
符合企业所得税法及相关政策法规要求
"""

from decimal import Decimal
from typing import Dict, Any, List, Optional, Tuple
from datetime import datetime, date
from dateutil.relativedelta import relativedelta
import logging
from pathlib import Path

from annual.tax_core.exceptions import TaxCalculationError, ValidationError
from annual.tax_core.helpers import round_money

logger = logging.getLogger(__name__)


class AssetType:
    """固定资产类型"""
    BUILDING = "building"  # 房屋建筑物
    MACHINE_EQUIPMENT = "machine_equipment"  # 机器设备等
    OTHER = "other"  # 其他固定资产


class AssetStatus:
    """固定资产状态"""
    NOT_IN_USE = "not_in_use"  # 未投入使用
    IN_USE = "in_use"  # 正常使用
    FULLY_DEPRECIATED = "fully_depreciated"  # 已足额折旧
    DISPOSED = "disposed"  # 已处置


class LeaseType:
    """租赁类型"""
    OPERATING_LEASE = "operating_lease"  # 经营租赁
    FINANCE_LEASE = "finance_lease"  # 融资租赁
    OWNED = "owned"  # 自有


class RDSuperDeductionType:
    """研发费用加计扣除类型"""
    IC_INDUSTRIAL_MACHINE = "ic_industrial_machine"  # 集成电路、工业母机企业
    GENERAL = "general"  # 一般企业


class FixedAssetDepreciationCalculator:
    """
    固定资产折旧税务处理计算器

    处理会计和税法固定资产折旧的差异：
    1. 会计折旧：购入的次月开始折旧
    2. 税法折旧：投入使用的次月开始折旧

    折旧规则：
    - 房屋建筑物：不管用不用都折旧扣除
    - 机器设备等：使用才折旧，不使用不折旧
    - 未投入使用的固定资产不得税前扣除折旧
    - 经营租入固定资产可以折旧
    - 融资租出的固定资产不折旧
    - 已足额折旧仍在使用的固定资产不得再折旧
    - 与经营活动无关的固定资产不得折旧扣除
    """

    def __init__(self):
        """初始化固定资产折旧计算器"""
        self.depreciation_records = []  # 折旧记录

    def calculate_depreciation_difference(
        self,
        asset_info: Dict[str, Any],
        purchase_date: date,
        use_start_date: Optional[date],
        cost: Decimal,
        useful_life_years: int,
        residual_value: Decimal = Decimal("0"),
        depreciation_method: str = "straight_line"
    ) -> Dict[str, Any]:
        """
        计算固定资产折旧会计税法差异

        Args:
            asset_info: 固定资产信息，包含：
                - asset_type: 资产类型 (building/machine_equipment/other)
                - is_business_related: 是否与经营活动相关
                - lease_type: 租赁类型 (owned/operating_lease/finance_lease)
                - is_disposed: 是否已处置
            purchase_date: 购入日期
            use_start_date: 投入使用日期（如果未投入使用则为None）
            cost: 资产成本
            useful_life_years: 预计使用年限（年）
            residual_value: 预计残值
            depreciation_method: 折旧方法

        Returns:
            dict: 折旧差异计算结果
        """
        cost = Decimal(str(cost))
        residual_value = Decimal(str(residual_value))
        depreciable_amount = cost - residual_value

        # 检查资产是否与经营活动相关
        if not asset_info.get('is_business_related', True):
            return {
                'asset_type': asset_info.get('asset_type', 'other'),
                'is_deductible': False,
                'reason': '与经营活动无关的固定资产不得折旧扣除',
                'accounting_depreciation': Decimal("0"),
                'tax_depreciation': Decimal("0"),
                'difference': Decimal("0")
            }

        # 检查是否已处置
        if asset_info.get('is_disposed', False):
            return {
                'asset_type': asset_info.get('asset_type', 'other'),
                'is_deductible': False,
                'reason': '已处置的固定资产不得折旧扣除',
                'accounting_depreciation': Decimal("0"),
                'tax_depreciation': Decimal("0"),
                'difference': Decimal("0")
            }

        lease_type = asset_info.get('lease_type', LeaseType.OWNED)

        # 经营租入固定资产可以折旧
        if lease_type == LeaseType.OPERATING_LEASE:
            return self._calculate_operating_lease_depreciation(
                cost, useful_life_years, depreciable_amount, depreciation_method
            )

        # 融资租出的固定资产不折旧
        if lease_type == LeaseType.FINANCE_LEASE:
            return {
                'asset_type': asset_info.get('asset_type', 'other'),
                'is_deductible': False,
                'reason': '融资租出的固定资产不折旧',
                'accounting_depreciation': Decimal("0"),
                'tax_depreciation': Decimal("0"),
                'difference': Decimal("0")
            }

        # 会计折旧计算（从购入次月开始）
        accounting_start_month = self._get_next_month(purchase_date)
        accounting_depreciation = self._calculate_monthly_depreciation(
            depreciable_amount, useful_life_years, depreciation_method
        )

        # 如果未投入使用，税法不得折旧
        if use_start_date is None:
            return {
                'asset_type': asset_info.get('asset_type', 'other'),
                'is_deductible': False,
                'reason': '未投入使用的固定资产不得税前扣除折旧',
                'accounting_depreciation': accounting_depreciation,
                'tax_depreciation': Decimal("0"),
                'difference': accounting_depreciation,
                'note': '会计折旧从次月开始计提，但税法不允许扣除'
            }

        # 税法折旧计算（从投入使用次月开始）
        tax_start_month = self._get_next_month(use_start_date)

        # 房屋建筑物：不管用不用都折旧扣除
        asset_type = asset_info.get('asset_type', AssetType.OTHER)
        if asset_type == AssetType.BUILDING:
            # 房屋建筑物：会计和税法折旧都从次月开始
            tax_depreciation = accounting_depreciation
            return {
                'asset_type': asset_type,
                'is_deductible': True,
                'purchase_date': purchase_date.isoformat(),
                'use_start_date': use_start_date.isoformat(),
                'accounting_depreciation_start': accounting_start_month.isoformat(),
                'tax_depreciation_start': tax_start_month.isoformat(),
                'monthly_accounting_depreciation': accounting_depreciation,
                'monthly_tax_depreciation': tax_depreciation,
                'difference': accounting_depreciation - tax_depreciation,
                'note': '房屋建筑物折旧：会计税法无差异，均可扣除'
            }

        # 机器设备等：使用才折旧，不使用不折旧
        # 会计折旧：购入次月开始（即使未使用）
        # 税法折旧：投入使用次月开始

        if use_start_date > purchase_date:
            # 存在时间差，需要计算差异
            accounting_months = self._months_between(purchase_date, use_start_date)
            tax_depreciation = Decimal("0")  # 税法在投入使用前不折旧

            return {
                'asset_type': asset_type,
                'is_deductible': True,
                'purchase_date': purchase_date.isoformat(),
                'use_start_date': use_start_date.isoformat(),
                'accounting_depreciation_start': accounting_start_month.isoformat(),
                'tax_depreciation_start': tax_start_month.isoformat(),
                'monthly_accounting_depreciation': accounting_depreciation,
                'monthly_tax_depreciation': tax_depreciation,
                'pre_use_accounting_depreciation': accounting_depreciation * accounting_months,
                'pre_use_tax_depreciation': Decimal("0"),
                'pre_use_difference': accounting_depreciation * accounting_months,
                'note': f'投入使用前（{accounting_months}个月）会计折旧={accounting_depreciation * accounting_months}，税法=0',
                'accounting_depreciation': accounting_depreciation,
                'tax_depreciation': tax_depreciation,
                'difference': accounting_depreciation - tax_depreciation
            }
        else:
            # 已正常使用，投入使用日期早于购入日期或相同
            return {
                'asset_type': asset_type,
                'is_deductible': True,
                'purchase_date': purchase_date.isoformat(),
                'use_start_date': use_start_date.isoformat(),
                'accounting_depreciation_start': accounting_start_month.isoformat(),
                'tax_depreciation_start': tax_start_month.isoformat(),
                'monthly_accounting_depreciation': accounting_depreciation,
                'monthly_tax_depreciation': accounting_depreciation,
                'difference': Decimal("0"),
                'note': '机器设备已正常使用，会计税法无差异'
            }

    def _calculate_operating_lease_depreciation(
        self,
        cost: Decimal,
        useful_life_years: int,
        depreciable_amount: Decimal,
        depreciation_method: str
    ) -> Dict[str, Any]:
        """计算经营租赁固定资产折旧"""
        monthly_depreciation = self._calculate_monthly_depreciation(
            depreciable_amount, useful_life_years, depreciation_method
        )
        return {
            'asset_type': 'operating_lease',
            'is_deductible': True,
            'reason': '经营租入固定资产可以折旧',
            'monthly_depreciation': monthly_depreciation,
            'annual_depreciation': monthly_depreciation * 12,
            'accounting_depreciation': monthly_depreciation,
            'tax_depreciation': monthly_depreciation,
            'difference': Decimal("0")
        }

    def _calculate_monthly_depreciation(
        self,
        depreciable_amount: Decimal,
        useful_life_years: int,
        method: str
    ) -> Decimal:
        """计算月折旧额（直线法）"""
        if method == "straight_line":
            return round_money(depreciable_amount / (useful_life_years * 12))
        # 其他折旧方法可扩展
        return round_money(depreciable_amount / (useful_life_years * 12))

    def _get_next_month(self, dt: date) -> date:
        """获取次月日期"""
        return dt + relativedelta(months=1)

    def _months_between(self, start: date, end: date) -> int:
        """计算两个日期之间的月数"""
        diff = relativedelta(end, start)
        return diff.years * 12 + diff.months

    def calculate_annual_depreciation(
        self,
        asset_info: Dict[str, Any],
        year: int
    ) -> Dict[str, Any]:
        """
        计算特定年度的固定资产折旧

        Args:
            asset_info: 固定资产信息
            year: 纳税年度

        Returns:
            dict: 年度折旧计算结果
        """
        result = self.calculate_depreciation_difference(
            asset_info=asset_info,
            purchase_date=date.fromisoformat(asset_info['purchase_date']),
            use_start_date=date.fromisoformat(asset_info['use_start_date']) if asset_info.get('use_start_date') else None,
            cost=Decimal(str(asset_info['cost'])),
            useful_life_years=asset_info['useful_life_years'],
            residual_value=Decimal(str(asset_info.get('residual_value', 0))),
            depreciation_method=asset_info.get('depreciation_method', 'straight_line')
        )

        # 计算该年度的折旧额
        if result.get('is_deductible', False):
            monthly = result.get('monthly_tax_depreciation', Decimal("0"))
            # 简化计算，假设全年使用
            annual = monthly * 12
        else:
            annual = Decimal("0")

        return {
            'year': year,
            'asset_name': asset_info.get('name', 'Unknown'),
            'asset_type': result.get('asset_type'),
            'is_deductible': result.get('is_deductible', False),
            'annual_depreciation': round_money(annual),
            'difference': result.get('difference', Decimal("0")) * 12,
            'note': result.get('note', '')
        }


class RDSuperDeductionCalculator:
    """
    研发费用加计扣除计算器

    新政策要点：
    1. 集成电路、工业母机企业：
       - 费用化：实际发生额 × 1.2
       - 资本化：无形资产成本 × 2.2

    2. 其他企业：
       - 费用化：实际发生额 × 2
       - 资本化：无形资产成本 × 2

    不适用加计扣除的行业：
    - 烟草制造业
    - 住宿餐饮业
    - 批发零售业
    - 房地产业
    - 租赁和商务服务业
    - 娱乐业
    """

    # 不适用研发费用加计扣除的行业
    EXCLUDED_INDUSTRIES = [
        'tobacco',  # 烟草制造业
        'accommodation_dining',  # 住宿餐饮业
        'wholesale_retail',  # 批发零售业
        'real_estate',  # 房地产业
        'leasing_business',  # 租赁和商务服务业
        'entertainment',  # 娱乐业
    ]

    # 集成电路、工业母机企业可享受更高加计比例
    PREFERRED_INDUSTRIES = [
        'ic_design',  # 集成电路设计
        'ic_manufacturing',  # 集成电路制造
        'industrial_machine',  # 工业母机
        'semiconductor',  # 半导体
    ]

    def __init__(self):
        """初始化研发费用加计扣除计算器"""
        self.deduction_records = []  # 加计扣除记录

    def is_industry_excluded(self, industry_code: str) -> bool:
        """
        判断行业是否不适用研发费用加计扣除

        Args:
            industry_code: 行业代码

        Returns:
            bool: 是否不适用
        """
        return industry_code.lower() in [i.lower() for i in self.EXCLUDED_INDUSTRIES]

    def is_preferred_industry(self, industry_code: str) -> bool:
        """
        判断是否属于集成电路、工业母机等优先行业

        Args:
            industry_code: 行业代码

        Returns:
            bool: 是否优先行业
        """
        return industry_code.lower() in [i.lower() for i in self.PREFERRED_INDUSTRIES]

    def calculate_rd_super_deduction(
        self,
        rd_expense: Decimal,
        is_capitalized: bool,
        industry_code: str,
        enterprise_type: str = "general"
    ) -> Dict[str, Any]:
        """
        计算研发费用加计扣除

        Args:
            rd_expense: 研发费用实际发生额
            is_capitalized: 是否已形成无形资产
            industry_code: 行业代码
            enterprise_type: 企业类型

        Returns:
            dict: 加计扣除计算结果
        """
        expense = Decimal(str(rd_expense))

        # 检查是否适用
        if self.is_industry_excluded(industry_code):
            return {
                'is_eligible': False,
                'reason': f'行业代码 {industry_code} 不适用研发费用加计扣除政策',
                'original_expense': expense,
                'deduction_amount': Decimal("0"),
                'super_deduction': Decimal("0"),
                'deduction_rate': Decimal("0")
            }

        # 确定加计比例
        if self.is_preferred_industry(industry_code):
            # 集成电路、工业母机企业
            if is_capitalized:
                multiplier = Decimal("2.2")  # 资本化：成本 × 2.2
                formula = f"无形资产成本 × 2.2 = {expense} × 2.2"
            else:
                multiplier = Decimal("1.2")  # 费用化：实际发生额 × 1.2
                formula = f"实际发生额 × 1.2 = {expense} × 1.2"
            deduction_rate = "120%"
        else:
            # 一般企业
            if is_capitalized:
                multiplier = Decimal("2")  # 资本化：成本 × 2
                formula = f"无形资产成本 × 2 = {expense} × 2"
            else:
                multiplier = Decimal("2")  # 费用化：实际发生额 × 2
                formula = f"实际发生额 × 2 = {expense} × 2"
            deduction_rate = "200%"

        # 计算可以税前扣除的金额
        deduction_amount = expense * multiplier
        super_deduction = expense * (multiplier - 1)

        record = {
            'is_eligible': True,
            'industry_code': industry_code,
            'is_preferred': self.is_preferred_industry(industry_code),
            'is_capitalized': is_capitalized,
            'original_expense': round_money(expense),
            'multiplier': multiplier,
            'formula': formula,
            'deduction_amount': round_money(deduction_amount),
            'deduction_rate': deduction_rate,
            'super_deduction': round_money(super_deduction),  # 加计扣除部分
            'normal_deduction': round_money(expense),  # 正常扣除部分
            'additional_deduction': round_money(super_deduction)  # 额外加计扣除部分
        }

        self.deduction_records.append(record)
        return record

    def calculate_rd_deduction_summary(
        self,
        rd_expenses: List[Dict[str, Any]],
        industry_code: str
    ) -> Dict[str, Any]:
        """
        计算研发费用加计扣除汇总

        Args:
            rd_expenses: 研发费用明细列表
            industry_code: 行业代码

        Returns:
            dict: 汇总结果
        """
        total_expense = Decimal("0")
        total_deduction = Decimal("0")
        total_super = Decimal("0")
        details = []

        for expense in rd_expenses:
            result = self.calculate_rd_super_deduction(
                rd_expense=Decimal(str(expense['amount'])),
                is_capitalized=expense.get('is_capitalized', False),
                industry_code=industry_code
            )
            details.append(result)

            if result['is_eligible']:
                total_expense += Decimal(str(expense['amount']))
                total_deduction += result['deduction_amount']
                total_super += result['super_deduction']

        return {
            'industry_code': industry_code,
            'is_industry_excluded': self.is_industry_excluded(industry_code),
            'total_rd_expense': round_money(total_expense),
            'total_deduction_amount': round_money(total_deduction),
            'total_super_deduction': round_money(total_super),
            'effective_deduction_rate': f"{total_deduction / total_expense * 100:.0f}%" if total_expense > 0 else "N/A",
            'detail_count': len(details),
            'details': details
        }


class DisabledEmployeeSuperDeductionCalculator:
    """
    残疾人工资加计扣除计算器

    安置残疾人员的工资，可以按2倍加计扣除应纳税所得额
    """

    MULTIPLIER = Decimal("2")  # 加计扣除倍数

    def calculate_disabled_super_deduction(
        self,
        disabled_wages: Decimal,
        normal_wages: Decimal = Decimal("0")
    ) -> Dict[str, Any]:
        """
        计算残疾人工资加计扣除

        Args:
            disabled_wages: 残疾人工资总额
            normal_wages: 正常员工工资总额（可选）

        Returns:
            dict: 加计扣除计算结果
        """
        wages = Decimal(str(disabled_wages))

        deduction_amount = wages * self.MULTIPLIER
        super_deduction = wages  # 加计扣除部分等于工资总额

        return {
            'disabled_wages': round_money(wages),
            'deduction_amount': round_money(deduction_amount),
            'super_deduction': round_money(super_deduction),
            'formula': f"残疾人工资 × {self.MULTIPLIER} = {wages} × 2",
            'deduction_rate': "200%",
            'note': '安置残疾人员的工资可以按2倍加计扣除应纳税所得额'
        }


class BasicResearchSuperDeductionCalculator:
    """
    基础研究支出加计扣除计算器

    出资给非营利单位用于基础研究的支出费用：
    - 高校、政府性自然科学基金
    - 可以在税前按2倍加计扣除应纳税所得额
    """

    MULTIPLIER = Decimal("2")  # 加计扣除倍数
    ELIGIBLE_INSTITUTIONS = [
        'university',  # 高校
        'government_science_fund',  # 政府性自然科学基金
        'research_institute',  # 科研机构
        'public_institution',  # 公立事业单位
    ]

    def __init__(self):
        """初始化基础研究支出加计扣除计算器"""
        self.deduction_records = []

    def is_eligible_institution(self, institution_type: str) -> bool:
        """
        判断是否是符合条件的机构

        Args:
            institution_type: 机构类型

        Returns:
            bool: 是否符合条件
        """
        return institution_type.lower() in [i.lower() for i in self.ELIGIBLE_INSTITUTIONS]

    def calculate_basic_research_deduction(
        self,
        contribution_amount: Decimal,
        institution_type: str,
        institution_name: str = ""
    ) -> Dict[str, Any]:
        """
        计算基础研究支出加计扣除

        Args:
            contribution_amount: 捐赠/出资金额
            institution_type: 机构类型
            institution_name: 机构名称（可选）

        Returns:
            dict: 加计扣除计算结果
        """
        amount = Decimal(str(contribution_amount))

        if not self.is_eligible_institution(institution_type):
            return {
                'is_eligible': False,
                'reason': f'机构类型 {institution_type} 不符合基础研究支出加计扣除条件',
                'contribution_amount': amount,
                'deduction_amount': Decimal("0"),
                'super_deduction': Decimal("0")
            }

        deduction_amount = amount * self.MULTIPLIER
        super_deduction = amount  # 加计扣除部分等于出资额

        record = {
            'is_eligible': True,
            'institution_type': institution_type,
            'institution_name': institution_name,
            'contribution_amount': round_money(amount),
            'deduction_amount': round_money(deduction_amount),
            'super_deduction': round_money(super_deduction),
            'formula': f"出资额 × {self.MULTIPLIER} = {amount} × 2",
            'deduction_rate': "200%",
            'note': '出资给非营利单位用于基础研究的支出可按2倍加计扣除'
        }

        self.deduction_records.append(record)
        return record


class EnterpriseIncomeTaxRateCalculator:
    """
    企业所得税税率计算器

    三种税率优惠：
    1. 基本税率：25%（居民企业，境内有机构和场所的境内外收入）
    2. 小型微利企业：20%（年应纳税所得额<300万，人数<300，资产<5000万）
    3. 高新技术企业/技术先进型服务企业：15%
    """

    def __init__(self):
        """初始化企业所得税税率计算器"""
        self.tax_rate_info = {
            'standard': {
                'rate': Decimal("0.25"),
                'name': '基本税率',
                'condition': '居民企业，境内有机构场所的境内外收入'
            },
            'small_micro': {
                'rate': Decimal("0.20"),
                'name': '小型微利企业优惠税率',
                'condition': '年应纳税所得额<300万，人数<300，资产<5000万'
            },
            'high_tech': {
                'rate': Decimal("0.15"),
                'name': '高新技术企业/技术先进型服务企业优惠税率',
                'condition': '国家重点扶持的高新技术企业、经认定的技术先进型服务企业'
            }
        }

    def determine_tax_rate(
        self,
        enterprise_info: Dict[str, Any],
        taxable_income: Decimal
    ) -> Dict[str, Any]:
        """
        确定企业适用的所得税税率

        Args:
            enterprise_info: 企业信息，包含：
                - is_high_tech: 是否高新技术企业
                - is_tech_service: 是否技术先进型服务企业
                - annual_income: 年收入（用于小微判断）
                - total_assets: 资产总额（用于小微判断）
                - employees: 员工人数（用于小微判断）
            taxable_income: 应纳税所得额

        Returns:
            dict: 税率确定结果
        """
        income = Decimal(str(taxable_income))

        # 优先判断是否适用高新技术或技术先进型服务企业优惠
        if enterprise_info.get('is_high_tech', False):
            return {
                'applicable_rate': Decimal("0.15"),
                'rate_type': 'high_tech',
                'rate_info': self.tax_rate_info['high_tech'],
                'reason': '企业为高新技术企业'
            }

        if enterprise_info.get('is_tech_service', False):
            return {
                'applicable_rate': Decimal("0.15"),
                'rate_type': 'high_tech',
                'rate_info': self.tax_rate_info['high_tech'],
                'reason': '企业为技术先进型服务企业'
            }

        # 判断是否适用小型微利企业优惠
        # 条件：年应纳税所得额<300万，人数<300，资产<5000万
        annual_income = Decimal(str(enterprise_info.get('annual_income', 0)))
        total_assets = Decimal(str(enterprise_info.get('total_assets', 0)))
        employees = enterprise_info.get('employees', 0)

        if (income < 3000000 and
            annual_income < 3000000 and
            total_assets < 50000000 and
            employees < 300):
            return {
                'applicable_rate': Decimal("0.20"),
                'rate_type': 'small_micro',
                'rate_info': self.tax_rate_info['small_micro'],
                'reason': '企业符合小型微利企业条件',
                'conditions_met': {
                    'taxable_income': f"{income} < 300万 ✓",
                    'annual_income': f"{annual_income} < 300万 ✓",
                    'total_assets': f"{total_assets} < 5000万 ✓",
                    'employees': f"{employees} < 300人 ✓"
                }
            }

        # 标准税率
        return {
            'applicable_rate': Decimal("0.25"),
            'rate_type': 'standard',
            'rate_info': self.tax_rate_info['standard'],
            'reason': '企业适用基本税率'
        }

    def calculate_tax(
        self,
        taxable_income: Decimal,
        tax_rate: Decimal
    ) -> Dict[str, Any]:
        """
        计算企业所得税

        Args:
            taxable_income: 应纳税所得额
            tax_rate: 税率

        Returns:
            dict: 税额计算结果
        """
        income = Decimal(str(taxable_income))
        rate = Decimal(str(tax_rate))

        if income < 0:
            return {
                'taxable_income': income,
                'tax_rate': rate,
                'tax_amount': Decimal("0"),
                'is_loss': True,
                'note': '亏损年度无需缴纳企业所得税'
            }

        tax_amount = round_money(income * rate)

        return {
            'taxable_income': round_money(income),
            'tax_rate': rate,
            'tax_amount': tax_amount,
            'effective_rate': round_money(rate * 100),
            'is_loss': False
        }


class IntegratedTaxCalculator:
    """
    综合税务计算器

    整合固定资产折旧、研发费用加计扣除、残疾人工资加计扣除、基础研究支出加计扣除
    计算最终应纳税所得额和应纳税额
    """

    def __init__(self):
        """初始化综合税务计算器"""
        self.fixed_asset_calc = FixedAssetDepreciationCalculator()
        self.rd_calc = RDSuperDeductionCalculator()
        self.disabled_calc = DisabledEmployeeSuperDeductionCalculator()
        self.basic_research_calc = BasicResearchSuperDeductionCalculator()
        self.rate_calc = EnterpriseIncomeTaxRateCalculator()

    def calculate_comprehensive_tax(
        self,
        accounting_profit: Decimal,
        enterprise_info: Dict[str, Any],
        tax_adjustments: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        综合计算企业所得税

        Args:
            accounting_profit: 会计利润
            enterprise_info: 企业信息
            tax_adjustments: 纳税调整项，包含：
                - fixed_assets: 固定资产折旧调整
                - rd_expenses: 研发费用
                - disabled_wages: 残疾人工资
                - basic_research: 基础研究支出
                - other_add_adjustments: 其他调增项
                - other_sub_adjustments: 其他调减项

        Returns:
            dict: 综合计算结果
        """
        profit = Decimal(str(accounting_profit))

        # 1. 纳税调整增加项
        total_add = Decimal("0")
        add_details = []

        # 固定资产折旧差异（会计折旧 > 税法折旧的部分需要调增）
        if 'fixed_asset_adjustments' in tax_adjustments:
            for adj in tax_adjustments['fixed_asset_adjustments']:
                diff = Decimal(str(adj.get('difference', 0)))
                if diff > 0:
                    total_add += diff
                    add_details.append({
                        'type': '固定资产折旧差异',
                        'amount': round_money(diff),
                        'note': adj.get('note', '')
                    })

        # 其他调增项
        if 'other_add_adjustments' in tax_adjustments:
            for adj in tax_adjustments['other_add_adjustments']:
                amount = Decimal(str(adj['amount']))
                total_add += amount
                add_details.append({
                    'type': adj.get('type', '其他调增'),
                    'amount': round_money(amount)
                })

        # 2. 纳税调整减少项
        total_sub = Decimal("0")
        sub_details = []

        # 研发费用加计扣除
        if 'rd_expenses' in tax_adjustments:
            rd_result = self.rd_calc.calculate_rd_deduction_summary(
                rd_expenses=tax_adjustments['rd_expenses'],
                industry_code=enterprise_info.get('industry_code', 'general')
            )
            if rd_result['is_industry_excluded']:
                rd_super = Decimal("0")
            else:
                rd_super = rd_result['total_super_deduction']
            total_sub += rd_super
            sub_details.append({
                'type': '研发费用加计扣除',
                'amount': round_money(rd_super),
                'detail': rd_result
            })

        # 残疾人工资加计扣除
        if 'disabled_wages' in tax_adjustments:
            disabled_result = self.disabled_calc.calculate_disabled_super_deduction(
                disabled_wages=tax_adjustments['disabled_wages']
            )
            total_sub += disabled_result['super_deduction']
            sub_details.append({
                'type': '残疾人工资加计扣除',
                'amount': disabled_result['super_deduction'],
                'detail': disabled_result
            })

        # 基础研究支出加计扣除
        if 'basic_research' in tax_adjustments:
            basic_result = self.basic_research_calc.calculate_basic_research_deduction(
                contribution_amount=tax_adjustments['basic_research']['amount'],
                institution_type=tax_adjustments['basic_research']['institution_type'],
                institution_name=tax_adjustments['basic_research'].get('name', '')
            )
            if basic_result['is_eligible']:
                total_sub += basic_result['super_deduction']
                sub_details.append({
                    'type': '基础研究支出加计扣除',
                    'amount': basic_result['super_deduction'],
                    'detail': basic_result
                })

        # 其他调减项
        if 'other_sub_adjustments' in tax_adjustments:
            for adj in tax_adjustments['other_sub_adjustments']:
                amount = Decimal(str(adj['amount']))
                total_sub += amount
                sub_details.append({
                    'type': adj.get('type', '其他调减'),
                    'amount': round_money(amount)
                })

        # 3. 计算应纳税所得额
        taxable_income = profit + total_add - total_sub

        # 4. 确定税率并计算税额
        rate_result = self.rate_calc.determine_tax_rate(enterprise_info, taxable_income)
        tax_result = self.rate_calc.calculate_tax(taxable_income, rate_result['applicable_rate'])

        return {
            'accounting_profit': round_money(profit),
            'adjustments': {
                'total_add': round_money(total_add),
                'total_sub': round_money(total_sub),
                'add_details': add_details,
                'sub_details': sub_details
            },
            'taxable_income': round_money(taxable_income),
            'tax_rate': rate_result,
            'income_tax': tax_result,
            'summary': {
                '会计利润': round_money(profit),
                '纳税调增': round_money(total_add),
                '纳税调减': round_money(total_sub),
                '应纳税所得额': round_money(taxable_income),
                '适用税率': f"{rate_result['applicable_rate'] * 100}%",
                '应纳税额': tax_result['tax_amount']
            }
        }


class VentureCapitalInvestmentDeductionCalculator:
    """
    创业投资企业投资抵扣计算器

    政策要点：
    - 创业投资企业通过股权投资方式投资于未上市的中小高新技术企业
    - 投资期限满2年（24个月）及以上
    - 在股权持有满2年的当年，按投资额的70%抵扣应纳税所得额
    - 若当年应纳税所得额不足以抵扣，可向后结转抵扣
    """

    DEDUCTION_RATE = Decimal("0.70")  # 抵扣比例
    MIN_HOLDING_YEARS = 2  # 最低持股年限

    def __init__(self):
        """初始化创业投资企业投资抵扣计算器"""
        self.investment_records = []  # 投资记录
        self.deduction_records = []  # 抵扣记录

    def validate_investment(
        self,
        investment_info: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        验证投资是否符合抵扣条件

        Args:
            investment_info: 投资信息，包含：
                - investment_date: 投资日期
                - target_company: 被投资企业
                - investment_amount: 投资金额
                - target_is_high_tech: 被投资企业是否为高新技术企业
                - target_is_listed: 被投资企业是否上市
                - target_is_small_medium: 被投资企业是否为中小型企业

        Returns:
            dict: 验证结果
        """
        errors = []
        warnings = []

        # 检查被投资企业是否为非上市高新技术企业
        if investment_info.get('target_is_listed', False):
            errors.append('被投资企业已上市，不符合条件')

        if not investment_info.get('target_is_high_tech', False):
            errors.append('被投资企业不是高新技术企业，不符合条件')

        if not investment_info.get('target_is_small_medium', True):
            warnings.append('被投资企业可能不是中小型企业，需确认')

        # 检查投资金额
        investment_amount = Decimal(str(investment_info.get('investment_amount', 0)))
        if investment_amount <= 0:
            errors.append('投资金额必须大于0')

        return {
            'is_valid': len(errors) == 0,
            'errors': errors,
            'warnings': warnings,
            'investment_amount': investment_amount
        }

    def calculate_deduction(
        self,
        investment_amount: Decimal,
        holding_years: int
    ) -> Dict[str, Any]:
        """
        计算可抵扣金额

        Args:
            investment_amount: 投资金额
            holding_years: 持股年限

        Returns:
            dict: 抵扣计算结果
        """
        amount = Decimal(str(investment_amount))

        if holding_years < self.MIN_HOLDING_YEARS:
            return {
                'is_eligible': False,
                'reason': f'持股年限不足{self.MIN_HOLDING_YEARS}年，当前持股{holding_years}年',
                'investment_amount': amount,
                'holding_years': holding_years,
                'deduction_amount': Decimal("0"),
                'deducted_amount': Decimal("0"),
                'remaining_deductible': Decimal("0")
            }

        deduction_amount = amount * self.DEDUCTION_RATE

        record = {
            'is_eligible': True,
            'investment_amount': amount,
            'holding_years': holding_years,
            'deduction_rate': f"{self.DEDUCTION_RATE * 100}%",
            'deduction_amount': round_money(deduction_amount),
            'formula': f'投资额 × 70% = {amount} × 70% = {deduction_amount}',
            'note': f'持股满{holding_years}年，可按投资额的70%抵扣应纳税所得额'
        }

        self.deduction_records.append(record)
        return record

    def apply_deduction(
        self,
        deduction_amount: Decimal,
        current_year_taxable_income: Decimal
    ) -> Dict[str, Any]:
        """
        抵扣应纳税所得额

        Args:
            deduction_amount: 可抵扣金额（投资额的70%）
            current_year_taxable_income: 当年应纳税所得额

        Returns:
            dict: 抵扣结果
        """
        deduction = Decimal(str(deduction_amount))
        taxable_income = Decimal(str(current_year_taxable_income))

        if taxable_income <= 0:
            # 当年无应纳税所得额或亏损，不可抵扣
            return {
                'can_deduct': False,
                'reason': '当年应纳税所得额为负或零，不可抵扣',
                'deduction_amount': deduction,
                'actual_deducted': Decimal("0"),
                'remaining_deductible': deduction,
                'carried_forward': True,
                'carried_forward_years': None  # 无期限限制
            }

        # 计算实际抵扣金额
        actual_deducted = min(deduction, taxable_income)
        remaining = deduction - actual_deducted

        return {
            'can_deduct': True,
            'deduction_amount': deduction,
            'actual_deducted': round_money(actual_deducted),
            'remaining_deductible': round_money(remaining),
            'remaining_taxable_income': round_money(taxable_income - actual_deducted),
            'carried_forward': remaining > 0,
            'carried_forward_years': None if not remaining else '无限期结转'
        }


class SpecialEquipmentTaxCreditCalculator:
    """
    专用设备投资额抵免计算器

    政策要点：
    - 企业购置并实际使用环境保护、节能节水、安全生产专用设备
    - 可按专用设备投资额的10%从应纳税额中抵免
    - 若当年应纳税额不足抵免，可向后5个纳税年度结转抵免
    - 设备在5年内转让、出租的，应停止优惠并补缴已抵免的税款
    """

    CREDIT_RATE = Decimal("0.10")  # 抵免比例
    CARRY_FORWARD_YEARS = 5  # 结转年限
    EQUIPMENT_TYPES = [
        'environmental_protection',  # 环境保护专用设备
        'energy_water_saving',  # 节能节水专用设备
        'safety_production'  # 安全生产专用设备
    ]

    def __init__(self):
        """初始化专用设备投资额抵免计算器"""
        self.equipment_records = []  # 设备记录
        self.credit_records = []  # 抵免记录

    def is_eligible_equipment(self, equipment_type: str) -> bool:
        """
        判断是否为准予抵免的专用设备类型

        Args:
            equipment_type: 设备类型

        Returns:
            bool: 是否符合条件
        """
        return equipment_type.lower() in [t.lower() for t in self.EQUIPMENT_TYPES]

    def calculate_credit(
        self,
        equipment_info: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        计算专用设备投资额抵免

        Args:
            equipment_info: 设备信息，包含：
                - equipment_type: 设备类型
                - purchase_date: 购置日期
                - investment_amount: 投资额
                - is_self_use: 是否自用
                - original_credit_used: 以前年度已抵免金额（用于再次购置同一设备）

        Returns:
            dict: 抵免计算结果
        """
        equipment_type = equipment_info.get('equipment_type', '')
        investment_amount = Decimal(str(equipment_info.get('investment_amount', 0)))

        # 检查设备类型
        if not self.is_eligible_equipment(equipment_type):
            return {
                'is_eligible': False,
                'reason': f'设备类型 "{equipment_type}" 不在优惠目录内',
                'equipment_type': equipment_type,
                'investment_amount': investment_amount,
                'credit_amount': Decimal("0"),
                'credit_rate': '0%'
            }

        # 检查投资金额
        if investment_amount <= 0:
            return {
                'is_eligible': False,
                'reason': '投资金额必须大于0',
                'equipment_type': equipment_type,
                'investment_amount': Decimal("0"),
                'credit_amount': Decimal("0"),
                'credit_rate': '0%'
            }

        # 计算抵免金额
        credit_amount = investment_amount * self.CREDIT_RATE

        record = {
            'is_eligible': True,
            'equipment_type': equipment_type,
            'purchase_date': equipment_info.get('purchase_date'),
            'investment_amount': round_money(investment_amount),
            'credit_rate': f"{self.CREDIT_RATE * 100}%",
            'credit_amount': round_money(credit_amount),
            'formula': f'投资额 × 10% = {investment_amount} × 10% = {credit_amount}',
            'is_self_use': equipment_info.get('is_self_use', True),
            'note': '自购置并投入使用年度起可享受抵免'
        }

        self.equipment_records.append(record)
        return record

    def apply_credit(
        self,
        credit_amount: Decimal,
        current_year_tax: Decimal,
        previous_carried_forward: Decimal = Decimal("0")
    ) -> Dict[str, Any]:
        """
        抵免应纳税额

        Args:
            credit_amount: 可抵免金额
            current_year_tax: 当年应纳税额
            previous_carried_forward: 以前年度结转的可抵免金额

        Returns:
            dict: 抵免结果
        """
        credit = Decimal(str(credit_amount))
        carried_forward = Decimal(str(previous_carried_forward))
        total_credit = credit + carried_forward
        current_tax = Decimal(str(current_year_tax))

        if current_tax <= 0:
            return {
                'can_credit': False,
                'reason': '当年应纳税额为负或零，不可抵免',
                'total_credit': total_credit,
                'current_year_credit': Decimal("0"),
                'carried_forward_credit': carried_forward,
                'remaining_credit': total_credit,
                'carried_forward_years_left': self.CARRY_FORWARD_YEARS
            }

        # 计算实际抵免金额
        actual_credit = min(total_credit, current_tax)
        remaining = total_credit - actual_credit

        # 确定结转剩余年限
        carried_forward_years_left = None
        if remaining > 0:
            carried_forward_years_left = self.CARRY_FORWARD_YEARS

        record = {
            'can_credit': True,
            'total_credit': round_money(total_credit),
            'current_year_credit': round_money(actual_credit),
            'original_credit': round_money(credit),
            'carried_forward_credit': round_money(carried_forward),
            'remaining_credit': round_money(remaining),
            'remaining_tax': round_money(current_tax - actual_credit),
            'carried_forward': remaining > 0,
            'carried_forward_years_left': carried_forward_years_left,
            'note': f'抵免后剩余可结转{remaining}，结转年限{carried_forward_years_left}年'
        }

        self.credit_records.append(record)
        return record

    def check_transfer_rental_violation(
        self,
        equipment_id: str,
        transfer_date: date,
        years_since_purchase: int
    ) -> Dict[str, Any]:
        """
        检查设备转让/出租是否违规

        Args:
            equipment_id: 设备记录ID
            transfer_date: 转让/出租日期
            years_since_purchase: 购置年限

        Returns:
            dict: 检查结果
        """
        if years_since_purchase < self.CARRY_FORWARD_YEARS:
            return {
                'is_violation': True,
                'reason': f'设备在购置后{years_since_purchase}年内转让/出租，违反优惠条件',
                'equipment_id': equipment_id,
                'years_since_purchase': years_since_purchase,
                'penalty_years_remaining': self.CARRY_FORWARD_YEARS - years_since_purchase,
                'action': '应停止享受企业所得税优惠，并补缴已抵免的企业所得税税款'
            }

        return {
            'is_violation': False,
            'reason': '设备已使用超过5年，转让/出租不违规',
            'equipment_id': equipment_id,
            'years_since_purchase': years_since_purchase
        }

    def get_credit_summary(self) -> Dict[str, Any]:
        """
        获取抵免汇总信息

        Returns:
            dict: 汇总信息
        """
        total_investment = sum(Decimal(str(r.get('investment_amount', 0))) for r in self.equipment_records)
        total_credit = sum(Decimal(str(r.get('credit_amount', 0))) for r in self.equipment_records)

        return {
            'total_equipment_count': len(self.equipment_records),
            'total_investment_amount': round_money(total_investment),
            'total_credit_amount': round_money(total_credit),
            'remaining_credit': round_money(total_credit),
            'carry_forward_years': self.CARRY_FORWARD_YEARS,
            'equipment_details': self.equipment_records
        }