# -*- coding: utf-8 -*-
"""
Excel数据清理工具单元测试
"""

import unittest
import tempfile
import os
from pathlib import Path
import openpyxl


class TestExcelCleaner(unittest.TestCase):
    """Excel清理工具测试类"""
    
    def setUp(self):
        """测试前准备"""
        self.temp_dir = tempfile.TemporaryDirectory()
        self.test_file = os.path.join(self.temp_dir.name, 'test_cleaner.xlsx')
        
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = '测试表'
        
        ws['A1'] = '数值'
        ws['B1'] = '公式'
        ws['C1'] = '文本'
        
        ws['A2'] = 100
        ws['A3'] = 200.5
        ws['A4'] = '300'   # 字符串数字（如科目编码），不应被清空
        
        ws['B2'] = '=A2*2'
        ws['B3'] = '=A3+A2'
        
        ws['C2'] = '测试文本'
        
        ws2 = wb.create_sheet('第二张表')
        ws2['A1'] = 500
        ws2['B1'] = '=A1*10'
        
        wb.save(self.test_file)
    
    def tearDown(self):
        """测试后清理"""
        self.temp_dir.cleanup()
    
    def test_is_numeric_value(self):
        """测试数值判断函数（仅限int/float类型，不含字符串数字）"""
        from excel_cleaner_v2 import is_numeric_value
        
        self.assertTrue(is_numeric_value(100))
        self.assertTrue(is_numeric_value(100.5))
        # 字符串数字不应被当作数值（避免清空科目编码等）
        self.assertFalse(is_numeric_value('100'))
        self.assertFalse(is_numeric_value('100.5'))
        self.assertFalse(is_numeric_value(None))
        self.assertFalse(is_numeric_value(''))
        self.assertFalse(is_numeric_value('测试'))
        self.assertFalse(is_numeric_value(True))   # bool不是数值
    
    def test_clean_excel_file_basic(self):
        """测试基本Excel文件清理（字符串数字保留，仅清空数值类型）"""
        from excel_cleaner_v2 import clean_excel_file
        
        # 使用dry_run=False实际执行清空操作
        result = clean_excel_file(self.test_file, dry_run=False)
        
        self.assertIsInstance(result, int)
        self.assertGreater(result, 0)
        
        wb = openpyxl.load_workbook(self.test_file, data_only=False)
        ws = wb['测试表']
        
        self.assertIsNone(ws['A2'].value)
        self.assertIsNone(ws['A3'].value)
        # A4='300'是字符串数字，应保留（避免误清空科目编码）
        self.assertEqual(ws['A4'].value, '300')
        
        self.assertEqual(ws['B2'].data_type, 'f')
        self.assertEqual(ws['B3'].data_type, 'f')
        
        self.assertEqual(ws['C2'].value, '测试文本')
        
        ws2 = wb['第二张表']
        self.assertIsNone(ws2['A1'].value)
        self.assertEqual(ws2['B1'].data_type, 'f')
        
        wb.close()


