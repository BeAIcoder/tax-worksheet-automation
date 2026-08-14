# -*- coding: utf-8 -*-
"""
固定资产折旧和加计扣除模块单元测试

测试固定资产折旧差异、研发费用加计扣除、残疾人工资加计扣除等功能
"""

import pytest
from decimal import Decimal
from datetime import date
from annual.tax_core.calculators.fixed_asset_rd import (
    FixedAssetDepreciationCalculator,
    RDSuperDeductionCalculator,
    DisabledEmployeeSuperDeductionCalculator,
    BasicResearchSuperDeductionCalculator,
    EnterpriseIncomeTaxRateCalculator,
    IntegratedTaxCalculator,
    VentureCapitalInvestmentDeductionCalculator,
    SpecialEquipmentTaxCreditCalculator,
    AssetType,
    AssetStatus,
    LeaseType
)


class TestFixedAssetDepreciationCalculator:
    """测试固定资产折旧计算器"""

    @pytest.fixture
    def calculator(self):
        """创建固定资产折旧计算器实例"""
        return FixedAssetDepreciationCalculator()

    def test_building_depreciation_no_difference(self, calculator):
        """测试房屋建筑物折旧（会计税法无差异）"""
        asset_info = {
            'asset_type': AssetType.BUILDING,
            'is_business_related': True,
            'lease_type': LeaseType.OWNED
        }

        result = calculator.calculate_depreciation_difference(
            asset_info=asset_info,
            purchase_date=date(2026, 1, 1),
            use_start_date=date(2026, 3, 1),
            cost=Decimal("1000000"),
            useful_life_years=20,
            residual_value=Decimal("0")
        )

        assert result['is_deductible'] == True
        assert result['asset_type'] == AssetType.BUILDING
        assert result['monthly_accounting_depreciation'] == result['monthly_tax_depreciation']
        assert result['difference'] == Decimal("0")

    def test_machine_not_in_use_no_tax_depreciation(self, calculator):
        """测试机器设备未投入使用（税法不得折旧）"""
        asset_info = {
            'asset_type': AssetType.MACHINE_EQUIPMENT,
            'is_business_related': True,
            'lease_type': LeaseType.OWNED
        }

        # 甲公司2026.3买设备，2026.8使用
        result = calculator.calculate_depreciation_difference(
            asset_info=asset_info,
            purchase_date=date(2026, 3, 1),
            use_start_date=date(2026, 8, 1),
            cost=Decimal("1000000"),
            useful_life_years=10,
            residual_value=Decimal("0")
        )

        assert result['is_deductible'] == True
        assert result['asset_type'] == AssetType.MACHINE_EQUIPMENT
        # 投入使用前税法不折旧
        assert result['monthly_tax_depreciation'] == Decimal("0")
        # 投入使用后税法开始折旧
        assert result['note'] is not None and '投入使用前' in result['note']

    def test_unrelated_asset_not_deductible(self, calculator):
        """测试与经营活动无关的固定资产不得折旧"""
        asset_info = {
            'asset_type': AssetType.OTHER,
            'is_business_related': False,
            'lease_type': LeaseType.OWNED
        }

        result = calculator.calculate_depreciation_difference(
            asset_info=asset_info,
            purchase_date=date(2026, 1, 1),
            use_start_date=date(2026, 3, 1),
            cost=Decimal("1000000"),
            useful_life_years=10,
            residual_value=Decimal("0")
        )

        assert result['is_deductible'] == False
        assert '与经营活动无关' in result['reason']

    def test_finance_lease_not_depreciate(self, calculator):
        """测试融资租出的固定资产不折旧"""
        asset_info = {
            'asset_type': AssetType.MACHINE_EQUIPMENT,
            'is_business_related': True,
            'lease_type': LeaseType.FINANCE_LEASE
        }

        result = calculator.calculate_depreciation_difference(
            asset_info=asset_info,
            purchase_date=date(2026, 1, 1),
            use_start_date=date(2026, 3, 1),
            cost=Decimal("1000000"),
            useful_life_years=10,
            residual_value=Decimal("0")
        )

        assert result['is_deductible'] == False
        assert '融资租出' in result['reason']

    def test_operating_lease_can_depreciate(self, calculator):
        """测试经营租入固定资产可以折旧"""
        asset_info = {
            'asset_type': AssetType.MACHINE_EQUIPMENT,
            'is_business_related': True,
            'lease_type': LeaseType.OPERATING_LEASE
        }

        result = calculator.calculate_depreciation_difference(
            asset_info=asset_info,
            purchase_date=date(2026, 1, 1),
            use_start_date=None,  # 经营租赁不需要投入使用日期
            cost=Decimal("1000000"),
            useful_life_years=10,
            residual_value=Decimal("0")
        )

        assert result['is_deductible'] == True
        assert '经营租入' in result.get('reason', '')


