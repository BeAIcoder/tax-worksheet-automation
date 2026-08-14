# -*- coding: utf-8 -*-
"""
企业所得税计算系统测试
测试纳税人类型检验与企业所得税计算机制
"""

import pytest
from decimal import Decimal
from annual.tax_core.calculators.enterprise_income_tax import (
    TaxpayerTypeInspector,
    EnterpriseIncomeTaxCalculator
)


class TestTaxpayerTypeInspector:
    """测试纳税人类型检验器"""

    def setup_method(self):
        """设置测试环境"""
        self.inspector = TaxpayerTypeInspector()

    def test_identify_resident_enterprise(self):
        """测试居民企业识别"""
        # 在中国注册的企业
        info1 = {
            'business_type': 'limited_company',
            'registered_location': 'China',
            'actual_management_location': 'China'
        }
        result1 = self.inspector.identify_taxpayer_type(info1)
        assert result1['is_resident'] == True

        # 在外国注册但实际管理机构在中国的企业
        info2 = {
            'business_type': 'limited_company',
            'registered_location': 'Abroad',
            'actual_management_location': 'China'
        }
        result2 = self.inspector.identify_taxpayer_type(info2)
        assert result2['is_resident'] == True

        # 非居民企业
        info3 = {
            'business_type': 'limited_company',
            'registered_location': 'Abroad',
            'actual_management_location': 'Abroad'
        }
        result3 = self.inspector.identify_taxpayer_type(info3)
        assert result3['is_resident'] == False

    def test_identify_small_micro_enterprise(self):
        """测试小微企业识别"""
        # 符合小微企业标准
        info1 = {
            'business_type': 'limited_company',
            'registered_location': 'China',
            'actual_management_location': 'China',
            'annual_income': 2000000,  # 200万
            'total_assets': 40000000,  # 4000万
            'employees': 200
        }
        result1 = self.inspector.identify_taxpayer_type(info1)
        assert result1['is_small_micro'] == True

        # 不符合小微企业标准（收入超过）
        info2 = {
            'business_type': 'limited_company',
            'registered_location': 'China',
            'actual_management_location': 'China',
            'annual_income': 3500000,  # 350万
            'total_assets': 40000000,
            'employees': 200
        }
        result2 = self.inspector.identify_taxpayer_type(info2)
        assert result2['is_small_micro'] == False

        # 不符合小微企业标准（资产超过）
        info3 = {
            'business_type': 'limited_company',
            'registered_location': 'China',
            'actual_management_location': 'China',
            'annual_income': 2000000,
            'total_assets': 55000000,  # 5500万
            'employees': 200
        }
        result3 = self.inspector.identify_taxpayer_type(info3)
        assert result3['is_small_micro'] == False

    def test_identify_general_taxpayer(self):
        """测试一般纳税人识别"""
        # 年销售额超过500万
        info1 = {
            'business_type': 'limited_company',
            'registered_location': 'China',
            'actual_management_location': 'China',
            'annual_sales': 6000000  # 600万
        }
        result1 = self.inspector.identify_taxpayer_type(info1)
        assert result1['is_general_taxpayer'] == True

        # 主动申请一般纳税人
        info2 = {
            'business_type': 'limited_company',
            'registered_location': 'China',
            'actual_management_location': 'China',
            'annual_sales': 4000000,  # 400万
            'apply_general': True
        }
        result2 = self.inspector.identify_taxpayer_type(info2)
        assert result2['is_general_taxpayer'] == True

    def test_get_taxpayer_category(self):
        """测试纳税人分类"""
        # 居民企业-小微企业
        info1 = {
            'business_type': 'limited_company',
            'registered_location': 'China',
            'actual_management_location': 'China',
            'annual_income': 2000000,
            'total_assets': 40000000,
            'employees': 200
        }
        result1 = self.inspector.identify_taxpayer_type(info1)
        assert result1['taxpayer_category'] == "居民企业-小微企业"

        # 非居民企业
        info2 = {
            'business_type': 'limited_company',
            'registered_location': 'Abroad',
            'actual_management_location': 'Abroad'
        }
        result2 = self.inspector.identify_taxpayer_type(info2)
        assert result2['taxpayer_category'] == "非居民企业"

        # 个体工商户
        info3 = {
            'business_type': 'sole_proprietorship',
            'registered_location': 'China',
            'actual_management_location': 'China'
        }
        result3 = self.inspector.identify_taxpayer_type(info3)
        assert result3['taxpayer_category'] == "个体工商户"


