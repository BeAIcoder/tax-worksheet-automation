# -*- coding: utf-8 -*-
"""
以前年度亏损弥补模块单元测试

测试亏损弥补计算器的各项功能
"""

import pytest
from decimal import Decimal
from annual.tax_core.calculators.loss_carryforward import (
    LossCarryforwardCalculator,
    LossType,
    LossStatus,
    ResidentIncomeTaxCalculator,
    NonResidentIncomeTaxCalculator
)


class TestLossTypeAndStatus:
    """测试亏损类型和状态枚举"""

    def test_loss_type_constants(self):
        """测试亏损类型常量"""
        assert LossType.NORMAL == "normal"
        assert LossType.HIGH_TECH == "high_tech"
        assert LossType.TECH_SME == "tech_sme"

    def test_loss_status_constants(self):
        """测试亏损状态常量"""
        assert LossStatus.PENDING == "pending"
        assert LossStatus.PARTIAL == "partial"
        assert LossStatus.COMPLETED == "completed"
        assert LossStatus.EXPIRED == "expired"


class TestLossCarryforwardCalculator:
    """测试亏损弥补计算器"""

    @pytest.fixture
    def calculator(self):
        """创建亏损弥补计算器实例"""
        return LossCarryforwardCalculator()

    def test_determine_loss_type_normal(self, calculator):
        """测试普通企业亏损类型识别"""
        enterprise_info = {'is_high_tech': False, 'is_tech_sme': False}
        loss_type = calculator.determine_loss_type(enterprise_info)
        assert loss_type == LossType.NORMAL

    def test_determine_loss_type_high_tech(self, calculator):
        """测试高新技术企业亏损类型识别"""
        enterprise_info = {'is_high_tech': True, 'is_tech_sme': False}
        loss_type = calculator.determine_loss_type(enterprise_info)
        assert loss_type == LossType.HIGH_TECH

    def test_determine_loss_type_tech_sme(self, calculator):
        """测试科技型中小企业亏损类型识别"""
        enterprise_info = {'is_high_tech': False, 'is_tech_sme': True}
        loss_type = calculator.determine_loss_type(enterprise_info)
        assert loss_type == LossType.HIGH_TECH

    def test_get_carryforward_years_normal(self, calculator):
        """测试普通企业弥补年限"""
        years = calculator.get_carryforward_years(LossType.NORMAL)
        assert years == 5

    def test_get_carryforward_years_high_tech(self, calculator):
        """测试高新企业弥补年限"""
        years = calculator.get_carryforward_years(LossType.HIGH_TECH)
        assert years == 10

    def test_calculate_tax_adjusted_loss_with_loss(self, calculator):
        """测试税法调整后亏损计算（存在亏损）"""
        accounting_profit = Decimal("-1000000")  # 亏损100万
        tax_adjustments = {
            'adjustment_add': Decimal("100000"),  # 调增10万
            'adjustment_sub': Decimal("50000"),   # 调减5万
            'non_taxable_income': Decimal("20000"),  # 不征税收入2万
            'tax_exempt_income': Decimal("30000")   # 免税收入3万
        }

        result = calculator.calculate_tax_adjusted_loss(accounting_profit, tax_adjustments)

        assert result['is_loss'] == True
        assert result['loss_amount'] > 0
        # 税法调整后亏损 = -100 + 10 - 5 - 2 - 3 = -100（还是100万亏损）
        assert result['loss_amount'] == Decimal("1000000")

    def test_calculate_tax_adjusted_loss_with_profit(self, calculator):
        """测试税法调整后亏损计算（存在盈利）"""
        accounting_profit = Decimal("500000")  # 盈利50万
        tax_adjustments = {
            'adjustment_add': Decimal("100000"),
            'adjustment_sub': Decimal("50000"),
            'non_taxable_income': Decimal("20000"),
            'tax_exempt_income': Decimal("30000")
        }

        result = calculator.calculate_tax_adjusted_loss(accounting_profit, tax_adjustments)

        assert result['is_loss'] == False
        assert result['loss_amount'] == Decimal("0")
        # 税法调整后盈利 = 50 + 10 - 5 - 2 - 3 = 50万

    def test_register_loss_normal_enterprise(self, calculator):
        """测试普通企业亏损登记"""
        loss_record = calculator.register_loss(
            loss_year=2024,
            loss_amount=Decimal("1000000"),
            loss_type=LossType.NORMAL,
            enterprise_info={'name': '测试企业'}
        )

        assert loss_record['loss_year'] == 2024
        assert loss_record['loss_amount'] == Decimal("1000000")
        assert loss_record['remaining_amount'] == Decimal("1000000")
        assert loss_record['loss_type'] == LossType.NORMAL
        assert loss_record['carryforward_years'] == 5
        assert loss_record['expiry_year'] == 2029  # 2024 + 5
        assert loss_record['status'] == LossStatus.PENDING

    def test_register_loss_high_tech_enterprise(self, calculator):
        """测试高新企业亏损登记"""
        loss_record = calculator.register_loss(
            loss_year=2024,
            loss_amount=Decimal("2000000"),
            loss_type=LossType.HIGH_TECH,
            enterprise_info={'name': '高新企业'}
        )

        assert loss_record['loss_type'] == LossType.HIGH_TECH
        assert loss_record['carryforward_years'] == 10
        assert loss_record['expiry_year'] == 2034  # 2024 + 10

    def test_update_loss_record_partial(self, calculator):
        """测试部分弥补亏损记录"""
        # 先登记一笔亏损
        loss_record = calculator.register_loss(
            loss_year=2024,
            loss_amount=Decimal("1000000"),
            loss_type=LossType.NORMAL
        )
        loss_id = loss_record['id']

        # 部分弥补
        updated_record = calculator.update_loss_record(
            loss_id=loss_id,
            makeup_amount=Decimal("300000"),
            makeup_year=2025
        )

        assert updated_record['remaining_amount'] == Decimal("700000")
        assert updated_record['status'] == LossStatus.PARTIAL
        assert len(updated_record['makeup_details']) == 1
        assert updated_record['makeup_details'][0]['makeup_amount'] == Decimal("300000")

    def test_update_loss_record_full(self, calculator):
        """测试全额弥补亏损记录"""
        loss_record = calculator.register_loss(
            loss_year=2024,
            loss_amount=Decimal("1000000"),
            loss_type=LossType.NORMAL
        )
        loss_id = loss_record['id']

        # 全额弥补
        updated_record = calculator.update_loss_record(
            loss_id=loss_id,
            makeup_amount=Decimal("1000000"),
            makeup_year=2025
        )

        assert updated_record['remaining_amount'] == Decimal("0")
        assert updated_record['status'] == LossStatus.COMPLETED

    def test_update_loss_record_exceed_amount(self, calculator):
        """测试弥补金额超限"""
        from annual.tax_core.exceptions import ValidationError

        loss_record = calculator.register_loss(
            loss_year=2024,
            loss_amount=Decimal("1000000"),
            loss_type=LossType.NORMAL
        )
        loss_id = loss_record['id']

        with pytest.raises(ValidationError):
            calculator.update_loss_record(
                loss_id=loss_id,
                makeup_amount=Decimal("2000000"),
                makeup_year=2025
            )

    def test_update_loss_record_expired(self, calculator):
        """测试弥补超出期限"""
        from annual.tax_core.exceptions import ValidationError

        loss_record = calculator.register_loss(
            loss_year=2020,  # 2020年亏损，5年弥补期，2025年到期
            loss_amount=Decimal("1000000"),
            loss_type=LossType.NORMAL
        )
        loss_id = loss_record['id']

        with pytest.raises(ValidationError):
            calculator.update_loss_record(
                loss_id=loss_id,
                makeup_amount=Decimal("500000"),
                makeup_year=2030
            )

    def test_calculate_loss_carryforward_single_loss(self, calculator):
        """测试单笔亏损弥补计算"""
        # 登记亏损（使用最近年份，确保在弥补期内）
        # 2024年亏损，5年弥补期，2029年到期
        calculator.register_loss(
            loss_year=2024,
            loss_amount=Decimal("1000000"),
            loss_type=LossType.NORMAL
        )

        # 用200万利润弥补
        result = calculator.calculate_loss_carryforward(Decimal("2000000"))

        assert result['can_carryforward'] == True
        assert result['total_carryforward_amount'] == Decimal("1000000")
        assert result['remaining_profit'] == Decimal("1000000")
        assert len(result['carryforward_details']) == 1

    def test_calculate_loss_carryforward_multiple_losses(self, calculator):
        """测试多笔亏损弥补计算（先亏先补）"""
        # 登记多笔亏损（使用最近年份）
        calculator.register_loss(loss_year=2022, loss_amount=Decimal("500000"), loss_type=LossType.NORMAL)
        calculator.register_loss(loss_year=2023, loss_amount=Decimal("800000"), loss_type=LossType.NORMAL)
        calculator.register_loss(loss_year=2024, loss_amount=Decimal("1000000"), loss_type=LossType.NORMAL)

        # 用80万利润弥补（先弥补2022年的50万，再弥补2023年的30万）
        result = calculator.calculate_loss_carryforward(Decimal("800000"))

        assert result['can_carryforward'] == True
        assert result['total_carryforward_amount'] == Decimal("800000")
        assert len(result['carryforward_details']) == 2
        assert result['carryforward_details'][0]['loss_year'] == 2022
        assert result['carryforward_details'][0]['carryforward_amount'] == Decimal("500000")
        assert result['carryforward_details'][1]['loss_year'] == 2023
        assert result['carryforward_details'][1]['carryforward_amount'] == Decimal("300000")

    def test_calculate_loss_carryforward_no_profit(self, calculator):
        """测试无利润情况"""
        calculator.register_loss(
            loss_year=2020,
            loss_amount=Decimal("1000000"),
            loss_type=LossType.NORMAL
        )

        result = calculator.calculate_loss_carryforward(Decimal("-500000"))  # 亏损

        assert result['can_carryforward'] == False
        assert result['total_carryforward_amount'] == Decimal("0")

    def test_get_loss_ledger(self, calculator):
        """测试获取亏损台账"""
        calculator.register_loss(loss_year=2022, loss_amount=Decimal("500000"), loss_type=LossType.NORMAL)
        calculator.register_loss(loss_year=2023, loss_amount=Decimal("800000"), loss_type=LossType.NORMAL)
        calculator.register_loss(loss_year=2024, loss_amount=Decimal("1000000"), loss_type=LossType.NORMAL)

        # 获取全部
        all_losses = calculator.get_loss_ledger()
        assert len(all_losses) == 3

        # 按状态筛选
        pending_losses = calculator.get_loss_ledger(status=LossStatus.PENDING)
        assert len(pending_losses) == 3

        # 按年度筛选
        year_2023_losses = calculator.get_loss_ledger(loss_year=2023)
        assert len(year_2023_losses) == 1
        assert year_2023_losses[0]['loss_amount'] == Decimal("800000")

    def test_get_loss_summary(self, calculator):
        """测试获取亏损汇总信息"""
        calculator.register_loss(loss_year=2022, loss_amount=Decimal("500000"), loss_type=LossType.NORMAL)
        calculator.register_loss(loss_year=2023, loss_amount=Decimal("800000"), loss_type=LossType.NORMAL)

        # 部分弥补第一笔
        losses = calculator.get_loss_ledger()
        calculator.update_loss_record(loss_id=losses[0]['id'], makeup_amount=Decimal("300000"), makeup_year=2025)

        summary = calculator.get_loss_summary()

        assert summary['总亏损笔数'] == 2
        assert summary['总亏损金额'] == Decimal("1300000")
        assert summary['待弥补笔数'] == 1
        assert summary['部分弥补笔数'] == 1

    def test_validate_loss_carryforward_valid(self, calculator):
        """测试亏损弥补合规性验证（有效情况）"""
        result = calculator.validate_loss_carryforward(
            loss_year=2024,
            loss_amount=Decimal("1000000"),
            enterprise_info={'is_high_tech': False}
        )

        assert result['is_valid'] == True
        assert len(result['errors']) == 0
        assert result['loss_type'] == LossType.NORMAL
        assert result['carryforward_years'] == 5
        assert result['expiry_year'] == 2029

    def test_validate_loss_carryforward_invalid_amount(self, calculator):
        """测试亏损弥补合规性验证（无效金额）"""
        result = calculator.validate_loss_carryforward(
            loss_year=2024,
            loss_amount=Decimal("-1000000"),  # 负数
            enterprise_info={'is_high_tech': False}
        )

        assert result['is_valid'] == False
        assert len(result['errors']) > 0

    def test_validate_loss_carryforward_future_year(self, calculator):
        """测试亏损弥补合规性验证（未来年度）"""
        result = calculator.validate_loss_carryforward(
            loss_year=2030,  # 未来年度
            loss_amount=Decimal("1000000"),
            enterprise_info={'is_high_tech': False}
        )

        assert result['is_valid'] == False
        assert any('不能晚于' in e for e in result['errors'])


