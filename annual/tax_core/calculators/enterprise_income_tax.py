# -*- coding: utf-8 -*-
# 【自动生成】由 税金底稿/sync_tax_core.py 从 税金底稿自动填报/tax_core 同步，禁止手改。
# 修改计算逻辑请改权威源后重新执行同步脚本。
"""
企业纳税人类型检验与企业所得税计算机制
提供全面的企业纳税人类型识别和企业所得税计算功能
"""

from decimal import Decimal
from typing import Dict, Any, List, Optional, Tuple
import logging
from pathlib import Path

from annual.tax_core.config.manager import ConfigManager
from annual.tax_core.exceptions import TaxCalculationError, ValidationError
from annual.tax_core.calculators.tax_adjustment import TaxAdjustment
from annual.tax_core.helpers import round_money, safe_float

logger = logging.getLogger(__name__)


class TaxpayerTypeInspector:
    """
    纳税人类型检验与分类系统
    识别和分类不同类型的企业纳税人
    """

    def __init__(self, config_path: Optional[str] = None, config_manager: Optional[ConfigManager] = None):
        """
        初始化纳税人类型检验器

        Args:
            config_path: 配置文件路径
            config_manager: 配置管理器实例（可选）
        """
        if config_manager is not None:
            self.config = config_manager
        else:
            self.config = ConfigManager(config_path)

    def identify_taxpayer_type(
        self, 
        enterprise_info: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        识别纳税人类型

        Args:
            enterprise_info: 企业信息字典，包含：
                - business_type: 企业类型 (limited_company/individual_enterprise/partnership/sole_proprietorship)
                - registered_location: 注册地 (China/Abroad)
                - actual_management_location: 实际管理机构所在地 (China/Abroad)
                - annual_income: 年应纳税所得额
                - total_assets: 资产总额
                - employees: 从业人数

        Returns:
            dict: 纳税人类型信息
        """
        # 基本类型识别
        business_type = enterprise_info.get('business_type', 'limited_company')
        registered_location = enterprise_info.get('registered_location', 'China')
        actual_management_location = enterprise_info.get('actual_management_location', 'China')

        # 居民企业 vs 非居民企业
        is_resident = self._identify_resident_enterprise(
            registered_location, actual_management_location
        )

        # 小微企业识别
        is_small_micro = False
        small_micro_info = None
        if business_type == 'limited_company' and is_resident:
            annual_income = enterprise_info.get('annual_income', 0)
            total_assets = enterprise_info.get('total_assets', 0)
            employees = enterprise_info.get('employees', 0)
            small_micro_info = self._identify_small_micro_enterprise(
                annual_income, total_assets, employees
            )
            is_small_micro = small_micro_info.get('qualified', False)

        # 一般纳税人识别
        is_general_taxpayer = self._identify_general_taxpayer(enterprise_info)

        return {
            'business_type': business_type,
            'is_resident': is_resident,
            'is_small_micro': is_small_micro,
            'is_general_taxpayer': is_general_taxpayer,
            'small_micro_info': small_micro_info,
            'resident_info': {
                'registered_location': registered_location,
                'actual_management_location': actual_management_location
            },
            'taxpayer_category': self._get_taxpayer_category(
                business_type, is_resident, is_small_micro, is_general_taxpayer
            )
        }

    def _identify_resident_enterprise(
        self, 
        registered_location: str, 
        actual_management_location: str
    ) -> bool:
        """
        识别居民企业

        居民企业：依法在中国境内成立，或者依照外国（地区）法律成立但实际管理机构在中国境内的企业

        Args:
            registered_location: 注册地
            actual_management_location: 实际管理机构所在地

        Returns:
            bool: 是否为居民企业
        """
        return registered_location == 'China' or actual_management_location == 'China'

    def _identify_small_micro_enterprise(
        self, 
        annual_income: float, 
        total_assets: float, 
        employees: int
    ) -> Dict[str, Any]:
        """
        识别小微企业

        小微企业标准：
        - 年应纳税所得额 ≤ 300万
        - 资产总额 ≤ 5000万
        - 从业人数 ≤ 300人

        Args:
            annual_income: 年应纳税所得额
            total_assets: 资产总额
            employees: 从业人数

        Returns:
            dict: 小微企业资格信息
        """
        policy = self.config.get_small_micro_policy()

        income_threshold = Decimal(str(policy.get('annual_income_threshold', 3000000)))
        asset_threshold = Decimal(str(policy.get('asset_threshold', 50000000)))
        employee_threshold = policy.get('employee_threshold', 300)

        income_ok = Decimal(str(annual_income)) <= income_threshold
        asset_ok = Decimal(str(total_assets)) <= asset_threshold
        employee_ok = employees <= employee_threshold
        qualified = income_ok and asset_ok and employee_ok

        return {
            'qualified': qualified,
            'annual_income': round_money(annual_income),
            'income_threshold': income_threshold,
            'income_ok': income_ok,
            'total_assets': round_money(total_assets),
            'asset_threshold': asset_threshold,
            'asset_ok': asset_ok,
            'employees': employees,
            'employee_threshold': employee_threshold,
            'employee_ok': employee_ok
        }

    def _identify_general_taxpayer(self, enterprise_info: Dict[str, Any]) -> bool:
        """
        识别一般纳税人

        一般纳税人标准：
        - 年销售额超过500万
        - 或虽未超过但主动申请

        Args:
            enterprise_info: 企业信息

        Returns:
            bool: 是否为一般纳税人
        """
        annual_sales = enterprise_info.get('annual_sales', 0)
        apply_general = enterprise_info.get('apply_general', False)
        
        # 一般纳税人标准：年销售额超过500万
        general_threshold = 5000000
        return annual_sales >= general_threshold or apply_general

    def _get_taxpayer_category(
        self, 
        business_type: str, 
        is_resident: bool, 
        is_small_micro: bool, 
        is_general_taxpayer: bool
    ) -> str:
        """
        获取纳税人分类

        Args:
            business_type: 企业类型
            is_resident: 是否居民企业
            is_small_micro: 是否小微企业
            is_general_taxpayer: 是否一般纳税人

        Returns:
            str: 纳税人分类
        """
        if not is_resident:
            return "非居民企业"

        if business_type == 'limited_company':
            if is_small_micro:
                return "居民企业-小微企业"
            elif is_general_taxpayer:
                return "居民企业-一般纳税人"
            else:
                return "居民企业-其他"
        elif business_type == 'sole_proprietorship':
            return "个体工商户"
        elif business_type == 'partnership':
            return "合伙企业"
        elif business_type == 'individual_enterprise':
            return "个人独资企业"
        else:
            return "其他"


class EnterpriseIncomeTaxCalculator:
    """
    企业所得税计算机制
    实现双轨计算、不征税收入识别、免税收入处理等功能
    """

    def __init__(self, config_path: Optional[str] = None, config_manager: Optional[ConfigManager] = None):
        """
        初始化企业所得税计算器

        Args:
            config_path: 配置文件路径
            config_manager: 配置管理器实例（可选）
        """
        if config_manager is not None:
            self.config = config_manager
            self.tax_adjustment = TaxAdjustment(config_manager=config_manager)
            self.taxpayer_inspector = TaxpayerTypeInspector(config_manager=config_manager)
        else:
            self.config = ConfigManager(config_path)
            self.tax_adjustment = TaxAdjustment(config_path)
            self.taxpayer_inspector = TaxpayerTypeInspector(config_path)

    def calculate_income_tax(
        self, 
        financial_data: Dict[str, Any],
        enterprise_info: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        计算企业所得税

        Args:
            financial_data: 财务数据
            enterprise_info: 企业信息

        Returns:
            dict: 企业所得税计算结果
        """
        # 纳税人类型识别
        taxpayer_info = self.taxpayer_inspector.identify_taxpayer_type(enterprise_info)

        # 计算应纳税所得额（双轨计算）
        direct_method_result = self._calculate_taxable_income_direct(financial_data)
        indirect_method_result = self._calculate_taxable_income_indirect(financial_data)

        # 校验两种方法结果
        validation_result = self._validate_taxable_income(
            direct_method_result['taxable_income'],
            indirect_method_result['taxable_income']
        )

        # 确定最终应纳税所得额
        final_taxable_income = validation_result['final_taxable_income']

        # 计算应纳税额
        tax_amount_result = self._calculate_tax_amount(
            final_taxable_income,
            taxpayer_info
        )

        return {
            'taxpayer_info': taxpayer_info,
            'direct_method': direct_method_result,
            'indirect_method': indirect_method_result,
            'validation_result': validation_result,
            'final_result': {
                'taxable_income': final_taxable_income,
                **tax_amount_result
            }
        }

    def _calculate_taxable_income_direct(
        self, 
        financial_data: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        直接法计算应纳税所得额
        应纳税所得额=收入总额-不征税收入-免税收入-各项扣除-以前年度亏损

        Args:
            financial_data: 财务数据

        Returns:
            dict: 直接法计算结果
        """
        # 收入总额
        total_income = Decimal(str(financial_data.get('total_income', 0)))

        # 不征税收入
        non_taxable_income = self._identify_non_taxable_income(financial_data)
        non_taxable_amount = sum(item['amount'] for item in non_taxable_income)

        # 免税收入
        tax_exempt_income = self._identify_tax_exempt_income(financial_data)
        tax_exempt_amount = sum(item['amount'] for item in tax_exempt_income)

        # 各项扣除
        deductions = self._calculate_deductions(financial_data)
        total_deductions = deductions['total_deductions']

        # 以前年度亏损
        previous_loss = Decimal(str(financial_data.get('previous_loss', 0)))

        # 计算应纳税所得额
        taxable_income = (
            total_income - 
            non_taxable_amount - 
            tax_exempt_amount - 
            total_deductions - 
            previous_loss
        )

        return {
            'total_income': round_money(total_income),
            'non_taxable_income': non_taxable_income,
            'non_taxable_amount': round_money(non_taxable_amount),
            'tax_exempt_income': tax_exempt_income,
            'tax_exempt_amount': round_money(tax_exempt_amount),
            'deductions': deductions,
            'total_deductions': round_money(total_deductions),
            'previous_loss': round_money(previous_loss),
            'taxable_income': round_money(max(Decimal('0'), taxable_income))
        }

    def _calculate_taxable_income_indirect(
        self, 
        financial_data: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        间接法计算应纳税所得额
        应纳税所得额=会计利润总额+调增项目-调减项目

        Args:
            financial_data: 财务数据

        Returns:
            dict: 间接法计算结果
        """
        # 会计利润总额
        accounting_profit = Decimal(str(financial_data.get('accounting_profit', 0)))

        # 计算纳税调整
        adjustment_result = self.tax_adjustment.calculate_all_adjustments(financial_data)
        total_adjustment = adjustment_result['summary']['total_adjustment']

        # 计算应纳税所得额
        taxable_income = accounting_profit + total_adjustment

        return {
            'accounting_profit': round_money(accounting_profit),
            'adjustment_result': adjustment_result,
            'total_adjustment': round_money(total_adjustment),
            'taxable_income': round_money(max(Decimal('0'), taxable_income))
        }

    def _validate_taxable_income(
        self, 
        direct_result: Decimal, 
        indirect_result: Decimal
    ) -> Dict[str, Any]:
        """
        验证两种计算方法的结果

        Args:
            direct_result: 直接法结果
            indirect_result: 间接法结果

        Returns:
            dict: 验证结果
        """
        difference = abs(direct_result - indirect_result)
        tolerance = Decimal('0.01')  # 允许 1 分钱的精度误差

        if difference <= tolerance:
            # 两种方法结果一致
            return {
                'consistent': True,
                'difference': round_money(difference),
                'message': '两种计算方法结果一致',
                'final_taxable_income': direct_result
            }
        else:
            # 两种方法结果不一致，使用直接法结果
            logger.warning("两种计算方法结果不一致: 直接法=%s, 间接法=%s", direct_result, indirect_result)
            return {
                'consistent': False,
                'difference': round_money(difference),
                'message': '两种计算方法结果不一致，使用直接法结果',
                'final_taxable_income': direct_result
            }

    def _identify_non_taxable_income(
        self, 
        financial_data: Dict[str, Any]
    ) -> List[Dict[str, Any]]:
        """
        识别不征税收入

        Args:
            financial_data: 财务数据

        Returns:
            list: 不征税收入列表
        """
        non_taxable = []

        # 财政拨款
        financial_appropriation = Decimal(str(financial_data.get('financial_appropriation', 0)))
        if financial_appropriation > 0:
            non_taxable.append({
                'type': 'financial_appropriation',
                'description': '财政拨款',
                'amount': round_money(financial_appropriation)
            })

        # 行政事业性收费
        administrative_fees = Decimal(str(financial_data.get('administrative_fees', 0)))
        if administrative_fees > 0:
            non_taxable.append({
                'type': 'administrative_fees',
                'description': '行政事业性收费',
                'amount': round_money(administrative_fees)
            })

        # 政府性基金
        government_funds = Decimal(str(financial_data.get('government_funds', 0)))
        if government_funds > 0:
            non_taxable.append({
                'type': 'government_funds',
                'description': '政府性基金',
                'amount': round_money(government_funds)
            })

        # 专项用途财政性资金
        special_purpose_funds = Decimal(str(financial_data.get('special_purpose_funds', 0)))
        if special_purpose_funds > 0:
            non_taxable.append({
                'type': 'special_purpose_funds',
                'description': '专项用途财政性资金',
                'amount': round_money(special_purpose_funds)
            })

        return non_taxable

    def _identify_tax_exempt_income(
        self, 
        financial_data: Dict[str, Any]
    ) -> List[Dict[str, Any]]:
        """
        识别免税收入

        Args:
            financial_data: 财务数据

        Returns:
            list: 免税收入列表
        """
        tax_exempt = []

        # 国债利息收入
        treasury_interest = Decimal(str(financial_data.get('treasury_interest', 0)))
        if treasury_interest > 0:
            tax_exempt.append({
                'type': 'treasury_interest',
                'description': '国债利息收入',
                'amount': round_money(treasury_interest)
            })

        # 符合条件的投资收益
        qualified_investment_income = Decimal(str(financial_data.get('qualified_investment_income', 0)))
        if qualified_investment_income > 0:
            tax_exempt.append({
                'type': 'qualified_investment_income',
                'description': '符合条件的投资收益',
                'amount': round_money(qualified_investment_income)
            })

        # 非营利性组织收入
        non_profit_income = Decimal(str(financial_data.get('non_profit_income', 0)))
        if non_profit_income > 0:
            tax_exempt.append({
                'type': 'non_profit_income',
                'description': '非营利性组织收入',
                'amount': round_money(non_profit_income)
            })

        # 科研机构、高等学校及个人研究资金收入
        research_funds = Decimal(str(financial_data.get('research_funds', 0)))
        if research_funds > 0:
            tax_exempt.append({
                'type': 'research_funds',
                'description': '科研机构、高等学校及个人研究资金收入',
                'amount': round_money(research_funds)
            })

        # 中国保险保障基金有限责任公司特定收入
        insurance_guarantee_fund = Decimal(str(financial_data.get('insurance_guarantee_fund', 0)))
        if insurance_guarantee_fund > 0:
            tax_exempt.append({
                'type': 'insurance_guarantee_fund',
                'description': '中国保险保障基金有限责任公司特定收入',
                'amount': round_money(insurance_guarantee_fund)
            })

        # 地方政府债券利息收入
        local_bond_interest = Decimal(str(financial_data.get('local_bond_interest', 0)))
        if local_bond_interest > 0:
            tax_exempt.append({
                'type': 'local_bond_interest',
                'description': '地方政府债券利息收入',
                'amount': round_money(local_bond_interest)
            })

        return tax_exempt

    def _calculate_deductions(
        self, 
        financial_data: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        计算各项扣除

        Args:
            financial_data: 财务数据

        Returns:
            dict: 扣除项目计算结果
        """
        deductions = {}

        # 工资薪金及三项经费
        wages_and_welfare = self._calculate_wages_and_welfare_deductions(financial_data)
        deductions['wages_and_welfare'] = wages_and_welfare

        # 保险类扣除
        insurance_deductions = self._calculate_insurance_deductions(financial_data)
        deductions['insurance'] = insurance_deductions

        # 广告宣传费
        advertising_deduction = self._calculate_advertising_deduction(financial_data)
        deductions['advertising'] = advertising_deduction

        # 业务招待费
        entertainment_deduction = self._calculate_entertainment_deduction(financial_data)
        deductions['entertainment'] = entertainment_deduction

        # 公益性捐赠
        donation_deduction = self._calculate_donation_deduction(financial_data)
        deductions['donation'] = donation_deduction

        # 利息费用
        interest_deduction = self._calculate_interest_deduction(financial_data)
        deductions['interest'] = interest_deduction

        # 其他可扣除项目
        other_deductions = self._calculate_other_deductions(financial_data)
        deductions['other'] = other_deductions

        # 计算总扣除额
        total_deductions = (
            wages_and_welfare['total'] +
            insurance_deductions['total'] +
            advertising_deduction['total'] +
            entertainment_deduction['total'] +
            donation_deduction['total'] +
            interest_deduction['total'] +
            other_deductions['total']
        )

        return {
            **deductions,
            'total_deductions': total_deductions
        }

    def _calculate_wages_and_welfare_deductions(
        self, 
        financial_data: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        计算工资薪金及三项经费扣除

        Args:
            financial_data: 财务数据

        Returns:
            dict: 工资薪金及三项经费扣除结果
        """
        # 工资薪金（全额扣除）
        wages = Decimal(str(financial_data.get('wages', 0)))

        # 职工福利费（14%限额）
        welfare_expense = Decimal(str(financial_data.get('welfare_expense', 0)))
        welfare_limit = wages * Decimal('0.14')
        welfare_deduction = min(welfare_expense, welfare_limit)

        # 工会经费（2%限额）
        union_expense = Decimal(str(financial_data.get('union_expense', 0)))
        union_limit = wages * Decimal('0.02')
        union_deduction = min(union_expense, union_limit)

        # 职工教育经费（8%限额，可结转）
        education_expense = Decimal(str(financial_data.get('education_expense', 0)))
        education_limit = wages * Decimal('0.08')
        education_deduction = min(education_expense, education_limit)

        total = wages + welfare_deduction + union_deduction + education_deduction

        return {
            'wages': round_money(wages),
            'welfare': {
                'expense': round_money(welfare_expense),
                'limit': round_money(welfare_limit),
                'deduction': round_money(welfare_deduction)
            },
            'union': {
                'expense': round_money(union_expense),
                'limit': round_money(union_limit),
                'deduction': round_money(union_deduction)
            },
            'education': {
                'expense': round_money(education_expense),
                'limit': round_money(education_limit),
                'deduction': round_money(education_deduction)
            },
            'total': round_money(total)
        }

    def _calculate_insurance_deductions(
        self, 
        financial_data: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        计算保险类扣除

        Args:
            financial_data: 财务数据

        Returns:
            dict: 保险类扣除结果
        """
        # 四险一金（全额扣除）
        social_insurance = Decimal(str(financial_data.get('social_insurance', 0)))

        # 补充养老保险与补充医疗保险（5%限额）
        supplementary_insurance = Decimal(str(financial_data.get('supplementary_insurance', 0)))
        wages = Decimal(str(financial_data.get('wages', 0)))
        supplementary_limit = wages * Decimal('0.05')
        supplementary_deduction = min(supplementary_insurance, supplementary_limit)

        # 商业保险（仅特殊行业允许扣除）
        commercial_insurance = Decimal(str(financial_data.get('commercial_insurance', 0)))
        is_special_industry = financial_data.get('is_special_industry', False)
        commercial_deduction = commercial_insurance if is_special_industry else Decimal('0')

        # 企业财产保险费（全额扣除）
        property_insurance = Decimal(str(financial_data.get('property_insurance', 0)))

        # 雇主责任险、公众责任险（全额扣除）
        liability_insurance = Decimal(str(financial_data.get('liability_insurance', 0)))

        total = (
            social_insurance +
            supplementary_deduction +
            commercial_deduction +
            property_insurance +
            liability_insurance
        )

        return {
            'social_insurance': round_money(social_insurance),
            'supplementary_insurance': {
                'expense': round_money(supplementary_insurance),
                'limit': round_money(supplementary_limit),
                'deduction': round_money(supplementary_deduction)
            },
            'commercial_insurance': {
                'expense': round_money(commercial_insurance),
                'deduction': round_money(commercial_deduction),
                'note': '仅特殊行业允许扣除'
            },
            'property_insurance': round_money(property_insurance),
            'liability_insurance': round_money(liability_insurance),
            'total': round_money(total)
        }

    def _calculate_advertising_deduction(
        self, 
        financial_data: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        计算广告宣传费扣除

        Args:
            financial_data: 财务数据

        Returns:
            dict: 广告宣传费扣除结果
        """
        # 销售收入 = 主营业务收入 + 其他业务收入 + 视同销售收入
        sales_revenue = Decimal(str(financial_data.get('sales_revenue', 0)))

        # 广告宣传费
        advertising_expense = Decimal(str(financial_data.get('advertising_expense', 0)))

        # 烟草行业广告和宣传费全额不得扣除
        is_tobacco_industry = financial_data.get('is_tobacco_industry', False)
        if is_tobacco_industry:
            deduction = Decimal('0')
            carry_forward = advertising_expense
        else:
            # 一般企业 15% 限额
            limit = sales_revenue * Decimal('0.15')
            if advertising_expense <= limit:
                deduction = advertising_expense
                carry_forward = Decimal('0')
            else:
                deduction = limit
                carry_forward = advertising_expense - limit

        return {
            'sales_revenue': round_money(sales_revenue),
            'expense': round_money(advertising_expense),
            'limit': round_money(limit) if not is_tobacco_industry else Decimal('0'),
            'deduction': round_money(deduction),
            'carry_forward': round_money(carry_forward),
            'is_tobacco_industry': is_tobacco_industry,
            'total': round_money(deduction)
        }

    def _calculate_entertainment_deduction(
        self, 
        financial_data: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        计算业务招待费扣除

        Args:
            financial_data: 财务数据

        Returns:
            dict: 业务招待费扣除结果
        """
        # 业务招待费
        entertainment_expense = Decimal(str(financial_data.get('entertainment_expense', 0)))

        # 销售收入
        sales_revenue = Decimal(str(financial_data.get('sales_revenue', 0)))

        # 扣除限额：实际发生额的60%与销售收入的5‰孰低
        limit1 = entertainment_expense * Decimal('0.6')
        limit2 = sales_revenue * Decimal('0.005')
        deduction = min(limit1, limit2)

        return {
            'expense': round_money(entertainment_expense),
            'sales_revenue': round_money(sales_revenue),
            'limit_by_percentage': round_money(limit1),
            'limit_by_revenue': round_money(limit2),
            'deduction': round_money(deduction),
            'total': round_money(deduction)
        }

    def _calculate_donation_deduction(
        self, 
        financial_data: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        计算公益性捐赠扣除

        Args:
            financial_data: 财务数据

        Returns:
            dict: 公益性捐赠扣除结果
        """
        # 公益性捐赠
        donation_expense = Decimal(str(financial_data.get('donation_expense', 0)))

        # 直接捐赠（全额不得扣除）
        direct_donation = Decimal(str(financial_data.get('direct_donation', 0)))

        # 利润总额
        total_profit = Decimal(str(financial_data.get('total_profit', 0)))

        # 扣除限额：利润总额的12%
        limit = total_profit * Decimal('0.12')
        if donation_expense <= limit:
            deduction = donation_expense
            carry_forward = Decimal('0')
        else:
            deduction = limit
            carry_forward = donation_expense - limit

        total = deduction  # 直接捐赠不得扣除

        return {
            'donation_expense': round_money(donation_expense),
            'direct_donation': round_money(direct_donation),
            'total_profit': round_money(total_profit),
            'limit': round_money(limit),
            'deduction': round_money(deduction),
            'carry_forward': round_money(carry_forward),
            'total': round_money(total)
        }

    def _calculate_interest_deduction(
        self, 
        financial_data: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        计算利息费用扣除

        Args:
            financial_data: 财务数据

        Returns:
            dict: 利息费用扣除结果
        """
        # 向金融企业借款利息（全额扣除）
        financial_interest = Decimal(str(financial_data.get('financial_interest', 0)))

        # 向非金融企业借款利息
        non_financial_interest = Decimal(str(financial_data.get('non_financial_interest', 0)))
        loan_amount = Decimal(str(financial_data.get('loan_amount', 0)))
        benchmark_rate = Decimal(str(financial_data.get('benchmark_rate', 0.06)))

        # 按不超过同期同类贷款利率计算的数额扣除
        non_financial_limit = loan_amount * benchmark_rate
        non_financial_deduction = min(non_financial_interest, non_financial_limit)

        total = financial_interest + non_financial_deduction

        return {
            'financial_interest': round_money(financial_interest),
            'non_financial_interest': {
                'expense': round_money(non_financial_interest),
                'limit': round_money(non_financial_limit),
                'deduction': round_money(non_financial_deduction)
            },
            'total': round_money(total)
        }

    def _calculate_other_deductions(
        self, 
        financial_data: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        计算其他可扣除项目

        Args:
            financial_data: 财务数据

        Returns:
            dict: 其他可扣除项目结果
        """
        # 环保专项资金（全额扣除）
        environmental_fund = Decimal(str(financial_data.get('environmental_fund', 0)))

        # 劳动保护费（全额扣除）
        labor_protection = Decimal(str(financial_data.get('labor_protection', 0)))

        # 企业发生的损失（按减除责任人赔款和保险赔款后的余额扣除）
        loss = Decimal(str(financial_data.get('loss', 0)))
        compensation = Decimal(str(financial_data.get('compensation', 0)))
        insurance_compensation = Decimal(str(financial_data.get('insurance_compensation', 0)))
        loss_deduction = max(Decimal('0'), loss - compensation - insurance_compensation)

        # 各项税金及附加（除企业所得税和允许抵扣的增值税以外）
        taxes_and_surcharges = Decimal(str(financial_data.get('taxes_and_surcharges', 0)))

        # 合理费用（会员费、会议费、差旅费、违约金、诉讼费）
        reasonable_expenses = Decimal(str(financial_data.get('reasonable_expenses', 0)))

        total = (
            environmental_fund +
            labor_protection +
            loss_deduction +
            taxes_and_surcharges +
            reasonable_expenses
        )

        return {
            'environmental_fund': round_money(environmental_fund),
            'labor_protection': round_money(labor_protection),
            'loss': {
                'amount': round_money(loss),
                'compensation': round_money(compensation),
                'insurance_compensation': round_money(insurance_compensation),
                'deduction': round_money(loss_deduction)
            },
            'taxes_and_surcharges': round_money(taxes_and_surcharges),
            'reasonable_expenses': round_money(reasonable_expenses),
            'total': round_money(total)
        }

    def _calculate_tax_amount(
        self, 
        taxable_income: Decimal, 
        taxpayer_info: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        计算应纳税额

        Args:
            taxable_income: 应纳税所得额
            taxpayer_info: 纳税人信息

        Returns:
            dict: 应纳税额计算结果
        """
        if taxable_income <= 0:
            return {
                'taxable_income': Decimal('0'),
                'tax_amount': Decimal('0'),
                'tax_rate': Decimal('0'),
                'tax_type': '亏损'
            }

        # 根据纳税人类型确定税率
        if taxpayer_info['is_small_micro']:
            # 小微企业分档计算
            return self._calculate_small_micro_tax(taxable_income)
        elif taxpayer_info.get('is_high_tech', False):
            # 高新技术企业 15%
            rate = Decimal('0.15')
            tax_amount = round_money(taxable_income * rate)
            return {
                'taxable_income': round_money(taxable_income),
                'tax_amount': tax_amount,
                'tax_rate': rate,
                'tax_type': '高新技术企业'
            }
        elif not taxpayer_info['is_resident']:
            # 非居民企业 20%（实际减按10%）
            rate = Decimal('0.10')
            tax_amount = round_money(taxable_income * rate)
            return {
                'taxable_income': round_money(taxable_income),
                'tax_amount': tax_amount,
                'tax_rate': rate,
                'tax_type': '非居民企业'
            }
        else:
            # 一般企业 25%
            rate = Decimal('0.25')
            tax_amount = round_money(taxable_income * rate)
            return {
                'taxable_income': round_money(taxable_income),
                'tax_amount': tax_amount,
                'tax_rate': rate,
                'tax_type': '一般企业'
            }

    def _calculate_small_micro_tax(self, taxable_income: Decimal) -> Dict[str, Any]:
        """
        计算小微企业应纳企业所得税（分档优惠）

        小微企业优惠政策（2023年起）：
        - 年应纳税所得额 ≤ 100万：实际税率 2.5%
        - 100万 < 年应纳税所得额 ≤ 300万：实际税率 5%
        - 年应纳税所得额 > 300万：按 25% 计算（不再享受小微优惠）

        Args:
            taxable_income: 应纳税所得额

        Returns:
            dict: 小微企业税额计算结果
        """
        tier1_limit = Decimal('1000000')  # 100万
        tier2_limit = Decimal('3000000')  # 300万
        tier1_rate = Decimal('0.025')  # 2.5%
        tier2_rate = Decimal('0.05')   # 5%
        standard_rate = Decimal('0.25')  # 25%

        tax_amount = Decimal('0.00')
        tier_info = []

        if taxable_income <= tier1_limit:
            # 第一档：100万及以下，实际税率2.5%
            tax_amount = round_money(taxable_income * tier1_rate)
            tier_info.append({
                'tier': 1,
                'range': f"0 - {tier1_limit:,.2f}元",
                'amount': round_money(taxable_income),
                'rate': tier1_rate,
                'tax': tax_amount
            })
            effective_rate = tier1_rate

        elif taxable_income <= tier2_limit:
            # 第一档：100万及以下部分
            tier1_tax = round_money(tier1_limit * tier1_rate)
            tier1_amount = tier1_limit
            tier_info.append({
                'tier': 1,
                'range': f"0 - {tier1_limit:,.2f}元",
                'amount': tier1_amount,
                'rate': tier1_rate,
                'tax': tier1_tax
            })

            # 第二档：100万-300万部分
            tier2_income = taxable_income - tier1_limit
            tier2_tax = round_money(tier2_income * tier2_rate)
            tier_info.append({
                'tier': 2,
                'range': f"{tier1_limit:,.2f} - {tier2_limit:,.2f}元",
                'amount': round_money(tier2_income),
                'rate': tier2_rate,
                'tax': tier2_tax
            })

            tax_amount = tier1_tax + tier2_tax
            effective_rate = tax_amount / taxable_income if taxable_income > 0 else Decimal('0')

        else:
            # 超过300万，按一般企业计算
            tax_amount = round_money(taxable_income * standard_rate)
            tier_info.append({
                'tier': 0,
                'range': f"> {tier2_limit:,.2f}元（超出小微标准）",
                'amount': round_money(taxable_income),
                'rate': standard_rate,
                'tax': tax_amount
            })
            effective_rate = standard_rate

        return {
            'taxable_income': round_money(taxable_income),
            'tax_amount': tax_amount,
            'tax_rate': effective_rate,
            'tax_type': '小微企业',
            'tier_info': tier_info
        }

    def identify_non_deductible_items(
        self, 
        financial_data: Dict[str, Any]
    ) -> List[Dict[str, Any]]:
        """
        识别不得扣除项目

        Args:
            financial_data: 财务数据

        Returns:
            list: 不得扣除项目列表
        """
        non_deductible = []

        # 向投资者支付的股息、红利等权益性投资收益款项
        dividends = Decimal(str(financial_data.get('dividends', 0)))
        if dividends > 0:
            non_deductible.append({
                'type': 'dividends',
                'description': '向投资者支付的股息、红利等权益性投资收益款项',
                'amount': round_money(dividends)
            })

        # 增值税税款
        vat_tax = Decimal(str(financial_data.get('vat_tax', 0)))
        if vat_tax > 0:
            non_deductible.append({
                'type': 'vat_tax',
                'description': '增值税税款',
                'amount': round_money(vat_tax)
            })

        # 企业所得税税款
        income_tax = Decimal(str(financial_data.get('income_tax', 0)))
        if income_tax > 0:
            non_deductible.append({
                'type': 'income_tax',
                'description': '企业所得税税款',
                'amount': round_money(income_tax)
            })

        # 税收滞纳金、罚金、罚款
        penalties = Decimal(str(financial_data.get('penalties', 0)))
        if penalties > 0:
            non_deductible.append({
                'type': 'penalties',
                'description': '税收滞纳金、罚金、罚款',
                'amount': round_money(penalties)
            })

        # 超出标准的捐赠支出
        excess_donation = Decimal(str(financial_data.get('excess_donation', 0)))
        if excess_donation > 0:
            non_deductible.append({
                'type': 'excess_donation',
                'description': '超出标准的捐赠支出',
                'amount': round_money(excess_donation)
            })

        # 直接向受赠人的捐赠
        direct_donation = Decimal(str(financial_data.get('direct_donation', 0)))
        if direct_donation > 0:
            non_deductible.append({
                'type': 'direct_donation',
                'description': '直接向受赠人的捐赠',
                'amount': round_money(direct_donation)
            })

        # 与生产经营无关的赞助支出
        sponsorship = Decimal(str(financial_data.get('sponsorship', 0)))
        if sponsorship > 0:
            non_deductible.append({
                'type': 'sponsorship',
                'description': '与生产经营无关的赞助支出',
                'amount': round_money(sponsorship)
            })

        # 企业之间支付的管理费
        management_fees = Decimal(str(financial_data.get('management_fees', 0)))
        if management_fees > 0:
            non_deductible.append({
                'type': 'management_fees',
                'description': '企业之间支付的管理费',
                'amount': round_money(management_fees)
            })

        # 与取得收入无关的其他支出
        unrelated_expenses = Decimal(str(financial_data.get('unrelated_expenses', 0)))
        if unrelated_expenses > 0:
            non_deductible.append({
                'type': 'unrelated_expenses',
                'description': '与取得收入无关的其他支出',
                'amount': round_money(unrelated_expenses)
            })

        return non_deductible

    def generate_tax_report(
        self, 
        calculation_result: Dict[str, Any]
    ) -> str:
        """
        生成企业所得税计算报告

        Args:
            calculation_result: 计算结果

        Returns:
            str: 报告文本
        """
        lines = []
        lines.append("=" * 80)
        lines.append("企业所得税计算报告")
        lines.append("=" * 80)
        lines.append("")

        # 纳税人信息
        taxpayer_info = calculation_result['taxpayer_info']
        lines.append("【纳税人信息】")
        lines.append(f"  纳税人类型: {taxpayer_info['taxpayer_category']}")
        lines.append(f"  企业类型: {taxpayer_info['business_type']}")
        lines.append(f"  居民企业: {'是' if taxpayer_info['is_resident'] else '否'}")
        lines.append(f"  小微企业: {'是' if taxpayer_info['is_small_micro'] else '否'}")
        lines.append(f"  一般纳税人: {'是' if taxpayer_info['is_general_taxpayer'] else '否'}")
        lines.append("")

        # 直接法计算
        direct = calculation_result['direct_method']
        lines.append("【直接法计算】")
        lines.append(f"  收入总额: {direct['total_income']:,.2f}")
        lines.append("  不征税收入:")
        for item in direct['non_taxable_income']:
            lines.append(f"    - {item['description']}: {item['amount']:,.2f}")
        lines.append(f"  免税收入:")
        for item in direct['tax_exempt_income']:
            lines.append(f"    - {item['description']}: {item['amount']:,.2f}")
        lines.append(f"  各项扣除: {direct['total_deductions']:,.2f}")
        lines.append(f"  以前年度亏损: {direct['previous_loss']:,.2f}")
        lines.append(f"  应纳税所得额: {direct['taxable_income']:,.2f}")
        lines.append("")

        # 间接法计算
        indirect = calculation_result['indirect_method']
        lines.append("【间接法计算】")
        lines.append(f"  会计利润总额: {indirect['accounting_profit']:,.2f}")
        lines.append(f"  纳税调整额: {indirect['total_adjustment']:,.2f}")
        lines.append(f"  应纳税所得额: {indirect['taxable_income']:,.2f}")
        lines.append("")

        # 验证结果
        validation = calculation_result['validation_result']
        lines.append("【验证结果】")
        lines.append(f"  计算方法一致性: {'一致' if validation['consistent'] else '不一致'}")
        if not validation['consistent']:
            lines.append(f"  差异: {validation['difference']:,.2f}")
            lines.append(f"  处理方式: {validation['message']}")
        lines.append(f"  最终应纳税所得额: {validation['final_taxable_income']:,.2f}")
        lines.append("")

        # 最终结果
        final = calculation_result['final_result']
        lines.append("【最终结果】")
        lines.append(f"  应纳税所得额: {final['taxable_income']:,.2f}")
        lines.append(f"  适用税率: {float(final['tax_rate']) * 100:.2f}%")
        lines.append(f"  应纳税额: {final['tax_amount']:,.2f}")
        lines.append(f"  纳税类型: {final['tax_type']}")
        if 'tier_info' in final and final['tier_info']:
            lines.append("  分档明细:")
            for tier in final['tier_info']:
                lines.append(f"    - {tier['range']}: {tier['amount']:,.2f} × {float(tier['rate']) * 100:.2f}% = {tier['tax']:,.2f}")
        lines.append("")

        lines.append("=" * 80)
        lines.append("报告生成日期: " + self._get_current_date())
        lines.append("=" * 80)

        return "\n".join(lines)

    def _get_current_date(self) -> str:
        """
        获取当前日期

        Returns:
            str: 当前日期字符串
        """
        from datetime import datetime
        return datetime.now().strftime("%Y-%m-%d")


# 导出类
export = {
    'TaxpayerTypeInspector': TaxpayerTypeInspector,
    'EnterpriseIncomeTaxCalculator': EnterpriseIncomeTaxCalculator
}
