#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
税务调整计算单元测试
测试 TaxAdjustment 类的所有方法
"""

import pytest
import os
from decimal import Decimal


from annual.tax_core.calculators.tax_adjustment import TaxAdjustment, TaxAdjustmentCalculator
from annual.tax_core.config.manager import ConfigManager


class TestTaxAdjustment:
    """税务调整计算器测试类"""
    
    @pytest.fixture
    def config_manager(self):
        """配置管理器 fixture（阶段B：统一配置源 config.json）"""
        config_path = os.path.join(
            os.path.dirname(__file__),
            '..', '..', 'config.json'
        )
        return ConfigManager(config_path)
    
    @pytest.fixture
    def adj_calculator(self, config_manager):
        """税务调整计算器 fixture"""
        return TaxAdjustment(config_manager=config_manager)
    
    # ========== 业务招待费调整测试 ==========
    
    def test_entertainment_expense_adjustment_case1(self, adj_calculator):
        """测试业务招待费调整 - 60%限额更低"""
        # 实际发生额100,000，收入10,000,000
        # 60%限额: 100,000 * 60% = 60,000
        # 5‰限额: 10,000,000 * 5‰ = 50,000
        # 扣除限额: MIN(60,000, 50,000) = 50,000
        # 调整额: 50,000 - 100,000 = -50,000（调增）
        result = adj_calculator.calculate_entertainment_expense_adjustment(
            actual_expense=100000,
            sales_revenue=10000000
        )
        
        assert result['limit_by_percentage'] == pytest.approx(60000, rel=1e-2)
        assert result['limit_by_revenue'] == pytest.approx(50000, rel=1e-2)
        assert result['deduction_limit'] == pytest.approx(50000, rel=1e-2)
        assert result['adjustment'] == pytest.approx(-50000, rel=1e-2)
        assert result['adjustment_type'] == '调增'
    
    def test_entertainment_expense_adjustment_case2(self, adj_calculator):
        """测试业务招待费调整 - 5‰限额更低"""
        # 实际发生额50,000，收入20,000,000
        # 60%限额: 50,000 * 60% = 30,000
        # 5‰限额: 20,000,000 * 5‰ = 100,000
        # 扣除限额: MIN(30,000, 100,000) = 30,000
        # 调整额: 30,000 - 50,000 = -20,000（调增）
        result = adj_calculator.calculate_entertainment_expense_adjustment(
            actual_expense=50000,
            sales_revenue=20000000
        )
        
        assert result['limit_by_percentage'] == pytest.approx(30000, rel=1e-2)
        assert result['limit_by_revenue'] == pytest.approx(100000, rel=1e-2)
        assert result['deduction_limit'] == pytest.approx(30000, rel=1e-2)
        assert result['adjustment'] == pytest.approx(-20000, rel=1e-2)
    
    def test_entertainment_expense_adjustment_no_adjustment(self, adj_calculator):
        """测试业务招待费调整 - 无需调整"""
        # 实际发生额小于扣除限额
        result = adj_calculator.calculate_entertainment_expense_adjustment(
            actual_expense=30000,
            sales_revenue=10000000
        )
        
        # 扣除限额: MIN(18,000, 50,000) = 18,000
        assert result['adjustment'] == pytest.approx(-12000, rel=1e-2)
    
    # ========== 广告费调整测试 ==========
    
    def test_advertising_expense_adjustment_under_limit(self, adj_calculator):
        """测试广告费调整 - 未超限额"""
        result = adj_calculator.calculate_advertising_expense_adjustment(
            actual_expense=1000000,
            sales_revenue=10000000,
            previous_carry_forward=0
        )
        
        # 扣除限额: 10,000,000 * 15% = 1,500,000
        assert result['deduction_limit'] == pytest.approx(1500000, rel=1e-2)
        # 实际1,000,000 < 1,500,000，无需调整
        assert result['adjustment'] == 0
        # 结转以后年度: 1,500,000 - 1,000,000 = 500,000
        assert result['new_carry_forward'] == pytest.approx(500000, rel=1e-2)
    
    def test_advertising_expense_adjustment_over_limit(self, adj_calculator):
        """测试广告费调整 - 超限额"""
        result = adj_calculator.calculate_advertising_expense_adjustment(
            actual_expense=2000000,
            sales_revenue=10000000,
            previous_carry_forward=0
        )
        
        # 扣除限额: 1,500,000
        # 调整额: 1,500,000 - 2,000,000 = -500,000
        assert result['adjustment'] == pytest.approx(-500000, rel=1e-2)
        assert result['adjustment_type'] == '调增'
        # 无结转
        assert result['new_carry_forward'] == 0
    
    def test_advertising_expense_adjustment_with_carry_forward(self, adj_calculator):
        """测试广告费调整 - 有以前年度结转"""
        result = adj_calculator.calculate_advertising_expense_adjustment(
            actual_expense=1800000,
            sales_revenue=10000000,
            previous_carry_forward=500000
        )
        
        # 扣除限额: 1,500,000
        # 可用扣除额: 1,500,000 + 500,000 = 2,000,000
        # 实际1,800,000 < 2,000,000，无需调整
        assert result['available_deduction'] == pytest.approx(2000000, rel=1e-2)
        assert result['adjustment'] == 0
        # 结转: 2,000,000 - 1,800,000 = 200,000
        assert result['new_carry_forward'] == pytest.approx(200000, rel=1e-2)
    
    # ========== 职工福利费调整测试 ==========
    
    def test_welfare_expense_adjustment_under_limit(self, adj_calculator):
        """测试职工福利费调整 - 未超限额"""
        result = adj_calculator.calculate_welfare_expense_adjustment(
            actual_expense=120000,
            total_wages=1000000
        )
        
        # 扣除限额: 1,000,000 * 14% = 140,000
        assert result['deduction_limit'] == pytest.approx(140000, rel=1e-2)
        # 实际120,000 < 140,000，无需调整
        assert result['adjustment'] == 0
    
    def test_welfare_expense_adjustment_over_limit(self, adj_calculator):
        """测试职工福利费调整 - 超限额"""
        result = adj_calculator.calculate_welfare_expense_adjustment(
            actual_expense=200000,
            total_wages=1000000
        )
        
        # 扣除限额: 140,000
        # 调整额: 140,000 - 200,000 = -60,000
        assert result['adjustment'] == pytest.approx(-60000, rel=1e-2)
        assert result['adjustment_type'] == '调增'
    
    # ========== 工会经费调整测试 ==========
    
    def test_union_expense_adjustment_under_limit(self, adj_calculator):
        """测试工会经费调整 - 未超限额"""
        result = adj_calculator.calculate_union_expense_adjustment(
            actual_expense=15000,
            total_wages=1000000
        )
        
        # 扣除限额: 1,000,000 * 2% = 20,000
        assert result['deduction_limit'] == pytest.approx(20000, rel=1e-2)
        # 实际15,000 < 20,000，无需调整
        assert result['adjustment'] == 0
    
    def test_union_expense_adjustment_over_limit(self, adj_calculator):
        """测试工会经费调整 - 超限额"""
        result = adj_calculator.calculate_union_expense_adjustment(
            actual_expense=30000,
            total_wages=1000000
        )
        
        # 扣除限额: 20,000
        # 调整额: 20,000 - 30,000 = -10,000
        assert result['adjustment'] == pytest.approx(-10000, rel=1e-2)
    
    # ========== 职工教育经费调整测试 ==========
    
    def test_education_expense_adjustment_under_limit(self, adj_calculator):
        """测试职工教育经费调整 - 未超限额"""
        result = adj_calculator.calculate_education_expense_adjustment(
            actual_expense=60000,
            total_wages=1000000,
            previous_carry_forward=0
        )
        
        # 扣除限额: 1,000,000 * 8% = 80,000
        assert result['deduction_limit'] == pytest.approx(80000, rel=1e-2)
        # 实际60,000 < 80,000，无需调整
        assert result['adjustment'] == 0
    
    def test_education_expense_adjustment_over_limit(self, adj_calculator):
        """测试职工教育经费调整 - 超限额"""
        result = adj_calculator.calculate_education_expense_adjustment(
            actual_expense=100000,
            total_wages=1000000,
            previous_carry_forward=0
        )
        
        # 扣除限额: 80,000
        # 调整额: 80,000 - 100,000 = -20,000
        assert result['adjustment'] == pytest.approx(-20000, rel=1e-2)
        # 结转: 20,000
        assert result['new_carry_forward'] == pytest.approx(20000, rel=1e-2)
    
    # ========== 捐赠支出调整测试 ==========
    
    def test_donation_expense_adjustment_under_limit(self, adj_calculator):
        """测试捐赠支出调整 - 未超限额"""
        result = adj_calculator.calculate_donation_expense_adjustment(
            actual_expense=100000,
            total_profit=1000000,
            previous_carry_forward=0
        )
        
        # 扣除限额: 1,000,000 * 12% = 120,000
        assert result['deduction_limit'] == pytest.approx(120000, rel=1e-2)
        # 实际100,000 < 120,000，无需调整
        assert result['adjustment'] == 0
    
    def test_donation_expense_adjustment_over_limit(self, adj_calculator):
        """测试捐赠支出调整 - 超限额"""
        result = adj_calculator.calculate_donation_expense_adjustment(
            actual_expense=150000,
            total_profit=1000000,
            previous_carry_forward=0
        )
        
        # 扣除限额: 120,000
        # 调整额: 120,000 - 150,000 = -30,000
        assert result['adjustment'] == pytest.approx(-30000, rel=1e-2)
    
    # ========== 研发费用加计扣除测试 ==========
    
    def test_rd_deduction(self, adj_calculator):
        """测试研发费用加计扣除"""
        result = adj_calculator.calculate_rd_deduction(
            actual_rd_expense=1000000
        )
        
        # 加计扣除比例: 100%
        assert result['deduction_rate'] == pytest.approx(1.0, rel=1e-2)
        # 加计扣除额: 1,000,000 * 100% = 1,000,000
        assert result['additional_deduction'] == pytest.approx(1000000, rel=1e-2)
    
    def test_rd_deduction_zero(self, adj_calculator):
        """测试零研发费用"""
        result = adj_calculator.calculate_rd_deduction(actual_rd_expense=0)
        
        assert result['additional_deduction'] == 0
    
    # ========== 综合计算测试 ==========
    
    def test_calculate_all_adjustments(self, adj_calculator):
        """测试综合计算所有调整项"""
        financial_data = {
            'sales_revenue': 10000000,
            'total_wages': 2000000,
            'total_profit': 3000000,
            'entertainment_expense': 100000,
            'advertising_expense': 2000000,
            'welfare_expense': 300000,
            'union_expense': 50000,
            'education_expense': 180000,
            'donation_expense': 400000,
            'rd_expense': 500000,
            'previous_carry_forwards': {
                'advertising_expense': 200000,
                'education_expense': 50000
            }
        }
        
        result = adj_calculator.calculate_all_adjustments(financial_data)
        
        # 检查所有调整项
        assert 'entertainment_expense' in result
        assert 'advertising_expense' in result
        assert 'welfare_expense' in result
        assert 'union_expense' in result
        assert 'education_expense' in result
        assert 'donation_expense' in result
        assert 'rd_deduction' in result
        assert 'summary' in result
        
        # 检查汇总
        assert 'total_adjustment' in result['summary']
        assert 'adjustment_details' in result['summary']
    
    # ========== 边界条件测试 ==========
    
    def test_zero_amounts(self, adj_calculator):
        """测试零金额处理"""
        result = adj_calculator.calculate_entertainment_expense_adjustment(
            actual_expense=0,
            sales_revenue=1000000
        )
        
        assert result['actual_expense'] == 0
        assert result['deduction_limit'] == 0
        assert result['adjustment'] == 0
    
    # ========== 向后兼容性测试 ==========
    
    def test_backward_compatibility(self, config_manager):
        """测试向后兼容性（TaxAdjustmentCalculator 别名）"""
        # 使用旧类名应能正常工作
        calc = TaxAdjustmentCalculator(config_manager=config_manager)
        
        result = calc.calculate_rd_deduction(actual_rd_expense=100000)
        assert result['additional_deduction'] == pytest.approx(100000, rel=1e-2)


if __name__ == '__main__':
    pytest.main([__file__, '-v'])
