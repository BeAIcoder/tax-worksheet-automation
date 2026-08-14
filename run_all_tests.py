#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
统一测试运行器（自动发现模式）
自动发现并运行当前目录下所有 test_*.py 测试文件
"""

import unittest
import sys
import time
from pathlib import Path
from datetime import datetime

# 显式调用编码修复（encoding_fix不再自动执行）
try:
    from encoding_fix import fix_encoding
    fix_encoding()
except Exception:
    pass


def run_all_tests():
    """运行所有测试"""
    # 确保当前目录在sys.path中
    tools_dir = Path(__file__).parent
    sys.path.insert(0, str(tools_dir))

    # 自动发现所有test_*.py文件
    loader = unittest.TestLoader()
    suite = loader.discover(str(tools_dir), pattern='test_*.py')

    runner = unittest.TextTestRunner(verbosity=2)
    result = runner.run(suite)

    return result


def generate_test_report(result):
    """生成测试报告"""
    report_dir = Path(__file__).parent.parent / "生成的底稿"
    report_dir.mkdir(exist_ok=True)
    report_file = report_dir / f"测试报告_{datetime.now().strftime('%Y%m%d_%H%M%S')}.txt"

    with open(report_file, 'w', encoding='utf-8') as f:
        f.write("=" * 60 + "\n")
        f.write("税务申报自动化工具 - 测试报告\n")
        f.write(f"生成时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
        f.write("=" * 60 + "\n\n")

        f.write(f"测试运行总数: {result.testsRun}\n")
        f.write(f"通过: {result.testsRun - len(result.failures) - len(result.errors)}\n")
        f.write(f"失败: {len(result.failures)}\n")
        f.write(f"错误: {len(result.errors)}\n")
        f.write(f"跳过: {len(result.skipped) if hasattr(result, 'skipped') else 0}\n\n")

        if result.failures:
            f.write("失败用例:\n")
            f.write("-" * 40 + "\n")
            for test, traceback in result.failures:
                f.write(f"  X {test}\n")
            f.write("\n")

        if result.errors:
            f.write("错误用例:\n")
            f.write("-" * 40 + "\n")
            for test, traceback in result.errors:
                f.write(f"  X {test}\n")
            f.write("\n")

        success_rate = (result.testsRun - len(result.failures) - len(result.errors)) / result.testsRun * 100 if result.testsRun > 0 else 0
        f.write(f"\n成功率: {success_rate:.1f}%\n")

    print(f"\n测试报告已生成: {report_file}")
    return report_file


if __name__ == '__main__':
    print("=" * 60)
    print("税务申报自动化工具 - 测试套件（自动发现）")
    print("=" * 60)
    print()

    result = run_all_tests()

    print()
    print("=" * 60)
    passed = result.testsRun - len(result.failures) - len(result.errors)
    print(f"测试结果: {passed}/{result.testsRun} 通过")
    if result.failures:
        print(f"  失败: {len(result.failures)}")
    if result.errors:
        print(f"  错误: {len(result.errors)}")
    print("=" * 60)

    generate_test_report(result)

    sys.exit(0 if result.wasSuccessful() else 1)