class TestResidentIncomeTaxCalculator:
    """测试居民企业应纳税所得额计算器"""

    @pytest.fixture
    def calculator(self):
        """创建居民企业计算器实例"""
        return ResidentIncomeTaxCalculator()

    def test_calculate_direct_method(self, calculator):
        """测试直接法计算"""
        result = calculator.calculate_direct_method(
            total_income=Decimal("10000000"),
            non_taxable_income=Decimal("500000"),
            tax_exempt_income=Decimal("300000"),
            total_deductions=Decimal("6000000"),
            previous_loss=Decimal("1000000")
        )

        assert result['method'] == 'direct'
        # 应纳税所得额 = 1000 - 50 - 30 - 600 - 100 = 220
        assert result['taxable_income'] == Decimal("2200000")
        assert result['is_profit'] == True

    def test_calculate_direct_method_with_full_loss(self, calculator):
        """测试直接法计算（利润全部被亏损弥补）"""
        result = calculator.calculate_direct_method(
            total_income=Decimal("1000000"),
            non_taxable_income=Decimal("0"),
            tax_exempt_income=Decimal("0"),
            total_deductions=Decimal("500000"),
            previous_loss=Decimal("800000")
        )

        # 应纳税所得额 = 100 - 0 - 0 - 50 - 80 = -30（亏损）
        assert result['taxable_income'] == Decimal("-300000")
        assert result['is_profit'] == False

    def test_calculate_indirect_method(self, calculator):
        """测试间接法计算"""
        result = calculator.calculate_indirect_method(
            accounting_profit=Decimal("2000000"),
            adjustment_add=Decimal("300000"),
            adjustment_sub=Decimal("100000")
        )

        assert result['method'] == 'indirect'
        # 应纳税所得额 = 200 + 30 - 10 = 220
        assert result['taxable_income'] == Decimal("2200000")
        assert result['is_profit'] == True

    def test_calculate_with_loss_carryforward(self, calculator):
        """测试含亏损弥补的计算"""
        # 先登记一笔亏损（使用最近年份，在弥补期内）
        # 2024年亏损，5年弥补期，2029年到期
        calculator.loss_calculator.register_loss(
            loss_year=2024,
            loss_amount=Decimal("1000000"),
            loss_type=LossType.NORMAL
        )

        # 用200万利润弥补
        result = calculator.calculate_with_loss_carryforward(
            current_year_profit=Decimal("2000000"),
            enterprise_info={'is_high_tech': False}
        )

        assert result['final_taxable_income'] == Decimal("1000000")
        assert result['loss_carryforward']['can_carryforward'] == True


