# -*- coding: utf-8 -*-
"""
集成测试 - 完整工作流程测试
"""

import unittest
import tempfile
import os
import shutil
from pathlib import Path


class TestIntegration(unittest.TestCase):
    """集成测试类"""
    
    def setUp(self):
        """测试前准备"""
        self.temp_dir = tempfile.TemporaryDirectory()
        self.base_path = self.temp_dir.name

        # 使用 file_finder 自动发现税金底稿
        test_data_path = Path(__file__).parent.parent
        try:
            import sys
            sys.path.insert(0, str(Path(__file__).parent))
            from file_finder import discover_month_files
            discovered = discover_month_files(test_data_path)
            self.reference_file = discovered.get('税金底稿')
            if self.reference_file is None:
                self.reference_file = test_data_path / "税金底稿.xlsx"  # fallback
        except Exception:
            self.reference_file = test_data_path / "税金底稿.xlsx"  # fallback

        self.test_reference = os.path.join(self.base_path, "reference.xlsx")
        self.test_target = os.path.join(self.base_path, "target.xlsx")

        if self.reference_file and self.reference_file.exists():
            shutil.copy2(self.reference_file, self.test_reference)
            shutil.copy2(self.reference_file, self.test_target)
    
    def tearDown(self):
        """测试后清理"""
        self.temp_dir.cleanup()
    
    def test_complete_workflow(self):
        """测试完整工作流程"""
        from excel_cleaner_v2 import clean_excel_file
        from fill_tax_worksheet_v2 import copy_data_between_workbooks

        if not self.reference_file or not self.reference_file.exists():
            self.skipTest("参考税金底稿文件不存在")
        if not os.path.exists(self.test_reference) or not os.path.exists(self.test_target):
            self.skipTest("测试文件准备失败")
        
        cleaned_count = clean_excel_file(self.test_target)
        self.assertGreater(cleaned_count, 0, "清理应清空至少1个单元格")
        
        filled_count = copy_data_between_workbooks(self.test_reference, self.test_target)
        self.assertGreater(filled_count, 0, "回填应填充至少1个单元格")
        
        # 清理数和回填数不一定相等（清理清空所有数值，回填只复制源文件非公式数值）
        # 不再断言相等，仅验证两者都大于0
    
    def test_config_manager_integration(self):
        """测试配置管理集成"""
        from config_manager import ConfigManager
        
        config_path = os.path.join(self.base_path, "test_config.json")
        
        test_config = {
            "tax_rates": {
                "city_maintenance": 0.07,
                "education": 0.03
            }
        }
        
        import json
        with Path(config_path).open('w', encoding='utf-8') as f:
            json.dump(test_config, f)
        
        config = ConfigManager(config_path)
        
        self.assertEqual(config.get_tax_rate('city_maintenance'), 0.07)
        self.assertEqual(config.get_tax_rate('education'), 0.03)


if __name__ == '__main__':
    unittest.main()