class TestRDSuperDeductionCalculator:
    """测试研发费用加计扣除计算器"""

    @pytest.fixture
    def calculator(self):
        """创建研发费用加计扣除计算器实例"""
        return RDSuperDeductionCalculator()

    def test_excluded_industry(self, calculator):
        """测试不适用加计扣除的行业"""
        result = calculator.calculate_rd_super_deduction(
            rd_expense=Decimal("1000000"),
            is_capitalized=False,
            industry_code='tobacco'
        )

        assert result['is_eligible'] == False
        assert '不适用' in result['reason']

    def test_general_enterprise_expense(self, calculator):
        """测试一般企业费用化研发费用加计扣除"""
        result = calculator.calculate_rd_super_deduction(
            rd_expense=Decimal("1000000"),
            is_capitalized=False,
            industry_code='manufacturing'
        )

        assert result['is_eligible'] == True
        assert result['deduction_amount'] == Decimal("2000000")  # 100万 × 2
        assert result['super_deduction'] == Decimal("1000000")  # 加计扣除100万

    def test_general_enterprise_capitalized(self, calculator):
        """测试一般企业资本化研发费用加计扣除"""
        result = calculator.calculate_rd_super_deduction(
            rd_expense=Decimal("1000000"),
            is_capitalized=True,
            industry_code='software'
        )

        assert result['is_eligible'] == True
        assert result['deduction_amount'] == Decimal("2000000")  # 100万 × 2
        assert result['multiplier'] == Decimal("2")

    def test_ic_industry_expense(self, calculator):
        """测试集成电路企业费用化研发费用加计扣除（1.2倍）"""
        result = calculator.calculate_rd_super_deduction(
            rd_expense=Decimal("1000000"),
            is_capitalized=False,
            industry_code='ic_design'
        )

        assert result['is_eligible'] == True
        assert result['deduction_amount'] == Decimal("1200000")  # 100万 × 1.2
        assert result['deduction_rate'] == "120%"
        assert result['is_preferred'] == True

    def test_ic_industry_capitalized(self, calculator):
        """测试集成电路企业资本化研发费用加计扣除（2.2倍）"""
        result = calculator.calculate_rd_super_deduction(
            rd_expense=Decimal("1000000"),
            is_capitalized=True,
            industry_code='ic_manufacturing'
        )

        assert result['is_eligible'] == True
        assert result['deduction_amount'] == Decimal("2200000")  # 100万 × 2.2
        assert result['multiplier'] == Decimal("2.2")

    def test_rd_summary(self, calculator):
        """测试研发费用加计扣除汇总"""
        rd_expenses = [
            {'amount': Decimal("1000000"), 'is_capitalized': False},
            {'amount': Decimal("2000000"), 'is_capitalized': True}
        ]

        result = calculator.calculate_rd_deduction_summary(
            rd_expenses=rd_expenses,
            industry_code='manufacturing'
        )

        assert result['is_industry_excluded'] == False
        assert result['detail_count'] == 2


class TestDisabledEmployeeSuperDeductionCalculator:
    """测试残疾人工资加计扣除计算器"""

    @pytest.fixture
    def calculator(self):
        """创建残疾人工资加计扣除计算器实例"""
        return DisabledEmployeeSuperDeductionCalculator()

    def test_disabled_super_deduction(self, calculator):
        """测试残疾人工资加计扣除"""
        result = calculator.calculate_disabled_super_deduction(
            disabled_wages=Decimal("500000")
        )

        assert result['deduction_amount'] == Decimal("1000000")  # 50万 × 2
        assert result['super_deduction'] == Decimal("500000")
        assert result['deduction_rate'] == "200%"

    def test_disabled_deduction_formula(self, calculator):
        """测试残疾人工资加计扣除公式"""
        result = calculator.calculate_disabled_super_deduction(
            disabled_wages=Decimal("800000")
        )

        assert '× 2' in result['formula']


