#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
端到端工作流测试
测试 discover→extract→calculate→validate 全链路
"""

import unittest
from pathlib import Path

BASE_DIR = Path(__file__).parent.parent.parent  # 2026年/
MONTH_01 = BASE_DIR / '01'
SKIP_REASON = f"测试数据目录不存在: {MONTH_01}"


class TestFullWorkflow(unittest.TestCase):

    def setUp(self):
        if not MONTH_01.exists():
            self.skipTest(SKIP_REASON)

    def test_discover_and_extract_01(self):
        """端到端：01月文件发现→数据提取→计算"""
        from file_finder import discover_month_files
        from data_extractor import extract_all_tax_data

        # 步骤1: 文件发现
        files = discover_month_files(MONTH_01)
        self.assertIsNotNone(files['应交税费'], "余额表未找到")
        self.assertIsNotNone(files['税金底稿'], "税金底稿未找到")

        # 步骤2: 数据提取
        balance_path = files['应交税费']
        # 查找利润表
        report_path = None
        for r in files.get('财务报表', []):
            if 'M02' in r.name or '利润表' in r.name:
                report_path = r
                break

        tax_data = extract_all_tax_data(balance_path, report_path)

        # 步骤3: 验证计算结果
        self.assertGreater(tax_data['销项税额'], 0, "销项税额应大于0")
        self.assertGreater(tax_data['进项税额'], 0, "进项税额应大于0")
        self.assertGreater(tax_data['增值税应纳税额'], 0, "增值税应纳税额应大于0")
        self.assertGreater(tax_data['附加税合计'], 0, "附加税合计应大于0")

        # 增值税应纳税额 = 销项 - 进项 + 进项转出 - 留抵
        expected_vat = (tax_data['销项税额'] - tax_data['进项税额']
                        + tax_data.get('进项税额转出', 0)
                        - tax_data.get('上期留抵税额', 0))
        expected_vat = max(expected_vat, 0)
        self.assertAlmostEqual(tax_data['增值税应纳税额'], expected_vat, places=2)

        # 附加税 = 增值税 × (7%+3%+2%) = 增值税 × 0.12
        expected_add = tax_data['增值税应纳税额'] * 0.12
        self.assertAlmostEqual(tax_data['附加税合计'], expected_add, places=2)

    def test_workflow_08_month(self):
        """端到端：08月文件发现→数据提取（验证泛用性）"""
        month_08 = BASE_DIR / '08'
        if not month_08.exists():
            self.skipTest("08月目录不存在")

        from file_finder import discover_month_files
        from data_extractor import extract_vat_data

        files = discover_month_files(month_08)
        self.assertIsNotNone(files['余额表'], "08月余额表未找到")

        # 08月用全科目余额表提取
        result = extract_vat_data(files['余额表'])
        self.assertGreater(result['销项税额'], 0, "08月销项税额应大于0")
        self.assertGreater(result['进项税额'], 0, "08月进项税额应大于0")

    def test_no_hardcoded_data(self):
        """验证 data_extractor 不含硬编码业务数据"""
        import data_extractor
        import inspect
        # 只检查函数定义体，不检查测试用例引用
        source = inspect.getsource(data_extractor)
        # 检查不应直接赋值硬编码业务数值（排除测试注释中的值）
        # 检查是否存在 = 309703.26 或 = 226295.44 这样的硬编码赋值
        self.assertNotIn('= 309703.26', source, "data_extractor 不应硬编码销项税额")
        self.assertNotIn('= 226295.44', source, "data_extractor 不应硬编码进项税额")
        self.assertNotIn('= 1313116.34', source, "data_extractor 不应硬编码营业收入")

    def test_auto_detect_period_from_filename(self):
        """测试从文件名推断征期——R17修复：断言具体值而非NotNone"""
        from main import auto_detect_period
        # 08月目录 → 7月属期
        month_dir = BASE_DIR / '08'
        if month_dir.exists():
            year, month = auto_detect_period(month_dir)
            self.assertIsNotNone(year, "年份不应为None")
            self.assertIsNotNone(month, "月份不应为None")
            # R17增强：断言具体值（08月→2026年7月属期）
            self.assertEqual(month, 7, "08月目录应对应7月属期")
            self.assertEqual(year, 2026, "2026年/08目录应推断年份2026")

    def test_auto_detect_period_12_month(self):
        """测试12月目录→11月属期的年份推断"""
        from main import auto_detect_period
        # 01月目录 → 12月属期
        month_dir = BASE_DIR / '01'
        if month_dir.exists():
            year, month = auto_detect_period(month_dir)
            if year and month:
                self.assertEqual(month, 12, "01月目录应对应12月属期")
                # 01月目录的12月属期应为上一年（P1-7/P2-3增强断言）
                # 路径含"2026年"，01月→12月属期→年份-1=2025
                self.assertEqual(year, 2025, f"01月目录的12月属期年份应为2025，实际{year}")


if __name__ == '__main__':
    unittest.main()
