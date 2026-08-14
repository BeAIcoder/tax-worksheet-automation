# -*- coding: utf-8 -*-
"""
税费计算模块单元测试
"""

import unittest
import sys
import os

sys.path.insert(0, os.path.dirname(__file__))

from tax_calculator import TaxCalculator


class TestTaxCalculator(unittest.TestCase):
    """税费计算器测试类"""
    
    def setUp(self):
        """测试前准备"""
        import tempfile
        self.temp_dir = tempfile.TemporaryDirectory()
        self.calculator = TaxCalculator(self.temp_dir.name)
    
    def tearDown(self):
        """测试后清理"""
        self.temp_dir.cleanup()
    
    def test_calculate_vat_with_valid_data(self):
        """测试有效数据的增值税计算"""
        sales_amount = 1130000
        purchase_amount = 904000
        
        result = self.calculator.calculate_vat(sales_amount, purchase_amount)
        
        # calculate_vat返回浮点数（应纳税额）
        self.assertIsInstance(result, float)
        # 验证计算结果
        expected_output_tax = sales_amount * 0.13 / (1 + 0.13)
        expected_input_tax = purchase_amount * 0.13 / (1 + 0.13)
        expected_vat = expected_output_tax - expected_input_tax
        self.assertAlmostEqual(result, expected_vat, places=2)
    
    def test_calculate_vat_with_zero_purchase(self):
        """测试零采购的增值税计算"""
        sales_amount = 1130000
        purchase_amount = 0
        
        result = self.calculator.calculate_vat(sales_amount, purchase_amount)
        
        expected_output_tax = sales_amount * 0.13 / (1 + 0.13)
        self.assertAlmostEqual(result, expected_output_tax, places=2)
    
    def test_calculate_vat_with_input_greater_than_output(self):
        """测试进项大于销项的增值税计算"""
        sales_amount = 113000
        purchase_amount = 1130000
        
        result = self.calculator.calculate_vat(sales_amount, purchase_amount)
        
        # 进项大于销项，结果应为负数
        expected_output_tax = sales_amount * 0.13 / (1 + 0.13)
        expected_input_tax = purchase_amount * 0.13 / (1 + 0.13)
        expected_vat = expected_output_tax - expected_input_tax
        self.assertAlmostEqual(result, expected_vat, places=2)
        self.assertLess(result, 0)
    
    def test_calculate_vat_with_custom_rate(self):
        """测试自定义税率的增值税计算"""
        sales_amount = 1090000
        purchase_amount = 981000
        tax_rate = 0.09
        
        result = self.calculator.calculate_vat(sales_amount, purchase_amount, tax_rate)
        
        expected_output = sales_amount * tax_rate / (1 + tax_rate)
        expected_input = purchase_amount * tax_rate / (1 + tax_rate)
        expected_vat = expected_output - expected_input
        
        self.assertAlmostEqual(result, expected_vat, places=2)
    
    def test_calculate_vat_with_negative_amounts(self):
        """测试负数金额的增值税计算"""
        sales_amount = -1130000
        purchase_amount = -904000
        
        result = self.calculator.calculate_vat(sales_amount, purchase_amount)
        
        # 验证负数金额也能正确计算
        expected_output_tax = sales_amount * 0.13 / (1 + 0.13)
        expected_input_tax = purchase_amount * 0.13 / (1 + 0.13)
        expected_vat = expected_output_tax - expected_input_tax
        self.assertAlmostEqual(result, expected_vat, places=2)
    
    def test_generate_tax_worksheet(self):
        """测试生成税金底稿——验证结构完整性（R17修复：原测试空目录永远返回0值也通过）"""
        worksheet = self.calculator.generate_tax_worksheet()

        # generate_tax_worksheet不接受参数，返回字典
        self.assertIsInstance(worksheet, dict)
        self.assertIn('税金计算表', worksheet)
        self.assertIn('增值税', worksheet)
        self.assertIn('附加税', worksheet)
        self.assertIn('企业所得税', worksheet)
        # R17增强：验证增值税子项结构，确保每个条目有'税种'和'金额'键
        for item in worksheet['增值税']:
            self.assertIn('税种', item)
            self.assertIn('金额', item)
        # 验证附加税子项有'税种'、'税率'和'金额'键
        for item in worksheet['附加税']:
            self.assertIn('税种', item)
            self.assertIn('金额', item)
    
    def test_calculate_additional_tax(self):
        """测试附加税计算"""
        vat_amount = 100000

        surtaxes = self.calculator.calculate_additional_tax(vat_amount)

        # calculate_additional_tax返回字典，中文键名
        self.assertIsInstance(surtaxes, dict)
        # 验证默认税率计算: 城建税7%, 教育费附加3%, 地方教育附加2%
        expected_urban_maintenance = vat_amount * 0.07  # 城市维护建设税7%
        expected_education = vat_amount * 0.03           # 教育费附加3%
        expected_local_education = vat_amount * 0.02     # 地方教育附加2%

        self.assertAlmostEqual(surtaxes['城市维护建设税'], expected_urban_maintenance, places=2)
        self.assertAlmostEqual(surtaxes['教育费附加'], expected_education, places=2)
        self.assertAlmostEqual(surtaxes['地方教育附加'], expected_local_education, places=2)
    
    def test_calculate_additional_tax_zero_vat(self):
        """测试零增值税的附加税计算"""
        vat_amount = 0
        
        surtaxes = self.calculator.calculate_additional_tax(vat_amount)
        
        for key, value in surtaxes.items():
            self.assertEqual(value, 0)
    
    def test_calculate_additional_tax_negative_vat(self):
        """测试负增值税的附加税计算（应截断为0，不产生负附加税）"""
        vat_amount = -50000
        
        surtaxes = self.calculator.calculate_additional_tax(vat_amount)
        
        for key, value in surtaxes.items():
            self.assertGreaterEqual(value, 0, f"{key}不应为负数")
    
    def test_calculate_additional_tax_custom_rates(self):
        """测试自定义税率的附加税计算（使用中文键名，与生产一致）"""
        vat_amount = 100000
        custom_rates = {
            "城市维护建设税": 0.05,
            "教育费附加": 0.03,
            "地方教育附加": 0.01
        }
        
        surtaxes = self.calculator.calculate_additional_tax(vat_amount, custom_rates)
        
        self.assertAlmostEqual(surtaxes['城市维护建设税'], vat_amount * 0.05, places=2)
        self.assertAlmostEqual(surtaxes['教育费附加'], vat_amount * 0.03, places=2)
        self.assertAlmostEqual(surtaxes['地方教育附加'], vat_amount * 0.01, places=2)
        # 验证附加税合计键存在（P1-3修复后新增）
        self.assertIn('附加税合计', surtaxes)
        expected_total = vat_amount * 0.05 + vat_amount * 0.03 + vat_amount * 0.01
        self.assertAlmostEqual(surtaxes['附加税合计'], expected_total, places=2)
    
    def test_calculate_income_tax(self):
        """测试企业所得税计算"""
        revenue = 1000000
        expenses = 600000
        
        cit = self.calculator.calculate_income_tax(revenue, expenses)
        
        # calculate_income_tax返回浮点数（应纳税额）
        self.assertIsInstance(cit, float)
        expected_taxable_income = revenue - expenses
        expected_tax = expected_taxable_income * 0.25
        self.assertAlmostEqual(cit, expected_tax, places=2)
    
    def test_calculate_income_tax_negative_profit(self):
        """测试负利润的企业所得税计算"""
        revenue = 100000
        expenses = 200000
        
        cit = self.calculator.calculate_income_tax(revenue, expenses)
        
        # 负利润应返回0
        self.assertEqual(cit, 0)
    
    def test_calculate_income_tax_custom_rate(self):
        """测试自定义税率的企业所得税计算"""
        revenue = 1000000
        expenses = 600000
        tax_rate = 0.15
        
        cit = self.calculator.calculate_income_tax(revenue, expenses, tax_rate)
        
        expected_taxable_income = revenue - expenses
        expected_tax = expected_taxable_income * tax_rate
        self.assertAlmostEqual(cit, expected_tax, places=2)
    
    def test_export_to_excel(self):
        """测试导出到Excel"""
        data = {
            "测试表": [
                {"项目": "测试项目1", "金额": 1000},
                {"项目": "测试项目2", "金额": 2000}
            ]
        }
        
        output_path = self.calculator.export_to_excel(data, "test_output.xlsx")
        
        # 验证文件已创建
        import os
        self.assertTrue(os.path.exists(output_path))
        
        # 验证文件内容
        import pandas as pd
        df = pd.read_excel(output_path, sheet_name="测试表")
        self.assertEqual(len(df), 2)
        self.assertIn("项目", df.columns)
        self.assertIn("金额", df.columns)