class TestBasicResearchSuperDeductionCalculator:
    """测试基础研究支出加计扣除计算器"""

    @pytest.fixture
    def calculator(self):
        """创建基础研究支出加计扣除计算器实例"""
        return BasicResearchSuperDeductionCalculator()

    def test_university_eligible(self, calculator):
        """测试高校符合条件"""
        result = calculator.calculate_basic_research_deduction(
            contribution_amount=Decimal("1000000"),
            institution_type='university',
            institution_name='某大学'
        )

        assert result['is_eligible'] == True
        assert result['deduction_amount'] == Decimal("2000000")  # 100万 × 2
        assert result['super_deduction'] == Decimal("1000000")

    def test_government_fund_eligible(self, calculator):
        """测试政府性自然科学基金符合条件"""
        result = calculator.calculate_basic_research_deduction(
            contribution_amount=Decimal("500000"),
            institution_type='government_science_fund'
        )

        assert result['is_eligible'] == True

    def test_ineligible_institution(self, calculator):
        """测试不符合条件的机构"""
        result = calculator.calculate_basic_research_deduction(
            contribution_amount=Decimal("1000000"),
            institution_type='company'
        )

        assert result['is_eligible'] == False


class TestEnterpriseIncomeTaxRateCalculator:
    """测试企业所得税税率计算器"""

    @pytest.fixture
    def calculator(self):
        """创建企业所得税税率计算器实例"""
        return EnterpriseIncomeTaxRateCalculator()

    def test_high_tech_rate(self, calculator):
        """测试高新技术企业税率"""
        enterprise_info = {
            'is_high_tech': True
        }

        result = calculator.determine_tax_rate(
            enterprise_info=enterprise_info,
            taxable_income=Decimal("10000000")
        )

        assert result['applicable_rate'] == Decimal("0.15")
        assert result['rate_type'] == 'high_tech'

    def test_small_micro_rate(self, calculator):
        """测试小型微利企业税率"""
        enterprise_info = {
            'is_high_tech': False,
            'annual_income': Decimal("2000000"),
            'total_assets': Decimal("40000000"),
            'employees': 100
        }

        result = calculator.determine_tax_rate(
            enterprise_info=enterprise_info,
            taxable_income=Decimal("2000000")
        )

        assert result['applicable_rate'] == Decimal("0.20")
        assert result['rate_type'] == 'small_micro'

    def test_standard_rate(self, calculator):
        """测试基本税率"""
        enterprise_info = {
            'is_high_tech': False
        }

        result = calculator.determine_tax_rate(
            enterprise_info=enterprise_info,
            taxable_income=Decimal("10000000")
        )

        assert result['applicable_rate'] == Decimal("0.25")
        assert result['rate_type'] == 'standard'

    def test_calculate_tax(self, calculator):
        """测试税额计算"""
        result = calculator.calculate_tax(
            taxable_income=Decimal("10000000"),
            tax_rate=Decimal("0.15")
        )

        assert result['tax_amount'] == Decimal("1500000")
        assert result['is_loss'] == False

    def test_loss_no_tax(self, calculator):
        """测试亏损年度无税"""
        result = calculator.calculate_tax(
            taxable_income=Decimal("-5000000"),
            tax_rate=Decimal("0.25")
        )

        assert result['tax_amount'] == Decimal("0")
        assert result['is_loss'] == True


class TestIntegratedTaxCalculator:
    """测试综合税务计算器"""

    @pytest.fixture
    def calculator(self):
        """创建综合税务计算器实例"""
        return IntegratedTaxCalculator()

    def test_comprehensive_tax_calculation(self, calculator):
        """测试综合税务计算"""
        enterprise_info = {
            'is_high_tech': False,
            'industry_code': 'manufacturing',
            'annual_income': Decimal("10000000"),
            'total_assets': Decimal("30000000"),
            'employees': 200
        }

        tax_adjustments = {
            'fixed_asset_adjustments': [
                {
                    'difference': Decimal("50000"),
                    'note': '设备折旧差异'
                }
            ],
            'rd_expenses': [
                {'amount': Decimal("1000000"), 'is_capitalized': False}
            ],
            'other_add_adjustments': [
                {'type': '罚款支出', 'amount': Decimal("10000")}
            ]
        }

        result = calculator.calculate_comprehensive_tax(
            accounting_profit=Decimal("5000000"),
            enterprise_info=enterprise_info,
            tax_adjustments=tax_adjustments
        )

        assert 'accounting_profit' in result
        assert 'taxable_income' in result
        assert 'income_tax' in result
        assert 'summary' in result

    def test_high_tech_with_rd_deduction(self, calculator):
        """测试高新技术企业研发费用加计扣除"""
        enterprise_info = {
            'is_high_tech': True,
            'industry_code': 'high_tech',
            'annual_income': Decimal("50000000"),
            'total_assets': Decimal("100000000"),
            'employees': 500
        }

        tax_adjustments = {
            'rd_expenses': [
                {'amount': Decimal("2000000"), 'is_capitalized': False}
            ]
        }

        result = calculator.calculate_comprehensive_tax(
            accounting_profit=Decimal("10000000"),
            enterprise_info=enterprise_info,
            tax_adjustments=tax_adjustments
        )

        assert result['tax_rate']['applicable_rate'] == Decimal("0.15")
        # 研发费用加计扣除（一般企业 2倍）
        # 但高新技术企业行业代码不是优先行业


