# -*- coding: utf-8 -*-
"""
log_config 模块测试
"""
import unittest
import sys
import os
import tempfile
import logging
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from log_config import get_logger, setup_logging, _is_debug_enabled, get_log_file_path


class TestLogConfig(unittest.TestCase):

    def test_get_logger(self):
        """测试获取logger"""
        logger = get_logger("test_module")
        self.assertIsInstance(logger, logging.Logger)
        self.assertEqual(logger.name, "test_module")

    def test_get_logger_different_names(self):
        """测试不同名称的logger"""
        logger1 = get_logger("module_a")
        logger2 = get_logger("module_b")
        self.assertNotEqual(logger1.name, logger2.name)

    def test_setup_logging(self):
        """测试日志设置——验证level参数真正生效（R17修复：原测试因_initialized守卫失效）"""
        import log_config
        # 重置_initialized，模拟首次调用
        original_initialized = log_config._initialized
        log_config._initialized = False
        # 清空root handlers模拟干净状态
        root = logging.getLogger()
        original_handlers = root.handlers[:]
        root.handlers = []
        try:
            setup_logging(level="WARNING")
            # 验证level真正被设置（原测试只断言isinstance，永远为True）
            self.assertEqual(root.level, logging.WARNING,
                             "setup_logging(level=WARNING)应设置root level为WARNING")
        finally:
            # 恢复原始状态
            log_config._initialized = original_initialized
            root.handlers = original_handlers
        logger = get_logger("test_setup")
        self.assertIsInstance(logger, logging.Logger)

    def test_logger_has_handler(self):
        """测试日志系统有handler（在root logger上）"""
        get_logger("test_handler")  # 确保初始化
        root = logging.getLogger()
        self.assertGreater(len(root.handlers), 0)

    def test_debug_mode_detection(self):
        """测试DEBUG模式环境变量检测（R30新增）"""
        import log_config
        # 保存原始环境变量
        original_val = os.environ.get('TAX_DEBUG', None)
        try:
            # 测试启用DEBUG
            os.environ['TAX_DEBUG'] = '1'
            self.assertTrue(log_config._is_debug_enabled())
            os.environ['TAX_DEBUG'] = 'true'
            self.assertTrue(log_config._is_debug_enabled())
            os.environ['TAX_DEBUG'] = 'yes'
            self.assertTrue(log_config._is_debug_enabled())
            # 测试未启用DEBUG
            os.environ['TAX_DEBUG'] = '0'
            self.assertFalse(log_config._is_debug_enabled())
            os.environ['TAX_DEBUG'] = ''
            self.assertFalse(log_config._is_debug_enabled())
            del os.environ['TAX_DEBUG']
            self.assertFalse(log_config._is_debug_enabled())
        finally:
            if original_val is not None:
                os.environ['TAX_DEBUG'] = original_val
            elif 'TAX_DEBUG' in os.environ:
                del os.environ['TAX_DEBUG']

    def test_rotating_file_handler(self):
        """测试RotatingFileHandler创建（R30新增）"""
        import log_config
        original_initialized = log_config._initialized
        original_handlers = logging.getLogger().handlers[:]
        log_config._initialized = False
        logging.getLogger().handlers = []
        try:
            with tempfile.TemporaryDirectory() as td:
                log_file = Path(td) / "test.log"
                setup_logging(level=logging.DEBUG, log_file=str(log_file))
                # 验证日志文件被创建
                self.assertTrue(log_file.exists())
                # 验证RotatingFileHandler被注册
                handlers = logging.getLogger().handlers
                from logging.handlers import RotatingFileHandler
                has_rotating = any(isinstance(h, RotatingFileHandler) for h in handlers)
                self.assertTrue(has_rotating, "应有RotatingFileHandler")
                # 验证日志可写入
                logger = get_logger("test_rotating")
                logger.info("测试消息")
                for h in handlers:
                    h.flush()
                self.assertGreater(log_file.stat().st_size, 0, "日志文件应有内容")
                # R30修复：关闭所有handler后再退出TemporaryDirectory，避免Windows文件锁
                for h in handlers:
                    try:
                        h.close()
                    except Exception:
                        pass
        finally:
            # 恢复前先关闭本测试创建的handlers
            for h in logging.getLogger().handlers:
                try:
                    h.close()
                except Exception:
                    pass
            log_config._initialized = original_initialized
            logging.getLogger().handlers = original_handlers

    def test_log_file_path(self):
        """测试get_log_file_path返回有效路径（R30新增）"""
        path = get_log_file_path()
        self.assertIsNotNone(path)
        self.assertIsInstance(path, (Path, str))
        self.assertIn('tax_tool.log', str(path))


if __name__ == '__main__':
    unittest.main()