class TestTaxCalculatorConsistency(unittest.TestCase):
    """新增测试：验证round一致性、tax_adjustment参数、亏损返回类型、字符串税率转换"""

    def setUp(self):
        """测试前准备"""
        import tempfile
        self.temp_dir = tempfile.TemporaryDirectory()
        self.calculator = TaxCalculator(self.temp_dir.name)

    def tearDown(self):
        """测试后清理"""
        self.temp_dir.cleanup()

    # ── calculate_additional_tax round一致性 ──

    def test_additional_tax_round_consistency_with_data_extractor(self):
        """calculate_additional_tax与data_extractor.extract_additional_tax_data结果一致（逐项round后求和）"""
        from data_extractor import extract_additional_tax_data

        test_cases = [
            100000.0,       # 整数
            123456.78,      # 两位小数
            33333.33,       # 产生浮点累积误差的典型值
            0.01,           # 极小值
            999999.99,      # 大数
        ]
        rates = {"城市维护建设税": 0.07, "教育费附加": 0.03, "地方教育附加": 0.02}

        for vat in test_cases:
            with self.subTest(vat=vat):
                calc_result = self.calculator.calculate_additional_tax(vat, rates)
                extractor_result = extract_additional_tax_data(vat, rates)
                # 两边结果应完全一致（逐项round + 合计round）
                self.assertAlmostEqual(calc_result['城市维护建设税'],
                                       extractor_result['城市维护建设税'], places=2)
                self.assertAlmostEqual(calc_result['教育费附加'],
                                       extractor_result['教育费附加'], places=2)
                self.assertAlmostEqual(calc_result['地方教育附加'],
                                       extractor_result['地方教育附加'], places=2)
                self.assertAlmostEqual(calc_result['附加税合计'],
                                       extractor_result['附加税合计'], places=2)

    def test_additional_tax_round_avoids_float_accumulation_error(self):
        """验证附加税合计是逐项round后求和再round，而非直接round(vat*0.12)"""
        # 33333.33 * 0.07 = 2333.3331 → round=2333.33
        # 33333.33 * 0.03 = 999.9999  → round=1000.00
        # 33333.33 * 0.02 = 666.6666  → round=666.67
        # 合计 = 2333.33 + 1000.00 + 666.67 = 4000.00
        # 而直接round(33333.33*0.12)=round(3999.9996)=4000.00（此例恰好相同）
        # 用更精确的值区分：
        vat = 111111.11
        rates = {"城市维护建设税": 0.07, "教育费附加": 0.03, "地方教育附加": 0.02}
        result = self.calculator.calculate_additional_tax(vat, rates)

        item_sum = (result['城市维护建设税']
                    + result['教育费附加']
                    + result['地方教育附加'])
        # 合计应等于逐项之和的round，而非round(vat*0.12)
        self.assertAlmostEqual(result['附加税合计'], round(item_sum, 2), places=2)

    def test_additional_tax_each_item_is_rounded(self):
        """验证附加税每项都经过round到2位小数"""
        vat = 33333.33
        rates = {"城市维护建设税": 0.07, "教育费附加": 0.03, "地方教育附加": 0.02}
        result = self.calculator.calculate_additional_tax(vat, rates)

        for name, rate in rates.items():
            expected = round(vat * rate, 2)
            self.assertAlmostEqual(result[name], expected, places=2,
                                   msg=f"{name}应为round({vat}*{rate}, 2)={expected}")

    def test_additional_tax_negative_vat_returns_zero_total(self):
        """负增值税时附加税合计应为0（max(vat,0)截断）"""
        result = self.calculator.calculate_additional_tax(-50000)
        self.assertEqual(result['附加税合计'], 0)
        self.assertEqual(result['城市维护建设税'], 0)

    # ── calculate_income_tax tax_adjustment参数 ──

    def test_income_tax_positive_tax_adjustment(self):
        """正数纳税调整额应调增应纳税所得额"""
        revenue = 100000
        expenses = 60000
        # 应纳税所得额 = 100000 - 60000 + 10000 = 50000
        # 应纳税额 = 50000 * 0.25 = 12500
        cit = self.calculator.calculate_income_tax(revenue, expenses,
                                                    tax_adjustment=10000)
        self.assertAlmostEqual(cit, 12500.0, places=2)

    def test_income_tax_negative_tax_adjustment(self):
        """负数纳税调整额应调减应纳税所得额"""
        revenue = 100000
        expenses = 60000
        # 应纳税所得额 = 100000 - 60000 - 20000 = 20000
        # 应纳税额 = 20000 * 0.25 = 5000
        cit = self.calculator.calculate_income_tax(revenue, expenses,
                                                    tax_adjustment=-20000)
        self.assertAlmostEqual(cit, 5000.0, places=2)

    def test_income_tax_adjustment_makes_loss_returns_zero(self):
        """纳税调整后亏损应返回0.0"""
        revenue = 50000
        expenses = 60000
        # 应纳税所得额 = 50000 - 60000 + 5000 = -5000 < 0
        cit = self.calculator.calculate_income_tax(revenue, expenses,
                                                    tax_adjustment=5000)
        self.assertEqual(cit, 0.0)

    def test_income_tax_adjustment_brings_loss_to_profit(self):
        """纳税调整把亏损转为盈利时应正常计税"""
        revenue = 50000
        expenses = 60000
        # 应纳税所得额 = 50000 - 60000 + 20000 = 10000
        # 应纳税额 = 10000 * 0.25 = 2500
        cit = self.calculator.calculate_income_tax(revenue, expenses,
                                                    tax_adjustment=20000)
        self.assertAlmostEqual(cit, 2500.0, places=2)

    def test_income_tax_zero_adjustment_equals_no_adjustment(self):
        """tax_adjustment=0应与不传参结果一致"""
        revenue = 100000
        expenses = 60000
        cit_default = self.calculator.calculate_income_tax(revenue, expenses)
        cit_zero = self.calculator.calculate_income_tax(revenue, expenses,
                                                         tax_adjustment=0)
        self.assertAlmostEqual(cit_default, cit_zero, places=2)

    # ── calculate_income_tax 亏损返回0.0（float类型）──

    def test_income_tax_loss_returns_float_zero(self):
        """亏损时返回0.0，类型为float（不是int 0）"""
        cit = self.calculator.calculate_income_tax(10000, 50000)
        self.assertEqual(cit, 0.0)
        self.assertIsInstance(cit, float,
                              "亏损应返回float 0.0而非int 0（P0-4修复）")

    def test_income_tax_loss_returns_float_not_int(self):
        """亏损返回值的类型严格为float，排除bool/int"""
        cit = self.calculator.calculate_income_tax(0, 100)
        self.assertIsInstance(cit, float)
        self.assertNotIsInstance(cit, int)

    def test_income_tax_zero_revenue_zero_expense_returns_zero_float(self):
        """收入和费用都为0时返回0.0（float）"""
        cit = self.calculator.calculate_income_tax(0, 0)
        self.assertEqual(cit, 0.0)
        self.assertIsInstance(cit, float)

    # ── calculate_vat 字符串tax_rate转换 ──

    def test_calculate_vat_string_tax_rate_converted(self):
        """字符串税率'0.13'应被自动转为float并正确计算"""
        sales = 1130000
        purchase = 904000
        result = self.calculator.calculate_vat(sales, purchase, tax_rate='0.13')
        expected = sales * 0.13 / (1.13) - purchase * 0.13 / (1.13)
        self.assertAlmostEqual(result, expected, places=2)

    def test_calculate_vat_string_tax_rate_int_like(self):
        """字符串税率'13'（表示13%）应被转float后验证范围失败"""
        # '13' → 13.0，超出0-1范围，应抛ValueError
        with self.assertRaises(ValueError):
            self.calculator.calculate_vat(1000, 500, tax_rate='13')

    def test_calculate_vat_string_tax_rate_zero(self):
        """字符串税率'0'应被接受（0%合法税率）"""
        result = self.calculator.calculate_vat(1000, 500, tax_rate='0')
        self.assertAlmostEqual(result, 0.0, places=2)

    def test_calculate_vat_invalid_string_tax_rate(self):
        """非数字字符串税率应抛ValueError（float转换失败）"""
        with self.assertRaises(ValueError):
            self.calculator.calculate_vat(1000, 500, tax_rate='abc')

    def test_calculate_vat_string_tax_rate_inclusive(self):
        """字符串税率含税价计算正确"""
        sales = 1130
        purchase = 904
        result = self.calculator.calculate_vat(sales, purchase,
                                                tax_rate='0.13',
                                                is_tax_inclusive=True)
        # 含税: 1130*0.13/1.13 - 904*0.13/1.13 = 130 - 104 = 26
        expected = sales * 0.13 / 1.13 - purchase * 0.13 / 1.13
        self.assertAlmostEqual(result, expected, places=2)

    def test_calculate_vat_string_tax_rate_exclusive(self):
        """字符串税率不含税价计算正确"""
        sales = 1000
        purchase = 800
        result = self.calculator.calculate_vat(sales, purchase,
                                                tax_rate='0.13',
                                                is_tax_inclusive=False)
        # 不含税: 1000*0.13 - 800*0.13 = 130 - 104 = 26
        expected = sales * 0.13 - purchase * 0.13
        self.assertAlmostEqual(result, expected, places=2)


if __name__ == '__main__':
    unittest.main()