class TestSpecificScenario:
    """测试特定业务场景"""

    def test_甲公司设备折旧场景(self):
        """测试甲公司2026.3买设备，2026.8使用的场景"""
        calc = FixedAssetDepreciationCalculator()

        asset_info = {
            'asset_type': AssetType.MACHINE_EQUIPMENT,
            'is_business_related': True,
            'lease_type': LeaseType.OWNED
        }

        # 2026.3买设备，2026.8使用
        result = calc.calculate_depreciation_difference(
            asset_info=asset_info,
            purchase_date=date(2026, 3, 1),
            use_start_date=date(2026, 8, 1),
            cost=Decimal("1000000"),
            useful_life_years=10,
            residual_value=Decimal("0")
        )

        # 会计折旧从4月开始，税法从9月开始
        # 投入使用前（3-8月），会计有5个月折旧，税法0
        assert result['is_deductible'] == True
        assert result['monthly_accounting_depreciation'] > Decimal("0")

    def test_building_always_depreciates(self):
        """测试房屋建筑物不管用不用都折旧"""
        calc = FixedAssetDepreciationCalculator()

        asset_info = {
            'asset_type': AssetType.BUILDING,
            'is_business_related': True,
            'lease_type': LeaseType.OWNED
        }

        result = calc.calculate_depreciation_difference(
            asset_info=asset_info,
            purchase_date=date(2026, 1, 1),
            use_start_date=date(2026, 12, 1),  # 晚购入几个月
            cost=Decimal("5000000"),
            useful_life_years=20,
            residual_value=Decimal("500000")
        )

        # 房屋建筑物折旧无差异
        assert result['is_deductible'] == True
        assert result['difference'] == Decimal("0")


class TestVentureCapitalInvestmentDeductionCalculator:
    """测试创业投资企业投资抵扣计算器"""

    @pytest.fixture
    def calculator(self):
        """创建创业投资企业投资抵扣计算器实例"""
        return VentureCapitalInvestmentDeductionCalculator()

    def test_validate_investment_eligible(self, calculator):
        """测试符合条件的投资验证"""
        investment_info = {
            'investment_date': '2020-01-01',
            'target_company': '某高新技术企业',
            'investment_amount': Decimal("10000000"),
            'target_is_high_tech': True,
            'target_is_listed': False,
            'target_is_small_medium': True
        }

        result = calculator.validate_investment(investment_info)

        assert result['is_valid'] == True
        assert len(result['errors']) == 0

    def test_validate_investment_listed_company(self, calculator):
        """测试上市企业投资验证（不符合条件）"""
        investment_info = {
            'investment_amount': Decimal("10000000"),
            'target_is_high_tech': True,
            'target_is_listed': True  # 已上市
        }

        result = calculator.validate_investment(investment_info)

        assert result['is_valid'] == False
        assert '已上市' in result['errors'][0]

    def test_validate_investment_not_high_tech(self, calculator):
        """测试非高新技术企业投资验证（不符合条件）"""
        investment_info = {
            'investment_amount': Decimal("10000000"),
            'target_is_high_tech': False,  # 非高新
            'target_is_listed': False
        }

        result = calculator.validate_investment(investment_info)

        assert result['is_valid'] == False
        assert '不是高新技术企业' in result['errors'][0]

    def test_calculate_deduction_eligible(self, calculator):
        """测试符合条件的抵扣计算"""
        result = calculator.calculate_deduction(
            investment_amount=Decimal("10000000"),
            holding_years=3
        )

        assert result['is_eligible'] == True
        assert result['deduction_amount'] == Decimal("7000000")  # 1000万 × 70%
        assert '70' in result['deduction_rate']

    def test_calculate_deduction_not_enough_years(self, calculator):
        """测试持股年限不足的抵扣计算"""
        result = calculator.calculate_deduction(
            investment_amount=Decimal("10000000"),
            holding_years=1  # 不足2年
        )

        assert result['is_eligible'] == False
        assert result['deduction_amount'] == Decimal("0")

    def test_apply_deduction_with_profit(self, calculator):
        """测试有盈利时的抵扣"""
        result = calculator.apply_deduction(
            deduction_amount=Decimal("7000000"),
            current_year_taxable_income=Decimal("10000000")
        )

        assert result['can_deduct'] == True
        assert result['actual_deducted'] == Decimal("7000000")
        assert result['remaining_deductible'] == Decimal("0")

    def test_apply_deduction_with_loss(self, calculator):
        """测试亏损时的抵扣（结转）"""
        result = calculator.apply_deduction(
            deduction_amount=Decimal("7000000"),
            current_year_taxable_income=Decimal("-5000000")  # 亏损
        )

        assert result['can_deduct'] == False
        assert result['actual_deducted'] == Decimal("0")
        assert result['carried_forward'] == True


