# -*- coding: utf-8 -*-
"""
配置管理模块单元测试
"""

import unittest
import os
import tempfile
import json
from pathlib import Path
from config_manager import ConfigManager, get_config_manager


class TestConfigManager(unittest.TestCase):
    """配置管理器测试类"""
    
    def setUp(self):
        """测试前准备"""
        self.test_config = {
            "tax_rates": {
                "city_maintenance": 0.07,
                "education": 0.03,
                "local_education": 0.02
            },
            "file_paths": {
                "reference_file": "test_reference.xlsx",
                "target_file": "test_target.xlsx"
            },
            "validation": {
                "tolerance": 0.01,
                "vat_rate_min": 0.05,
                "vat_rate_max": 0.15
            }
        }
        
        self.temp_dir = tempfile.TemporaryDirectory()
        self.config_path = os.path.join(self.temp_dir.name, 'test_config.json')
        
        with Path(self.config_path).open('w', encoding='utf-8') as f:
            json.dump(self.test_config, f)
    
    def tearDown(self):
        """测试后清理"""
        self.temp_dir.cleanup()
    
    def test_load_config(self):
        """测试加载配置文件"""
        config = ConfigManager(self.config_path)
        self.assertIsNotNone(config.config)
        self.assertEqual(config.get('tax_rates.city_maintenance'), 0.07)
    
    def test_get_config_value(self):
        """测试获取配置值"""
        config = ConfigManager(self.config_path)
        
        self.assertEqual(config.get('tax_rates.education'), 0.03)
        self.assertEqual(config.get('file_paths.reference_file'), 'test_reference.xlsx')
        self.assertEqual(config.get('validation.tolerance'), 0.01)
        self.assertIsNone(config.get('nonexistent.key'))
        self.assertEqual(config.get('nonexistent.key', 'default'), 'default')
    
    def test_get_tax_rate(self):
        """测试获取税率"""
        config = ConfigManager(self.config_path)
        
        self.assertEqual(config.get_tax_rate('city_maintenance'), 0.07)
        self.assertEqual(config.get_tax_rate('education'), 0.03)
        # 未配置的税率返回-1.0（区分合法0%税率和未配置）
        self.assertEqual(config.get_tax_rate('nonexistent'), -1.0)
    
    def test_get_validation_config(self):
        """测试获取验证配置"""
        config = ConfigManager(self.config_path)
        
        validation_config = config.get_validation_config()
        self.assertEqual(validation_config['tolerance'], 0.01)
        self.assertEqual(validation_config['vat_rate_min'], 0.05)
        self.assertEqual(validation_config['vat_rate_max'], 0.15)
    
    def test_is_safe_path(self):
        """测试路径安全验证"""
        config = ConfigManager(self.config_path)
        
        base_path = self.temp_dir.name
        safe_path = os.path.join(base_path, 'safe', 'file.txt')
        unsafe_path = os.path.join(base_path, '..', 'outside.txt')
        
        self.assertTrue(config.is_safe_path(base_path, safe_path))
        self.assertFalse(config.is_safe_path(base_path, unsafe_path))
    
    def test_check_file_access(self):
        """测试文件访问权限检查"""
        config = ConfigManager(self.config_path)
        
        self.assertTrue(config.check_file_access(self.config_path, 'r'))
    
    def test_validate_file(self):
        """测试文件验证"""
        config = ConfigManager(self.config_path)
        
        self.assertTrue(config.validate_file(self.config_path, allowed_extensions=['.json'], max_size_mb=1))
        self.assertFalse(config.validate_file(self.config_path, allowed_extensions=['.txt']))
    
    def test_global_config_manager(self):
        """测试全局配置管理器"""
        import config_manager
        # 保存原始状态，测试后恢复（避免状态泄漏到其他测试）
        original = config_manager._config_manager
        try:
            config_manager._config_manager = None

            config1 = get_config_manager(self.config_path)
            config2 = get_config_manager(self.config_path)

            self.assertIs(config1, config2)
        finally:
            # 恢复原始状态
            config_manager._config_manager = original
    
    def test_nonexistent_config_file(self):
        """测试不存在的配置文件"""
        with self.assertRaises(FileNotFoundError):
            ConfigManager('nonexistent_config.json')
    
    def test_invalid_config_json(self):
        """测试无效的JSON配置"""
        invalid_config_path = os.path.join(self.temp_dir.name, 'invalid.json')
        with Path(invalid_config_path).open('w', encoding='utf-8') as f:
            f.write('invalid json')
        
        with self.assertRaises(ValueError):
            ConfigManager(invalid_config_path)


if __name__ == '__main__':
    unittest.main()
