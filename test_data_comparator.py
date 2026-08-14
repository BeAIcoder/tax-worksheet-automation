# -*- coding: utf-8 -*-
"""
data_comparator 模块测试
"""
import unittest
import tempfile
import shutil
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).parent))

from data_comparator import DataComparator


class TestDataComparator(unittest.TestCase):

    def setUp(self):
        """创建临时目录和文件用于测试"""
        self.temp_dir = Path(tempfile.mkdtemp())
        self.base_path = self.temp_dir / "source"
        self.backup_path = self.base_path / "Backup"
        self.base_path.mkdir()
        self.backup_path.mkdir()

        # 创建测试文件
        (self.base_path / "file1.xlsx").write_text("content1")
        (self.base_path / "file2.xlsx").write_text("content2")
        (self.backup_path / "file1.xlsx").write_text("content1")  # 相同
        (self.backup_path / "file3.xlsx").write_text("content3")  # 已删除

        self.comparator = DataComparator(self.base_path)

    def tearDown(self):
        shutil.rmtree(self.temp_dir)

    def test_calculate_file_hash(self):
        """测试文件哈希计算"""
        file_path = self.base_path / "file1.xlsx"
        hash_value = self.comparator.calculate_file_hash(file_path)
        self.assertIsInstance(hash_value, str)
        self.assertEqual(len(hash_value), 64)  # SHA256

    def test_compare_files_by_hash(self):
        """测试文件哈希比对"""
        results = self.comparator.compare_files_by_hash()
        self.assertIsInstance(results, list)
        self.assertGreater(len(results), 0)

        # 检查状态
        statuses = {r["文件路径"]: r["源文件状态"] for r in results}
        self.assertEqual(statuses.get("file1.xlsx"), "相同")
        self.assertEqual(statuses.get("file2.xlsx"), "新增")
        self.assertEqual(statuses.get("file3.xlsx"), "已删除")

    def test_compare_excel_data(self):
        """测试Excel内容比对（用临时xlsx）"""
        import openpyxl
        # 创建两个不同的xlsx文件
        orig_path = self.base_path / "orig.xlsx"
        rev_path = self.base_path / "rev.xlsx"

        wb1 = openpyxl.Workbook()
        ws1 = wb1.active
        ws1.cell(1, 1, value=100)
        wb1.save(str(orig_path))

        wb2 = openpyxl.Workbook()
        ws2 = wb2.active
        ws2.cell(1, 1, value=200)
        wb2.save(str(rev_path))

        result = self.comparator.compare_excel_data(orig_path, rev_path)
        self.assertIn("工作表对比", result)
        self.assertIsInstance(result["工作表对比"], list)
        # R17修复：验证差异检测真正工作（原测试只检查键存在，不验证差异结果）
        self.assertGreater(len(result["工作表对比"]), 0, "应至少有一个工作表对比结果")
        sheet_cmp = result["工作表对比"][0]
        self.assertIn("数据差异", sheet_cmp)
        self.assertTrue(sheet_cmp["数据差异"], "100 vs 200应检测为有差异")

    def test_generate_comparison_report(self):
        """测试比对报告生成"""
        report = self.comparator.generate_comparison_report()
        self.assertIn("比对时间", report)
        self.assertIn("文件变更汇总", report)
        self.assertIn("文件详情", report)
        summary = report["文件变更汇总"]
        self.assertIn("总文件数", summary)

    def test_modified_xlsx_content_diff(self):
        """测试已修改xlsx文件的内容级比对"""
        import openpyxl
        # 创建原始和修改后的xlsx
        orig_path = self.base_path / "modified.xlsx"
        rev_path = self.backup_path / "modified.xlsx"

        wb1 = openpyxl.Workbook()
        ws1 = wb1.active
        ws1.cell(1, 1, value=100)
        wb1.save(str(rev_path))  # 备份中是原始值

        wb2 = openpyxl.Workbook()
        ws2 = wb2.active
        ws2.cell(1, 1, value=200)
        wb2.save(str(orig_path))  # 源目录中是修改后的值

        report = self.comparator.generate_comparison_report()
        # 确认有Excel内容差异
        self.assertIn("Excel内容差异", report)
        excel_diffs = report["Excel内容差异"]
        # 找到modified.xlsx的差异
        found = False
        for d in excel_diffs:
            if "modified.xlsx" in d.get("文件路径", ""):
                found = True
                break
        self.assertTrue(found, "已修改的xlsx文件应出现在Excel内容差异中")

    def test_backup_not_exists(self):
        """测试backup_path不存在时的防护"""
        # 删除backup目录
        shutil.rmtree(self.backup_path)
        comparator = DataComparator(self.base_path)
        results = comparator.compare_files_by_hash()
        # 不应崩溃，所有文件标记为新增
        for r in results:
            self.assertEqual(r["源文件状态"], "新增")


if __name__ == '__main__':
    unittest.main()