class TestSpecialEquipmentTaxCreditCalculator:
    """测试专用设备投资额抵免计算器"""

    @pytest.fixture
    def calculator(self):
        """创建专用设备投资额抵免计算器实例"""
        return SpecialEquipmentTaxCreditCalculator()

    def test_is_eligible_equipment(self, calculator):
        """测试符合条件的设备类型"""
        assert calculator.is_eligible_equipment('environmental_protection') == True
        assert calculator.is_eligible_equipment('energy_water_saving') == True
        assert calculator.is_eligible_equipment('safety_production') == True

    def test_is_not_eligible_equipment(self, calculator):
        """测试不符合条件的设备类型"""
        assert calculator.is_eligible_equipment('luxury_car') == False
        assert calculator.is_eligible_equipment('office_furniture') == False

    def test_calculate_credit_eligible(self, calculator):
        """测试符合条件的设备抵免计算"""
        equipment_info = {
            'equipment_type': 'environmental_protection',
            'purchase_date': '2026-01-01',
            'investment_amount': Decimal("1000000"),
            'is_self_use': True
        }

        result = calculator.calculate_credit(equipment_info)

        assert result['is_eligible'] == True
        assert result['credit_amount'] == Decimal("100000")  # 100万 × 10%
        assert '10' in result['credit_rate']

    def test_calculate_credit_not_eligible_type(self, calculator):
        """测试不符合设备类型的抵免计算"""
        equipment_info = {
            'equipment_type': 'luxury_car',
            'investment_amount': Decimal("1000000")
        }

        result = calculator.calculate_credit(equipment_info)

        assert result['is_eligible'] == False
        assert result['credit_amount'] == Decimal("0")

    def test_apply_credit_with_tax(self, calculator):
        """测试有税额时的抵免"""
        result = calculator.apply_credit(
            credit_amount=Decimal("100000"),
            current_year_tax=Decimal("500000")
        )

        assert result['can_credit'] == True
        assert result['current_year_credit'] == Decimal("100000")
        assert result['remaining_credit'] == Decimal("0")

    def test_apply_credit_insufficient_tax(self, calculator):
        """测试税额不足时的抵免和结转"""
        result = calculator.apply_credit(
            credit_amount=Decimal("100000"),
            current_year_tax=Decimal("50000")
        )

        assert result['can_credit'] == True
        assert result['current_year_credit'] == Decimal("50000")
        assert result['remaining_credit'] == Decimal("50000")
        assert result['carried_forward'] == True

    def test_check_transfer_violation_within_5_years(self, calculator):
        """测试5年内转让违规检查"""
        result = calculator.check_transfer_rental_violation(
            equipment_id='E001',
            transfer_date=date(2028, 1, 1),
            years_since_purchase=2  # 购置2年内
        )

        assert result['is_violation'] == True
        assert '违反优惠条件' in result['reason']

    def test_check_transfer_no_violation_after_5_years(self, calculator):
        """测试5年后转让不违规"""
        result = calculator.check_transfer_rental_violation(
            equipment_id='E001',
            transfer_date=date(2032, 1, 1),
            years_since_purchase=6  # 购置6年后
        )

        assert result['is_violation'] == False
        assert '不违规' in result['reason']

    def test_get_credit_summary(self, calculator):
        """测试抵免汇总"""
        equipment_info = {
            'equipment_type': 'safety_production',
            'investment_amount': Decimal("2000000")
        }
        calculator.calculate_credit(equipment_info)

        summary = calculator.get_credit_summary()

        assert summary['total_equipment_count'] == 1
        assert summary['total_investment_amount'] == Decimal("2000000")
        assert summary['total_credit_amount'] == Decimal("200000")  # 200万 × 10%


if __name__ == '__main__':
    pytest.main([__file__, '-v', '--tb=short'])