class TestNonResidentIncomeTaxCalculator:
    """测试非居民企业应纳税所得额计算器"""

    @pytest.fixture
    def calculator(self):
        """创建非居民企业计算器实例"""
        return NonResidentIncomeTaxCalculator()

    def test_calculate_offshore_income_interest(self, calculator):
        """测试利息收入全额计入"""
        result = calculator.calculate_offshore_income(
            income_type='interest',
            gross_income=Decimal("1000000")
        )

        assert result['is_offshore'] == True
        assert result['taxable_income'] == Decimal("1000000")

    def test_calculate_offshore_income_dividend(self, calculator):
        """测试股息红利全额计入"""
        result = calculator.calculate_offshore_income(
            income_type='dividend',
            gross_income=Decimal("500000")
        )

        assert result['taxable_income'] == Decimal("500000")

    def test_calculate_offshore_income_asset_transfer(self, calculator):
        """测试资产转让所得（需要财产净值）"""
        result = calculator.calculate_offshore_income(
            income_type='asset_transfer',
            gross_income=Decimal("1000000")
        )

        assert result['income_type'] == 'asset_transfer'
        assert result['taxable_income'] is None  # 需要财产净值
        assert '财产净值' in result['note']


class TestAuditLog:
    """测试审计日志功能"""

    @pytest.fixture
    def calculator(self):
        """创建亏损弥补计算器实例"""
        return LossCarryforwardCalculator()

    def test_audit_log_on_register(self, calculator):
        """测试登记操作产生审计日志"""
        calculator.register_loss(
            loss_year=2020,
            loss_amount=Decimal("1000000"),
            loss_type=LossType.NORMAL
        )

        logs = calculator.get_audit_log(action="REGISTER_LOSS")
        assert len(logs) == 1
        assert logs[0]['action'] == "REGISTER_LOSS"

    def test_audit_log_on_update(self, calculator):
        """测试更新操作产生审计日志"""
        record = calculator.register_loss(
            loss_year=2020,
            loss_amount=Decimal("1000000"),
            loss_type=LossType.NORMAL
        )

        calculator.update_loss_record(
            loss_id=record['id'],
            makeup_amount=Decimal("500000"),
            makeup_year=2021
        )

        logs = calculator.get_audit_log(action="UPDATE_LOSS_CARRYFORWARD")
        assert len(logs) == 1

    def test_get_audit_log_with_date_filter(self, calculator):
        """测试审计日志日期筛选"""
        calculator.register_loss(
            loss_year=2020,
            loss_amount=Decimal("1000000"),
            loss_type=LossType.NORMAL
        )

        logs = calculator.get_audit_log()
        assert len(logs) >= 1


