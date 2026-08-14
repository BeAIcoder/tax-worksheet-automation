# -*- coding: utf-8 -*-
"""
数据回填工具单元测试
"""

import unittest
import tempfile
import os
from pathlib import Path
import openpyxl


class TestFillWorksheet(unittest.TestCase):
    """数据回填工具测试类"""
    
    def setUp(self):
        """测试前准备"""
        self.temp_dir = tempfile.TemporaryDirectory()
        
        self.source_file = os.path.join(self.temp_dir.name, 'source.xlsx')
        self.target_file = os.path.join(self.temp_dir.name, 'target.xlsx')
        
        wb_source = openpyxl.Workbook()
        ws_source = wb_source.active
        ws_source.title = '数据表'
        
        ws_source['A1'] = '项目'
        ws_source['B1'] = '金额'
        ws_source['A2'] = '收入'
        ws_source['B2'] = 10000
        ws_source['A3'] = '成本'
        ws_source['B3'] = 5000
        ws_source['A4'] = '利润'
        ws_source['B4'] = '=B2-B3'
        
        wb_source.save(self.source_file)
        
        wb_target = openpyxl.Workbook()
        ws_target = wb_target.active
        ws_target.title = '数据表'
        
        ws_target['A1'] = '项目'
        ws_target['B1'] = '金额'
        ws_target['A2'] = '收入'
        ws_target['B2'] = None
        ws_target['A3'] = '成本'
        ws_target['B3'] = None
        ws_target['A4'] = '利润'
        ws_target['B4'] = '=B2-B3'
        
        wb_target.save(self.target_file)
    
    def tearDown(self):
        """测试后清理"""
        self.temp_dir.cleanup()
    
    def test_is_number(self):
        """测试数字判断函数（仅限int/float类型，不含字符串数字和bool）"""
        from fill_tax_worksheet_v2 import is_number
        
        self.assertTrue(is_number(100))
        self.assertTrue(is_number(100.5))
        # 字符串数字不应被当作数值（避免科目编码被误覆盖）
        self.assertFalse(is_number('100'))
        self.assertFalse(is_number('100.5'))
        self.assertFalse(is_number(None))
        self.assertFalse(is_number(''))
        self.assertFalse(is_number('测试'))
        self.assertFalse(is_number(True))   # bool不是数值
        self.assertFalse(is_number(False))  # bool不是数值
    
    def test_copy_data_between_workbooks(self):
        """测试工作簿间数据复制"""
        from fill_tax_worksheet_v2 import copy_data_between_workbooks
        
        result = copy_data_between_workbooks(self.source_file, self.target_file)
        
        self.assertIsInstance(result, int)
        self.assertGreater(result, 0)
        
        wb = openpyxl.load_workbook(self.target_file, data_only=False)
        ws = wb['数据表']
        
        self.assertEqual(ws['B2'].value, 10000)
        self.assertEqual(ws['B3'].value, 5000)
        self.assertEqual(ws['B4'].data_type, 'f')
        
        wb.close()


if __name__ == '__main__':
    unittest.main()