class TestExcelCleanerContentAndDryRun(unittest.TestCase):
    """新增测试：验证clean后文件内容正确性、dry_run不修改文件、原子保存"""

    def setUp(self):
        """创建更丰富的测试文件：含数值、公式、文本、多工作表、浮点数"""
        self.temp_dir = tempfile.TemporaryDirectory()
        self.test_file = os.path.join(self.temp_dir.name, 'test_content.xlsx')

        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = '底稿'

        # 数值类型
        ws['A1'] = 100
        ws['A2'] = 200.55
        ws['A3'] = 0
        ws['A4'] = -50.5
        # 字符串数字（科目编码，不应清空）
        ws['A5'] = '22210103'
        # 文本
        ws['B1'] = '项目名称'
        ws['B2'] = '销项税额'
        # 公式
        ws['C1'] = '=A1+A2'
        ws['C2'] = '=SUM(A1:A4)'
        # bool（不应被清空，不是数值数据）
        ws['D1'] = True

        # 第二张工作表
        ws2 = wb.create_sheet('汇总')
        ws2['A1'] = 1000
        ws2['A2'] = '文本'
        ws2['B1'] = '=A1*2'

        wb.save(self.test_file)
        wb.close()

        # 记录原始文件大小，用于dry_run验证
        self.original_size = os.path.getsize(self.test_file)

    def tearDown(self):
        """测试后清理"""
        self.temp_dir.cleanup()

    def test_clean_clears_all_numeric_cells(self):
        """clean后所有数值单元格应被清空（int/float，含0和负数）"""
        from excel_cleaner_v2 import clean_excel_file

        clean_excel_file(self.test_file, dry_run=False)

        wb = openpyxl.load_workbook(self.test_file, data_only=False)
        ws = wb['底稿']
        # int
        self.assertIsNone(ws['A1'].value)
        # float
        self.assertIsNone(ws['A2'].value)
        # 0是有效数值，应被清空
        self.assertIsNone(ws['A3'].value)
        # 负数也是数值，应被清空
        self.assertIsNone(ws['A4'].value)
        wb.close()

    def test_clean_preserves_string_numbers(self):
        """clean后字符串数字（如科目编码'22210103'）应保留"""
        from excel_cleaner_v2 import clean_excel_file

        clean_excel_file(self.test_file, dry_run=False)

        wb = openpyxl.load_workbook(self.test_file, data_only=False)
        ws = wb['底稿']
        self.assertEqual(ws['A5'].value, '22210103')
        wb.close()

    def test_clean_preserves_text(self):
        """clean后文本单元格应保留"""
        from excel_cleaner_v2 import clean_excel_file

        clean_excel_file(self.test_file, dry_run=False)

        wb = openpyxl.load_workbook(self.test_file, data_only=False)
        ws = wb['底稿']
        self.assertEqual(ws['B1'].value, '项目名称')
        self.assertEqual(ws['B2'].value, '销项税额')
        wb.close()

    def test_clean_preserves_formulas(self):
        """clean后公式单元格应保留（data_type='f'）"""
        from excel_cleaner_v2 import clean_excel_file

        clean_excel_file(self.test_file, dry_run=False)

        wb = openpyxl.load_workbook(self.test_file, data_only=False)
        ws = wb['底稿']
        self.assertEqual(ws['C1'].data_type, 'f')
        self.assertEqual(ws['C2'].data_type, 'f')
        wb.close()

    def test_clean_preserves_bool(self):
        """clean后bool单元格应保留（bool不是数值数据）"""
        from excel_cleaner_v2 import clean_excel_file

        clean_excel_file(self.test_file, dry_run=False)

        wb = openpyxl.load_workbook(self.test_file, data_only=False)
        ws = wb['底稿']
        # bool不被is_numeric_value视为数值，应保留
        self.assertEqual(ws['D1'].value, True)
        wb.close()

    def test_clean_processes_all_sheets(self):
        """clean应处理所有工作表"""
        from excel_cleaner_v2 import clean_excel_file

        clean_excel_file(self.test_file, dry_run=False)

        wb = openpyxl.load_workbook(self.test_file, data_only=False)
        ws2 = wb['汇总']
        # A1=1000是数值，应被清空
        self.assertIsNone(ws2['A1'].value)
        # A2='文本'应保留
        self.assertEqual(ws2['A2'].value, '文本')
        # B1是公式，应保留
        self.assertEqual(ws2['B1'].data_type, 'f')
        wb.close()

    def test_clean_returns_correct_count(self):
        """clean返回的清空数量应等于数值单元格总数"""
        from excel_cleaner_v2 import clean_excel_file

        # 底稿表: A1(100), A2(200.55), A3(0), A4(-50.5) = 4个数值
        # D1(True)是bool，不算数值
        # 汇总表: A1(1000) = 1个数值
        # 总计: 5个
        count = clean_excel_file(self.test_file, dry_run=False)
        self.assertEqual(count, 5)

    def test_dry_run_does_not_modify_file(self):
        """dry_run=True时文件不应被修改（数值保留）"""
        from excel_cleaner_v2 import clean_excel_file

        count = clean_excel_file(self.test_file, dry_run=True)

        # dry_run仍返回计数（报告会清空多少个）
        self.assertGreater(count, 0)

        # 验证文件内容未被修改
        wb = openpyxl.load_workbook(self.test_file, data_only=False)
        ws = wb['底稿']
        # 数值仍在
        self.assertEqual(ws['A1'].value, 100)
        self.assertEqual(ws['A2'].value, 200.55)
        self.assertEqual(ws['A3'].value, 0)
        self.assertEqual(ws['A4'].value, -50.5)
        wb.close()

    def test_dry_run_returns_same_count_as_actual(self):
        """dry_run返回的计数应与实际clean一致"""
        from excel_cleaner_v2 import clean_excel_file

        # 先dry_run
        dry_count = clean_excel_file(self.test_file, dry_run=True)
        # 再实际clean
        actual_count = clean_excel_file(self.test_file, dry_run=False)
        # 两次计数应相同
        self.assertEqual(dry_count, actual_count)

    def test_dry_run_preserves_file_usability(self):
        """dry_run后文件仍可正常打开和使用"""
        from excel_cleaner_v2 import clean_excel_file

        clean_excel_file(self.test_file, dry_run=True)

        # 验证文件可正常打开
        wb = openpyxl.load_workbook(self.test_file, data_only=False)
        ws = wb['底稿']
        self.assertIsNotNone(ws['A1'].value)
        wb.close()

    def test_atomic_save_file_intact(self):
        """原子保存后文件应完整可读（无损坏）"""
        from excel_cleaner_v2 import clean_excel_file

        clean_excel_file(self.test_file, dry_run=False)

        # 文件应存在且可正常加载
        self.assertTrue(os.path.exists(self.test_file))
        wb = openpyxl.load_workbook(self.test_file, data_only=False)
        self.assertIn('底稿', wb.sheetnames)
        self.assertIn('汇总', wb.sheetnames)
        wb.close()

    def test_clean_twice_idempotent_second_returns_zero(self):
        """对已clean的文件再次clean应返回0（无数值可清空）"""
        from excel_cleaner_v2 import clean_excel_file

        first_count = clean_excel_file(self.test_file, dry_run=False)
        self.assertGreater(first_count, 0)

        second_count = clean_excel_file(self.test_file, dry_run=False)
        self.assertEqual(second_count, 0,
                         "已清空的文件再次clean应返回0")

    def test_clean_nonexistent_file_raises(self):
        """清理不存在的文件应抛出FileNotFoundError"""
        from excel_cleaner_v2 import clean_excel_file

        with self.assertRaises(FileNotFoundError):
            clean_excel_file(os.path.join(self.temp_dir.name, 'no_exist.xlsx'),
                             dry_run=False)

    def test_clean_invalid_extension_raises(self):
        """非.xlsx文件应抛出ValueError"""
        from excel_cleaner_v2 import clean_excel_file

        bad_file = os.path.join(self.temp_dir.name, 'test.txt')
        with Path(bad_file).open('w') as f:
            f.write('not excel')
        with self.assertRaises(ValueError):
            clean_excel_file(bad_file, dry_run=False)


if __name__ == '__main__':
    unittest.main()