class TestEdgeCases:
    """测试边界情况处理"""

    @pytest.fixture
    def calculator(self):
        """创建亏损弥补计算器实例"""
        return LossCarryforwardCalculator()

    def test_loss_zero_amount(self, calculator):
        """测试零金额亏损"""
        record = calculator.register_loss(
            loss_year=2024,
            loss_amount=Decimal("0"),
            loss_type=LossType.NORMAL
        )
        assert record['loss_amount'] == Decimal("0")

    def test_loss_very_large_amount(self, calculator):
        """测试大金额亏损"""
        large_amount = Decimal("999999999999")
        record = calculator.register_loss(
            loss_year=2024,
            loss_amount=large_amount,
            loss_type=LossType.NORMAL
        )
        assert record['loss_amount'] == large_amount

    def test_multiple_year_losses_same_year(self, calculator):
        """测试同一年度多笔亏损"""
        calculator.register_loss(
            loss_year=2024,
            loss_amount=Decimal("500000"),
            loss_type=LossType.NORMAL
        )
        calculator.register_loss(
            loss_year=2024,
            loss_amount=Decimal("800000"),
            loss_type=LossType.NORMAL
        )

        losses_2024 = calculator.get_loss_ledger(loss_year=2024)
        assert len(losses_2024) == 2

    def test_loss_type_change(self, calculator):
        """测试企业类型变更情况"""
        # 2024年登记时为普通企业
        record = calculator.register_loss(
            loss_year=2024,
            loss_amount=Decimal("1000000"),
            loss_type=LossType.NORMAL
        )

        # 2029年，企业升级为高新技术企业
        # 但2024年的亏损弥补期仍然是5年（按登记时的类型）
        assert record['loss_type'] == LossType.NORMAL
        assert record['expiry_year'] == 2029

    def test_loss_carryforward_exactly_at_expiry(self, calculator):
        """测试在最后一年弥补"""
        record = calculator.register_loss(
            loss_year=2024,
            loss_amount=Decimal("1000000"),
            loss_type=LossType.NORMAL
        )
        loss_id = record['id']

        # 在到期年份2029年弥补
        updated = calculator.update_loss_record(
            loss_id=loss_id,
            makeup_amount=Decimal("1000000"),
            makeup_year=2029
        )

        assert updated['status'] == LossStatus.COMPLETED


if __name__ == '__main__':
    pytest.main([__file__, '-v', '--tb=short'])