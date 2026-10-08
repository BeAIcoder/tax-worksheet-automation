#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
file_finder 模块测试
测试4类文件发现函数对01-08月目录的正确性
"""

import os
import unittest
from pathlib import Path

# 测试数据根目录（优先 TAX_TEST_DATA_ROOT，其次 TAX_DATA_ROOT，最后默认推导）
_env_root = (os.environ.get('TAX_TEST_DATA_ROOT', '') or os.environ.get('TAX_DATA_ROOT', '')).strip()
BASE_DIR = Path(_env_root) if _env_root else Path(__file__).parent.parent.parent  # 2026年/
TOOLS_DIR = Path(__file__).parent

# 跳过条件：月度数据目录(01)不存在则跳过（无数据环境优雅跳过而非失败）
SKIP_REASON = f"测试数据目录不存在: {BASE_DIR}（可用 TAX_TEST_DATA_ROOT 指定）"


class TestFileFinder(unittest.TestCase):

    def setUp(self):
        if not (BASE_DIR / '01').exists():
            self.skipTest(SKIP_REASON)
        from file_finder import discover_month_files
        self.discover = discover_month_files

    def test_find_balance_sheet_01(self):
        """01月应找到余额表"""
        result = self.discover(BASE_DIR / '01')
        self.assertIsNotNone(result['余额表'], "01月余额表未找到")
        self.assertIn('余额表', result['余额表'].name)

    def test_find_tax_auxiliary_01(self):
        """01月应找到应交税费辅助余额表"""
        result = self.discover(BASE_DIR / '01')
        self.assertIsNotNone(result['应交税费'], "01月应交税费文件未找到")

    def test_find_tax_worksheet_01(self):
        """01月应找到税金底稿"""
        result = self.discover(BASE_DIR / '01')
        self.assertIsNotNone(result['税金底稿'], "01月税金底稿未找到")
        self.assertIn('税金底稿', result['税金底稿'].name)

    def test_find_cleared_worksheet_01(self):
        """01月应找到已清空底稿（若存在；该文件由--clean步骤生成，无则跳过）"""
        result = self.discover(BASE_DIR / '01')
        # 已清空底稿是运行时生成的文件，不是原始数据文件
        # 如果未运行过清理步骤，该文件不存在，应跳过而非失败
        if result['已清空底稿'] is None:
            self.skipTest("01月已清空底稿未生成（需先运行 --clean 步骤）")
        self.assertIsNotNone(result['已清空底稿'])

    def test_find_financial_reports_04(self):
        """04月应找到财务报表(Q1季度)"""
        result = self.discover(BASE_DIR / '04')
        self.assertGreaterEqual(len(result['财务报表']), 3, "04月财务报表不足3个")

    def test_find_invoice_06(self):
        """06月应找到抵扣勾选发票"""
        result = self.discover(BASE_DIR / '06')
        self.assertIsNotNone(result['发票'], "06月发票文件未找到")

    def test_month_03_missing_data(self):
        """03月数据缺失（已知问题，不应崩溃且返回正确结构）"""
        result = self.discover(BASE_DIR / '03')
        # R17修复：原测试只断言isinstance(dict)，即使全None也通过
        self.assertIsInstance(result, dict)
        # 验证返回的dict包含全部预期键
        for key in ['余额表', '应交税费', '发票', '税金底稿', '财务报表']:
            self.assertIn(key, result, f"返回dict应包含键'{key}'")

    def test_month_08_balance_sheet(self):
        """08月应找到全科目余额表"""
        result = self.discover(BASE_DIR / '08')
        self.assertIsNotNone(result['余额表'], "08月余额表未找到")

    def test_excludes_backup_dir(self):
        """file_finder 应排除Backup目录"""
        result = self.discover(BASE_DIR / '01')
        # 验证返回的文件不在Backup目录中
        for key, val in result.items():
            if val is None or isinstance(val, list):
                continue
            self.assertNotIn('Backup', str(val), f"{key} 文件在Backup目录中")


if __name__ == '__main__':
    unittest.main()
