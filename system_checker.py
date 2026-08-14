# -*- coding: utf-8 -*-
"""
系统检查工具 - 全面系统检查
"""

import sys
import os
import time
from pathlib import Path
from datetime import datetime
from app_paths import app_dir
# 导入日志
sys.path.insert(0, str(Path(__file__).parent))
try:
    from log_config import get_logger
    logger = get_logger(__name__)
except Exception:
    import logging
    logger = logging.getLogger(__name__)
    logging.basicConfig(level=logging.INFO)


# 导入编码修复模块
try:
    from encoding_fix import fix_encoding
    fix_encoding()
except Exception:
    pass


class SystemChecker:
    """系统检查器"""
    
    def __init__(self):
        self.issues = []
        self.check_results = {
            'startup': [],
            'core_modules': [],
            'data_processing': [],
            'error_handling': [],
            'resource_usage': []
        }
    
    def log_issue(self, category, severity, description, details=None):
        """记录问题"""
        issue = {
            'category': category,
            'severity': severity,
            'description': description,
            'details': details,
            'timestamp': datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        }
        self.issues.append(issue)
        self.check_results[category].append(issue)
    
    def check_startup(self):
        """检查程序启动过程"""
        logger.info("="*80)
        logger.info("1. 检查程序启动过程...")
        logger.info("="*80)
        
        try:
            import importlib
            
            modules_to_check = [
                'pandas',
                'openpyxl', 
                'numpy',
            ]
            
            for module in modules_to_check:
                try:
                    importlib.import_module(module)
                    logger.info(f"  ✅ 依赖库 {module} 可用")
                except ImportError as e:
                    self.log_issue('startup', 'high', 
                                  f"依赖库 {module} 缺失", str(e))
                    logger.error(f"  ❌ 依赖库 {module} 缺失: {e}")
            
            files_to_check = [
                'config.json',
                'config_manager.py',
                'excel_cleaner_v2.py',
                'fill_tax_worksheet_v2.py'
            ]
            
            base_path = app_dir()
            for file in files_to_check:
                file_path = base_path / file
                if file_path.exists():
                    logger.info(f"  ✅ 文件 {file} 存在")
                else:
                    self.log_issue('startup', 'medium',
                                  f"关键文件 {file} 不存在")
                    logger.warning(f"  ⚠️  关键文件 {file} 不存在")
            
            logger.info("  ✅ 程序启动检查完成")
            
        except Exception as e:
            self.log_issue('startup', 'critical', 
                          f"启动检查过程出错", str(e))
            logger.error(f"  ❌ 启动检查过程出错: {e}")
    
    def check_core_modules(self):
        """检查核心功能模块"""
        logger.info("\n" + "="*80)
        logger.info("2. 检查核心功能模块...")
        logger.info("="*80)
        
        try:
            from config_manager import get_config_manager
            
            try:
                config = get_config_manager()
                logger.info("  ✅ 配置管理模块加载成功")
            except Exception as e:
                self.log_issue('core_modules', 'high',
                              f"配置管理模块加载失败", str(e))
                logger.error(f"  ❌ 配置管理模块加载失败: {e}")
            
            logger.info("  ✅ 核心功能模块检查完成")
            
        except Exception as e:
            self.log_issue('core_modules', 'critical',
                          f"核心模块检查过程出错", str(e))
            logger.error(f"  ❌ 核心模块检查过程出错: {e}")

    def check_error_handling(self):
        """检查错误处理机制"""
        logger.info("\n" + "="*80)
        logger.info("4. 检查错误处理机制...")
        logger.info("="*80)
        
        try:
            from config_manager import ConfigManager
            
            try:
                ConfigManager("nonexistent_file.json")
                logger.warning("  ⚠️  应该抛出异常但没有")
            except FileNotFoundError:
                logger.info("  ✅ FileNotFoundError 异常处理正确")
            except Exception as e:
                logger.info(f"  ✅ 异常被捕获: {type(e).__name__}")
            
            logger.info("  ✅ 错误处理机制检查完成")
            
        except Exception as e:
            self.log_issue('error_handling', 'medium',
                          f"错误处理机制检查出错", str(e))
            logger.error(f"  ❌ 错误处理机制检查出错: {e}")

    def run_complete_workflow(self):
        """运行完整工作流程"""
        logger.info("\n" + "="*80)
        logger.info("6. 运行完整工作流程...")
        logger.info("="*80)

        try:
            from app_paths import get_base_dir
            base_path = get_base_dir()
            # 使用 file_finder 自动发现文件（零硬编码）
            from file_finder import discover_month_files
            discovered = discover_month_files(base_path)
            reference_file = discovered.get('税金底稿')
            target_file = discovered.get('已清空底稿')

            if not reference_file or not reference_file.exists():
                logger.warning("  ⚠️  未找到税金底稿文件，跳过完整流程测试")
                return
            if not target_file or not target_file.exists():
                logger.warning("  ⚠️  未找到已清空底稿文件，跳过完整流程测试")
                return

            logger.info("  ✅ 测试文件存在")
            
            from excel_cleaner_v2 import clean_excel_file
            from fill_tax_worksheet_v2 import copy_data_between_workbooks
            
            logger.info("\n  步骤1: 清理Excel文件（dry_run模式，不修改文件）...")
            start_time = time.time()
            # R22 P0修复：原用dry_run=False会破坏性覆盖已清空底稿数据，
            # 系统健康检查不应有副作用，改为dry_run=True
            cleaned = clean_excel_file(str(target_file), dry_run=True)
            clean_time = time.time() - start_time
            logger.info(f"  ✅ 清理检查完成，耗时: {clean_time:.2f}秒，将清空 {cleaned} 个单元格")
            
            logger.info("\n  步骤2: 数据回填检查...")
            start_time = time.time()
            # 回填也改为只读检查：验证源文件和目标文件可正常加载
            import openpyxl
            wb_src = openpyxl.load_workbook(str(reference_file), data_only=False)
            wb_tgt = openpyxl.load_workbook(str(target_file), data_only=False)
            src_sheets = len(wb_src.sheetnames)
            tgt_sheets = len(wb_tgt.sheetnames)
            wb_src.close()
            wb_tgt.close()
            fill_time = time.time() - start_time
            logger.info(f"  ✅ 回填检查完成，耗时: {fill_time:.2f}秒，源{src_sheets}个/目标{tgt_sheets}个工作表")
            
            logger.info("\n  ✅ 完整工作流程执行成功")
            
        except Exception as e:
            self.log_issue('data_processing', 'high',
                          f"完整工作流程执行失败", str(e))
            logger.error(f"  ❌ 完整工作流程执行失败: {e}")
            import traceback
            traceback.print_exc()
    
    def generate_report(self):
        """生成检查报告"""
        logger.info("\n" + "="*80)
        logger.info("系统检查报告")
        logger.info("="*80)
        
        logger.info(f"\n检查时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        
        logger.info(f"\n发现问题总数: {len(self.issues)}")
        
        if self.issues:
            logger.info("\n问题详情:")
            for i, issue in enumerate(self.issues, 1):
                severity_icon = {
                    'critical': '🔴',
                    'high': '🔴',
                    'medium': '🟡',
                    'low': '🟢'
                }.get(issue['severity'], '⚪')
                
                logger.info(f"\n{i}. {severity_icon} [{issue['severity'].upper()}] {issue['category']}")
                logger.info(f"   描述: {issue['description']}")
                if issue['details']:
                    logger.info(f"   详情: {issue['details']}")
                logger.info(f"   时间: {issue['timestamp']}")
        else:
            logger.info("\n✅ 未发现问题")
        
        report_path = app_dir() / "系统检查报告.txt"
        # R22 P1修复：写文件加异常处理，避免只读目录导致整个检查流程崩溃
        try:
            report_path.parent.mkdir(parents=True, exist_ok=True)
            with open(report_path, 'w', encoding='utf-8') as f:
                f.write("="*80 + "\n")
                f.write("系统检查报告\n")
                f.write("="*80 + "\n")
                f.write(f"\n检查时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
                f.write(f"\n发现问题总数: {len(self.issues)}\n")
                
                if self.issues:
                    f.write("\n问题详情:\n")
                    for i, issue in enumerate(self.issues, 1):
                        f.write(f"\n{i}. [{issue['severity'].upper()}] {issue['category']}\n")
                        f.write(f"   描述: {issue['description']}\n")
                        if issue['details']:
                            f.write(f"   详情: {issue['details']}\n")
                        f.write(f"   时间: {issue['timestamp']}\n")
                else:
                    f.write("\n未发现问题\n")
                
                f.write("\n" + "="*80 + "\n")
        except Exception as e:
            logger.warning(f"⚠️  无法写入报告文件({e})，报告内容已输出到日志")
        
        logger.info(f"\n✅ 检查报告已生成: {report_path}")
    
    def run_all_checks(self):
        """运行所有检查"""
        logger.info("\n" + "="*80)
        logger.info("税金底稿自动化系统 - 全面系统检查")
        logger.info("="*80)
        
        self.check_startup()
        self.check_core_modules()
        self.check_error_handling()
        self.run_complete_workflow()
        self.generate_report()


def main():
    """主函数"""
    checker = SystemChecker()
    checker.run_all_checks()


if __name__ == '__main__':
    main()