class TestEnterpriseIncomeTaxCalculator:
    """测试企业所得税计算器"""

    def setup_method(self):
        """设置测试环境"""
        self.calculator = EnterpriseIncomeTaxCalculator()

    def test_calculate_taxable_income_direct(self):
        """测试直接法计算应纳税所得额"""
        financial_data = {
            'total_income': 10000000,  # 1000万
            'financial_appropriation': 1000000,  # 100万
            'treasury_interest': 500000,  # 50万
            'wages': 2000000,  # 200万
            'social_insurance': 200000,  # 20万
            'previous_loss': 500000  # 50万
        }

        result = self.calculator._calculate_taxable_income_direct(financial_data)
        assert result['total_income'] == Decimal('10000000.00')
        assert result['non_taxable_amount'] == Decimal('1000000.00')
        assert result['tax_exempt_amount'] == Decimal('500000.00')
        assert result['previous_loss'] == Decimal('500000.00')

    def test_calculate_taxable_income_indirect(self):
        """测试间接法计算应纳税所得额"""
        financial_data = {
            'accounting_profit': 2000000,  # 200万
            'sales_revenue': 8000000,  # 800万
            'entertainment_expense': 100000,  # 10万
            'welfare_expense': 300000,  # 30万
            'total_wages': 2000000,  # 200万
            'total_profit': 2000000  # 200万
        }

        result = self.calculator._calculate_taxable_income_indirect(financial_data)
        assert result['accounting_profit'] == Decimal('2000000.00')

    def test_validate_taxable_income(self):
        """测试两种计算方法结果验证"""
        # 结果一致
        result1 = self.calculator._validate_taxable_income(
            Decimal('1000000.00'),
            Decimal('1000000.00')
        )
        assert result1['consistent'] == True
        assert result1['final_taxable_income'] == Decimal('1000000.00')

        # 结果不一致但差异在容忍范围内 (0.01)
        result2 = self.calculator._validate_taxable_income(
            Decimal('1000000.00'),
            Decimal('1000000.01')
        )
        assert result2['consistent'] == True  # 现在容忍 0.01 的差异
        assert result2['final_taxable_income'] == Decimal('1000000.00')

        # 结果不一致且差异超出容忍范围
        result3 = self.calculator._validate_taxable_income(
            Decimal('1000000.00'),
            Decimal('1000000.02')
        )
        assert result3['consistent'] == False  # 差异超过 0.01
        assert result3['final_taxable_income'] == Decimal('1000000.00')

    def test_identify_non_taxable_income(self):
        """测试不征税收入识别"""
        financial_data = {
            'financial_appropriation': 500000,  # 50万
            'administrative_fees': 100000,  # 10万
            'government_funds': 50000,  # 5万
            'special_purpose_funds': 200000  # 20万
        }

        result = self.calculator._identify_non_taxable_income(financial_data)
        assert len(result) == 4
        assert result[0]['amount'] == Decimal('500000.00')
        assert result[1]['amount'] == Decimal('100000.00')
        assert result[2]['amount'] == Decimal('50000.00')
        assert result[3]['amount'] == Decimal('200000.00')

    def test_identify_tax_exempt_income(self):
        """测试免税收入识别"""
        financial_data = {
            'treasury_interest': 100000,  # 10万
            'qualified_investment_income': 200000,  # 20万
            'non_profit_income': 50000,  # 5万
            'local_bond_interest': 30000  # 3万
        }

        result = self.calculator._identify_tax_exempt_income(financial_data)
        assert len(result) == 4
        assert result[0]['amount'] == Decimal('100000.00')
        assert result[1]['amount'] == Decimal('200000.00')
        assert result[2]['amount'] == Decimal('50000.00')
        assert result[3]['amount'] == Decimal('30000.00')

    def test_calculate_wages_and_welfare_deductions(self):
        """测试工资薪金及三项经费扣除"""
        financial_data = {
            'wages': 1000000,  # 100万
            'welfare_expense': 150000,  # 15万（超过14%限额）
            'union_expense': 25000,  # 2.5万（超过2%限额）
            'education_expense': 90000  # 9万（超过8%限额）
        }

        result = self.calculator._calculate_wages_and_welfare_deductions(financial_data)
        assert result['wages'] == Decimal('1000000.00')
        assert result['welfare']['deduction'] == Decimal('140000.00')  # 14%限额
        assert result['union']['deduction'] == Decimal('20000.00')  # 2%限额
        assert result['education']['deduction'] == Decimal('80000.00')  # 8%限额

    def test_calculate_advertising_deduction(self):
        """测试广告宣传费扣除"""
        # 一般企业，未超过限额
        financial_data1 = {
            'sales_revenue': 10000000,  # 1000万
            'advertising_expense': 1400000,  # 140万（未超过15%限额）
            'is_tobacco_industry': False
        }
        result1 = self.calculator._calculate_advertising_deduction(financial_data1)
        assert result1['deduction'] == Decimal('1400000.00')

        # 一般企业，超过限额
        financial_data2 = {
            'sales_revenue': 10000000,  # 1000万
            'advertising_expense': 1600000,  # 160万（超过15%限额）
            'is_tobacco_industry': False
        }
        result2 = self.calculator._calculate_advertising_deduction(financial_data2)
        assert result2['deduction'] == Decimal('1500000.00')  # 15%限额

        # 烟草行业
        financial_data3 = {
            'sales_revenue': 10000000,  # 1000万
            'advertising_expense': 1000000,  # 100万
            'is_tobacco_industry': True
        }
        result3 = self.calculator._calculate_advertising_deduction(financial_data3)
        assert result3['deduction'] == Decimal('0.00')  # 烟草行业不得扣除

    def test_calculate_entertainment_deduction(self):
        """测试业务招待费扣除"""
        financial_data = {
            'entertainment_expense': 100000,  # 10万
            'sales_revenue': 10000000  # 1000万
        }

        result = self.calculator._calculate_entertainment_deduction(financial_data)
        # 实际发生额的60% = 6万，销售收入的5‰ = 5万，取孰低
        assert result['deduction'] == Decimal('50000.00')

    def test_calculate_donation_deduction(self):
        """测试公益性捐赠扣除"""
        financial_data = {
            'donation_expense': 250000,  # 25万
            'direct_donation': 50000,  # 5万（不得扣除）
            'total_profit': 2000000  # 200万
        }

        result = self.calculator._calculate_donation_deduction(financial_data)
        # 利润总额的12% = 24万
        assert result['deduction'] == Decimal('240000.00')
        assert result['total'] == Decimal('240000.00')  # 直接捐赠不得扣除

    def test_calculate_small_micro_tax(self):
        """测试小微企业税额计算"""
        # 第一档：100万及以下
        result1 = self.calculator._calculate_small_micro_tax(Decimal('800000'))
        assert result1['tax_amount'] == Decimal('20000.00')  # 80万 × 2.5%

        # 第二档：100万-300万
        result2 = self.calculator._calculate_small_micro_tax(Decimal('2000000'))
        # 100万 × 2.5% + 100万 × 5% = 2.5万 + 5万 = 7.5万
        assert result2['tax_amount'] == Decimal('75000.00')

        # 超过300万
        result3 = self.calculator._calculate_small_micro_tax(Decimal('4000000'))
        # 400万 × 25% = 100万
        assert result3['tax_amount'] == Decimal('1000000.00')

    def test_identify_non_deductible_items(self):
        """测试不得扣除项目识别"""
        financial_data = {
            'dividends': 500000,  # 50万
            'penalties': 50000,  # 5万
            'direct_donation': 100000,  # 10万
            'sponsorship': 80000  # 8万
        }

        result = self.calculator.identify_non_deductible_items(financial_data)
        assert len(result) >= 4

    def test_calculate_income_tax(self):
        """测试完整的企业所得税计算"""
        financial_data = {
            'total_income': 10000000,  # 1000万
            'accounting_profit': 2000000,  # 200万
            'sales_revenue': 8000000,  # 800万
            'wages': 2000000,  # 200万
            'social_insurance': 200000,  # 20万
            'entertainment_expense': 100000,  # 10万
            'advertising_expense': 1200000,  # 120万
            'donation_expense': 200000,  # 20万
            'financial_interest': 100000,  # 10万
            'previous_loss': 500000,  # 50万
            'treasury_interest': 100000,  # 10万
            'financial_appropriation': 200000  # 20万
        }

        enterprise_info = {
            'business_type': 'limited_company',
            'registered_location': 'China',
            'actual_management_location': 'China',
            'annual_income': 1500000,  # 150万
            'total_assets': 40000000,  # 4000万
            'employees': 200
        }

        result = self.calculator.calculate_income_tax(financial_data, enterprise_info)
        assert 'taxpayer_info' in result
        assert 'direct_method' in result
        assert 'indirect_method' in result
        assert 'validation_result' in result
        assert 'final_result' in result

    def test_generate_tax_report(self):
        """测试生成企业所得税计算报告"""
        financial_data = {
            'total_income': 10000000,
            'accounting_profit': 2000000,
            'sales_revenue': 8000000,
            'wages': 2000000,
            'social_insurance': 200000,
            'previous_loss': 500000
        }

        enterprise_info = {
            'business_type': 'limited_company',
            'registered_location': 'China',
            'actual_management_location': 'China',
            'annual_income': 1500000,
            'total_assets': 40000000,
            'employees': 200
        }

        calculation_result = self.calculator.calculate_income_tax(financial_data, enterprise_info)
        report = self.calculator.generate_tax_report(calculation_result)
        assert isinstance(report, str)
        assert '企业所得税计算报告' in report
        assert '纳税人信息' in report
        assert '直接法计算' in report
        assert '间接法计算' in report
        assert '验证结果' in report
        assert '最终结果' in report


if __name__ == '__main__':
    pytest.main(['-v', __file__])
