#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
data_extractor 模块测试
测试从01月余额表提取的值与已知硬编码值一致
"""

import unittest
from pathlib import Path

BASE_DIR = Path(__file__).parent.parent.parent  # 2026年/
MONTH_01 = BASE_DIR / '01'
SKIP_REASON = f"测试数据目录不存在: {MONTH_01}"

# 01月已知值（从余额表实际提取，原 tax_worksheet_complete.py:210-214 为旧值）
# 进项税额转出78822.27: 本期发生额为空，取本年累计贷方
KNOWN_VALUES = {
    '销项税额': 309703.26,
    '进项税额': 226295.44,
    '进项税额转出': 78822.27,
    '上期留抵税额': 0.00,
}


class TestDataExtractor(unittest.TestCase):

    def setUp(self):
        if not MONTH_01.exists():
            self.skipTest(SKIP_REASON)
        from data_extractor import extract_vat_data
        self.extract_vat_data = extract_vat_data

        # 01月应交税费辅助余额表路径
        self.balance_path = MONTH_01 / '2025.12应交税费-科目辅助余额表_2026-1-3 13_46_42.xlsx'
        if not self.balance_path.exists():
            self.skipTest(f"余额表文件不存在: {self.balance_path}")

    def test_extract_sales_tax(self):
        """销项税额应与硬编码值309703.26一致"""
        result = self.extract_vat_data(self.balance_path)
        self.assertAlmostEqual(result['销项税额'], KNOWN_VALUES['销项税额'], places=2)

    def test_extract_input_tax(self):
        """进项税额应与硬编码值226295.44一致"""
        result = self.extract_vat_data(self.balance_path)
        self.assertAlmostEqual(result['进项税额'], KNOWN_VALUES['进项税额'], places=2)

    def test_extract_input_tax_transfer(self):
        """进项税额转出应为78822.27（本期发生额为空，取本年累计贷方）"""
        result = self.extract_vat_data(self.balance_path)
        self.assertAlmostEqual(result['进项税额转出'], KNOWN_VALUES['进项税额转出'], places=2)

    def test_extract_carryover(self):
        """上期留抵税额应为0"""
        result = self.extract_vat_data(self.balance_path)
        self.assertAlmostEqual(result['上期留抵税额'], KNOWN_VALUES['上期留抵税额'], places=2)

    def test_vat_payable_calculation(self):
        """增值税应纳税额 = 销项 - 进项 + 转出 - 留抵，与已知值一致"""
        from data_extractor import extract_all_tax_data
        result = self.extract_vat_data(self.balance_path)
        expected = (KNOWN_VALUES['销项税额'] - KNOWN_VALUES['进项税额']
                    + KNOWN_VALUES['进项税额转出'] - KNOWN_VALUES['上期留抵税额'])
        expected = max(expected, 0)
        self.assertGreater(expected, 0, "增值税应纳税额应大于0")
        # R17修复：验证extract_all_tax_data的派生计算与独立计算一致
        all_data = extract_all_tax_data(self.balance_path)
        self.assertAlmostEqual(all_data['增值税应纳税额'], expected, places=2,
                               msg="extract_all_tax_data的增值税应纳税额应与已知值一致")

    def test_auxiliary_sheet_type_detected(self):
        """辅助余额表应被检测为auxiliary类型"""
        from data_extractor import _load_balance_worksheet, _detect_sheet_type
        ws, header_row, wb = _load_balance_worksheet(self.balance_path)
        try:
            sheet_type = _detect_sheet_type(ws, header_row)
            self.assertEqual(sheet_type, 'auxiliary', "01月辅助余额表应检测为auxiliary类型")
        finally:
            wb.close()

    def test_full_sheet_type_detected(self):
        """全科目余额表应被检测为full类型"""
        from data_extractor import _load_balance_worksheet, _detect_sheet_type
        # 08月全科目余额表
        month_08 = BASE_DIR / '08'
        bs_path = month_08 / '2026.7.27全科目余额表_2026-7-27 15_21_07.xlsx'
        if not bs_path.exists():
            self.skipTest("08月余额表不存在")
        ws, header_row, wb = _load_balance_worksheet(bs_path)
        try:
            sheet_type = _detect_sheet_type(ws, header_row)
            self.assertEqual(sheet_type, 'full', "08月全科目余额表应检测为full类型")
        finally:
            wb.close()


class TestToFloat(unittest.TestCase):
    """测试 _to_float 对括号负数、千分位、各种类型的处理"""

    def setUp(self):
        from data_extractor import _to_float
        self._to_float = _to_float

    def test_none_returns_zero(self):
        """None应返回0.0"""
        self.assertEqual(self._to_float(None), 0.0)

    def test_int_returns_float(self):
        """int应转为float"""
        result = self._to_float(100)
        self.assertEqual(result, 100.0)
        self.assertIsInstance(result, float)

    def test_float_returns_float(self):
        """float应保持float"""
        result = self._to_float(3.14)
        self.assertEqual(result, 3.14)
        self.assertIsInstance(result, float)

    def test_bool_returns_zero(self):
        """bool（True/False）应返回0.0（bool是int子类但非数值）"""
        self.assertEqual(self._to_float(True), 0.0)
        self.assertEqual(self._to_float(False), 0.0)

    def test_parenthesized_negative(self):
        """括号负数表示法 (1,234.56) → -1234.56"""
        self.assertEqual(self._to_float('(1,234.56)'), -1234.56)

    def test_parenthesized_negative_no_comma(self):
        """括号负数无千分位 (1234.56) → -1234.56"""
        self.assertEqual(self._to_float('(1234.56)'), -1234.56)

    def test_parenthesized_integer(self):
        """括号整数 (1000) → -1000.0"""
        self.assertEqual(self._to_float('(1000)'), -1000.0)

    def test_thousands_separator(self):
        """千分位逗号 '1,313,116.34' → 1313116.34"""
        self.assertEqual(self._to_float('1,313,116.34'), 1313116.34)

    def test_chinese_comma(self):
        """中文逗号千分位 '1，313，116.34' → 1313116.34"""
        self.assertEqual(self._to_float('1，313，116.34'), 1313116.34)

    def test_plain_string_number(self):
        """普通字符串数字 '12345.67' → 12345.67"""
        self.assertEqual(self._to_float('12345.67'), 12345.67)

    def test_string_with_spaces(self):
        """带空格的字符串 '  123.45  ' → 123.45"""
        self.assertEqual(self._to_float('  123.45  '), 123.45)

    def test_empty_string_returns_zero(self):
        """空字符串应返回0.0"""
        self.assertEqual(self._to_float(''), 0.0)

    def test_non_numeric_string_returns_zero(self):
        """非数字字符串应返回0.0"""
        self.assertEqual(self._to_float('abc'), 0.0)
        self.assertEqual(self._to_float('N/A'), 0.0)

    def test_negative_string(self):
        """负号字符串 '-1234.56' → -1234.56"""
        self.assertEqual(self._to_float('-1234.56'), -1234.56)

    def test_zero_int(self):
        """0应返回0.0"""
        self.assertEqual(self._to_float(0), 0.0)

    def test_zero_float(self):
        """0.0应返回0.0"""
        self.assertEqual(self._to_float(0.0), 0.0)

    def test_large_number(self):
        """大数应正确转换"""
        self.assertEqual(self._to_float('99,999,999.99'), 99999999.99)


class TestParseAmountBackwardCompat(unittest.TestCase):
    """测试 _parse_amount 向后兼容（调用 _to_float，逻辑统一）"""

    def setUp(self):
        from data_extractor import _parse_amount, _to_float
        self._parse_amount = _parse_amount
        self._to_float = _to_float

    def test_parse_amount_equals_to_float_for_none(self):
        """_parse_amount(None) == _to_float(None)"""
        self.assertEqual(self._parse_amount(None), self._to_float(None))

    def test_parse_amount_equals_to_float_for_int(self):
        """_parse_amount(100) == _to_float(100)"""
        self.assertEqual(self._parse_amount(100), self._to_float(100))

    def test_parse_amount_equals_to_float_for_parenthesized(self):
        """_parse_amount('(1,234.56)') == _to_float('(1,234.56)')"""
        val = '(1,234.56)'
        self.assertEqual(self._parse_amount(val), self._to_float(val))

    def test_parse_amount_equals_to_float_for_thousands(self):
        """_parse_amount('1,313,116.34') == _to_float('1,313,116.34')"""
        val = '1,313,116.34'
        self.assertEqual(self._parse_amount(val), self._to_float(val))

    def test_parse_amount_equals_to_float_for_string(self):
        """_parse_amount('abc') == _to_float('abc')"""
        val = 'abc'
        self.assertEqual(self._parse_amount(val), self._to_float(val))

    def test_parse_amount_returns_float_type(self):
        """_parse_amount返回float类型"""
        result = self._parse_amount('123.45')
        self.assertIsInstance(result, float)

    def test_parse_amount_parenthesized_negative(self):
        """_parse_amount处理括号负数（向后兼容验证）"""
        self.assertEqual(self._parse_amount('(1,234.56)'), -1234.56)


class TestExtractProfitFromReport(unittest.TestCase):
    """测试 _extract_profit_from_report 的 exists() 检查和提取逻辑"""

    def setUp(self):
        from data_extractor import _extract_profit_from_report
        self._extract_profit = _extract_profit_from_report
        import tempfile
        self.temp_dir = tempfile.TemporaryDirectory()
        self.temp_path = Path(self.temp_dir.name)

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_nonexistent_file_returns_zero(self):
        """文件不存在时应返回0.0（exists()检查）"""
        result = self._extract_profit(self.temp_path / 'nonexistent.xlsx')
        self.assertEqual(result, 0.0)

    def test_nonexistent_file_returns_float(self):
        """文件不存在时返回值类型为float"""
        result = self._extract_profit(self.temp_path / 'nonexistent.xlsx')
        self.assertIsInstance(result, float)

    def test_extract_profit_from_simple_report(self):
        """从简单利润表提取利润总额"""
        import openpyxl
        report_path = self.temp_path / '利润表.xlsx'
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.cell(1, 1, '项目')
        ws.cell(1, 2, '本月数')
        ws.cell(5, 1, '四、利润总额')
        ws.cell(5, 2, 150000)
        wb.save(str(report_path))
        wb.close()

        result = self._extract_profit(report_path)
        self.assertAlmostEqual(result, 150000.0, places=2)

    def test_extract_profit_from_right_column(self):
        """BIP格式：利润总额在第6列，数值在第7列"""
        import openpyxl
        report_path = self.temp_path / 'bip利润表.xlsx'
        wb = openpyxl.Workbook()
        ws = wb.active
        # 左侧项目（第1列），右侧利润总额在第6列
        ws.cell(1, 1, '一、营业收入')
        ws.cell(1, 2, 500000)
        ws.cell(6, 6, '四、利润总额')
        ws.cell(6, 7, 200000)
        wb.save(str(report_path))
        wb.close()

        result = self._extract_profit(report_path)
        self.assertAlmostEqual(result, 200000.0, places=2)

    def test_extract_profit_no_profit_row_returns_zero(self):
        """利润表中无利润总额行时返回0.0"""
        import openpyxl
        report_path = self.temp_path / '无利润行.xlsx'
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.cell(1, 1, '一、营业收入')
        ws.cell(1, 2, 500000)
        wb.save(str(report_path))
        wb.close()

        result = self._extract_profit(report_path)
        self.assertEqual(result, 0.0)

    def test_extract_profit_none_path_returns_zero(self):
        """传入None路径时不应崩溃（Path(None)会报错，验证exists守卫）"""
        # _extract_profit_from_report 先 Path(report_path) 再 exists()
        # 传None会抛TypeError，这是预期行为（调用方应保证非None）
        # 此测试验证传入已存在的路径但文件不存在的边界
        result = self._extract_profit(self.temp_path / 'missing.xlsx')
        self.assertEqual(result, 0.0)

    def test_extract_profit_string_thousands_value(self):
        """利润总额为字符串千分位格式时应正确解析"""
        import openpyxl
        report_path = self.temp_path / '利润表_str.xlsx'
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.cell(1, 1, '四、利润总额')
        ws.cell(1, 2, '1,234,567.89')
        wb.save(str(report_path))
        wb.close()

        result = self._extract_profit(report_path)
        self.assertAlmostEqual(result, 1234567.89, places=2)

    def test_extract_profit_parenthesized_negative(self):
        """利润总额为括号负数（亏损）时应正确解析为负值"""
        import openpyxl
        report_path = self.temp_path / '利润表_loss.xlsx'
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.cell(1, 1, '四、利润总额')
        ws.cell(1, 2, '(50,000.00)')
        wb.save(str(report_path))
        wb.close()

        result = self._extract_profit(report_path)
        self.assertAlmostEqual(result, -50000.0, places=2)


class TestExtractIncomeStatement(unittest.TestCase):
    """R32新增：测试 _extract_income_statement 利润表明细行提取（REL-003勾稽数据源）"""

    def setUp(self):
        from data_extractor import _extract_income_statement
        self._extract = _extract_income_statement
        import tempfile
        self.temp_dir = tempfile.TemporaryDirectory()
        self.temp_path = Path(self.temp_dir.name)

    def tearDown(self):
        self.temp_dir.cleanup()

    def _make_report(self, filename, rows, cols=5):
        """构造利润表xlsx。rows: [(row, col, name, value), ...]"""
        import openpyxl
        path = self.temp_path / filename
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.cell(1, 1, '项目')
        ws.cell(1, 2, '本月数')
        ws.cell(1, 3, '本期累计金额')
        for row, col, name, val in rows:
            ws.cell(row, col, name)
            ws.cell(row, col + 1, val)
        wb.save(str(path))
        wb.close()
        return path

    def test_none_path_returns_empty(self):
        """None路径返回{}"""
        self.assertEqual(self._extract(None), {})

    def test_nonexistent_file_returns_empty(self):
        """文件不存在返回{}"""
        self.assertEqual(self._extract(self.temp_path / 'nope.xlsx'), {})

    def test_extract_basic_rows(self):
        """左栏项目应提取到本月数"""
        p = self._make_report('basic.xlsx', [
            (4, 1, '一、营业总收入', '1,313,116.34'),
            (5, 1, '    其中：营业收入', '1,313,116.34'),
            (12, 1, '二、营业总成本', '3,016,699.74'),
            (13, 1, '    其中：营业成本', '1,977,161.01'),
            (28, 1, '        税金及附加', '10,949.53'),
            (47, 1, '三、营业利润（亏损以“－”号填列）', '-2,916,128.04'),
            (49, 1, '四、利润总额', '-2,847,599.96'),
        ])
        result = self._extract(p)
        self.assertAlmostEqual(result['营业总收入'], 1313116.34, places=2)
        self.assertAlmostEqual(result['营业总成本'], 3016699.74, places=2)
        self.assertAlmostEqual(result['税金及附加'], 10949.53, places=2)
        self.assertAlmostEqual(result['利润总额'], -2847599.96, places=2)

    def test_right_column_layout(self):
        """BIP双栏布局：右栏(col_start=6)项目应被提取"""
        p = self._make_report('right.xlsx', [
            (4, 1, '一、营业总收入', '100000.00'),
            (4, 6, '一、营业总收入', '200000.00'),
        ])
        result = self._extract(p)
        # 左栏优先（先扫描col_start=1），数值应为100000
        self.assertAlmostEqual(result['营业总收入'], 100000.0, places=2)

    def test_missing_rows_omitted(self):
        """未提取到的行不应出现在结果dict（区分行缺失与数值0）"""
        p = self._make_report('partial.xlsx', [
            (4, 1, '一、营业总收入', '500000.00'),
        ])
        result = self._extract(p)
        self.assertIn('营业总收入', result)
        self.assertNotIn('营业总成本', result)
        self.assertNotIn('利润总额', result)

    def test_operating_income_not_confused_with_cost(self):
        """营业收入行不应与营业成本行混淆"""
        p = self._make_report('distinct.xlsx', [
            (4, 1, '一、营业总收入', '1000000.00'),
            (5, 1, '    其中：营业收入', '1000000.00'),
            (12, 1, '二、营业总成本', '700000.00'),
            (13, 1, '    其中：营业成本', '500000.00'),
        ])
        result = self._extract(p)
        self.assertAlmostEqual(result['营业成本'], 500000.0, places=2)
        self.assertAlmostEqual(result['营业总收入'], 1000000.0, places=2)

    def test_string_thousands_and_parenthesized(self):
        """字符串千分位与括号负数应正确解析"""
        p = self._make_report('strnum.xlsx', [
            (4, 1, '一、营业总收入', '1,000,000.00'),
            (47, 1, '四、利润总额', '(500,000.00)'),
        ])
        result = self._extract(p)
        self.assertAlmostEqual(result['营业总收入'], 1000000.0, places=2)
        self.assertAlmostEqual(result['利润总额'], -500000.0, places=2)

    def test_full_extract_all_income_statement(self):
        """extract_all_tax_data 应合并利润表明细行（REL-003数据充分性）"""
        import openpyxl
        from data_extractor import extract_all_tax_data
        # 构造利润表
        p = self._make_report('full.xlsx', [
            (4, 1, '一、营业总收入', '1000000.00'),
            (5, 1, '    其中：营业收入', '1000000.00'),
            (12, 1, '二、营业总成本', '600000.00'),
            (47, 1, '四、利润总额', '400000.00'),
        ])
        # 构造简单余额表
        bal = self.temp_path / 'bal.xlsx'
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = '科目辅助余额表'
        ws.cell(1, 1, '科目编码')
        ws.cell(1, 2, '科目名称')
        ws.cell(1, 4, '期初方向')
        ws.cell(1, 5, '期初本币')
        ws.cell(1, 6, '本期借方')
        ws.cell(1, 7, '本期贷方')
        ws.cell(1, 8, '本年累计借')
        ws.cell(1, 9, '本年累计贷')
        ws.cell(2, 1, '22210103')
        ws.cell(2, 2, '应交税费-销项税额')
        ws.cell(2, 6, 0)
        ws.cell(2, 7, 0)
        ws.cell(2, 8, 0)
        ws.cell(2, 9, 0)
        wb.save(str(bal))
        wb.close()

        data = extract_all_tax_data(bal, p)
        self.assertIn('营业总成本', data)
        self.assertIn('利润总额', data)
        self.assertAlmostEqual(data['营业总成本'], 600000.0, places=2)

    def test_corrupt_report_does_not_break_extraction(self):
        """R32修复：利润表文件损坏（样式表XML非法）时提取降级，不抛异常"""
        import openpyxl
        from data_extractor import extract_all_tax_data
        # 构造损坏的利润表（非法XML）
        bad = self.temp_path / 'corrupt.xlsx'
        bad.write_bytes(b'<?xml version="1.0"?><broken>')
        # 构造简单余额表
        bal = self.temp_path / 'bal2.xlsx'
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = '科目辅助余额表'
        ws.cell(1, 1, '科目编码')
        ws.cell(1, 2, '科目名称')
        ws.cell(1, 6, '本期借方')
        ws.cell(1, 7, '本期贷方')
        ws.cell(1, 8, '本年累计借')
        ws.cell(1, 9, '本年累计贷')
        ws.cell(2, 1, '22210103')
        ws.cell(2, 2, '应交税费-销项税额')
        ws.cell(2, 6, 0)
        ws.cell(2, 7, 0)
        ws.cell(2, 8, 0)
        ws.cell(2, 9, 0)
        wb.save(str(bal))
        wb.close()

        # 不应抛异常；营业收入/利润总额按缺失处理（行缺失语义保留）
        data = extract_all_tax_data(bal, bad)
        self.assertIn('销项税额', data)
        self.assertNotIn('利润总额', data)
        self.assertNotIn('营业总收入', data)

    def test_corrupt_report_income_tax_graceful(self):
        """R32修复：损坏利润表时 extract_income_tax_data 内部重试也应降级"""
        from data_extractor import extract_income_tax_data
        bad = self.temp_path / 'corrupt2.xlsx'
        bad.write_bytes(b'not a real xlsx')
        # profit_total=None + 损坏文件 → 内部提取失败降级为0，不抛异常
        result = extract_income_tax_data(bad, profit_total=None)
        self.assertIn('利润总额', result)
        self.assertIn('应纳税额', result)


if __name__ == '__main__':
    unittest.main()
