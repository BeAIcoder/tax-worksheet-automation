#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
一键月度处理脚本（跨平台，EXE兼容版）
交互式选择月份，自动执行全流程。

用法:
  python 一键处理.py              # 交互模式
  python 一键处理.py 08           # 处理08月
  python 一键处理.py 08 --calc    # 仅计算
  python 一键处理.py test         # 运行测试
  python 一键处理.py gui          # 启动GUI
"""

import sys
import re

# 兼容EXE冻结模式：获取工具目录和数据根目录
from app_paths import app_dir, get_base_dir

TOOLS_DIR = app_dir()       # 工具所在目录
BASE_DIR = get_base_dir()   # 数据根目录（2026年/）

BANNER = """
╔══════════════════════════════════════════════════════════╗
║   示例商业管理有限公司 - 税金底稿自动化处理          ║
║   v3.0 零硬编码泛用版                                    ║
╚══════════════════════════════════════════════════════════╝
"""


def get_available_months():
    """动态扫描可用月份目录（延迟执行，避免import时的副作用）"""
    if not BASE_DIR.exists():
        return []
    return sorted([
        d.name for d in BASE_DIR.iterdir()
        if d.is_dir() and re.match(r'^(0?[1-9]|1[0-2])$', d.name)
    ])


def show_usage():
    """显示用法"""
    months = get_available_months()
    print(BANNER)
    print("📋 用法:")
    print("  python 一键处理.py 08        ← 处理08月目录（全流程）")
    print("  python 一键处理.py 08 --calc ← 仅计算税费")
    print("  python 一键处理.py 08 --all  ← 全流程（默认）")
    print("  python 一键处理.py 08 --clean← 仅清理底稿")
    print("  python 一键处理.py 08 --fill ← 仅回填底稿")
    print("  python 一键处理.py 08 --compare ← 仅比对数据")
    print("  python 一键处理.py test      ← 运行测试套件")
    print("  python 一键处理.py gui       ← 启动GUI界面")
    print()
    print(f"📁 可用月份: {' '.join(months)}")


def run_tests():
    """直接运行测试（不用subprocess，兼容EXE冻结模式）"""
    print("🧪 运行测试套件...")
    print("─" * 50)
    sys.path.insert(0, str(TOOLS_DIR))
    try:
        from encoding_fix import fix_encoding
        fix_encoding()
    except Exception:
        pass
    import unittest
    loader = unittest.TestLoader()
    suite = loader.discover(str(TOOLS_DIR), pattern='test_*.py')
    runner = unittest.TextTestRunner(verbosity=2)
    result = runner.run(suite)
    print("─" * 50)
    success = result.wasSuccessful()
    print("✅ 测试全部通过！" if success else "❌ 有测试失败")
    return success


def run_gui():
    """直接启动GUI（不用subprocess，兼容EXE冻结模式）"""
    print("🖥️ 启动GUI...")
    sys.path.insert(0, str(TOOLS_DIR))
    try:
        from gui_app_ultimate import main as gui_main
        gui_main()
    except Exception as e:
        print(f"❌ GUI启动失败: {e}")
        print("可尝试命令行模式: python 一键处理.py 08 --calc")


def run_workflow(month_dir, action):
    """直接调用TaxAutomationTool（不用subprocess）"""
    print(f"🚀 执行: {action} → {month_dir}")
    print("─" * 50)
    sys.path.insert(0, str(TOOLS_DIR))
    try:
        from main import TaxAutomationTool
        tool = TaxAutomationTool(str(month_dir))
    except FileNotFoundError as e:
        print(f"❌ 目录不存在: {e}")
        return

    if action == '--all':
        result = tool.run_all()
        # 根据实际成功状态输出（P2-13修复：不再无条件打印完成）
        if result and result.get('success'):
            print("✅ 处理完成！")
        else:
            print("⚠️ 部分步骤失败，详情见日志")
    elif action == '--calc':
        result = tool.run_tax_calculation()
        print("✅ 处理完成！" if result else "❌ 处理失败")
    elif action == '--clean':
        result = tool.run_worksheet_cleaning()
        print("✅ 处理完成！" if result else "❌ 处理失败")
    elif action == '--fill':
        result = tool.run_worksheet_filling()
        print("✅ 处理完成！" if result else "❌ 处理失败")
    elif action == '--compare':
        tool.run_comparison()
        print("✅ 处理完成！")


def interactive_mode():
    """交互式模式"""
    show_usage()
    print()
    # R26修复：EOFError防护（管道/无终端环境input()会抛EOFError）
    try:
        user_input = input("请输入月份（如08）或命令: ").strip()
    except EOFError:
        print("输入不可用（非终端环境），请使用命令行模式: python 一键处理.py 08 --calc")
        sys.exit(0)
    if not user_input:
        print("未输入，退出。")
        sys.exit(0)
    # R26修复：支持"08 --calc"格式的输入（交互模式原无法传递操作参数）
    parts = user_input.split()
    return parts  # 返回列表，main()会处理


def main():
    # 获取参数
    if len(sys.argv) > 1:
        # 命令行模式
        arg = sys.argv[1]
        action = sys.argv[2] if len(sys.argv) > 2 else '--all'
    else:
        # 交互模式
        parts = interactive_mode()
        if not isinstance(parts, list):
            parts = [parts]
        if not parts:
            sys.exit(0)
        arg = parts[0]
        action = parts[1] if len(parts) > 1 else '--all'

    # 特殊命令
    if arg == 'test':
        success = run_tests()
        sys.exit(0 if success else 1)

    if arg == 'gui':
        run_gui()
        return

    # 检查月份有效性（延迟扫描，避免import时副作用）
    available_months = get_available_months()
    if arg not in available_months:
        print(f"❌ 无效的月份: {arg}")
        print(f"可用月份: {' '.join(available_months)}")
        sys.exit(1)

    # 检查月份目录是否存在
    month_dir = BASE_DIR / arg
    if not month_dir.is_dir():
        print(f"❌ 月份目录不存在: {month_dir}")
        sys.exit(1)

    # 验证操作参数（action已在main()开头从argv或交互输入获取）
    valid_actions = ['--all', '--calc', '--clean', '--fill', '--compare']
    if action not in valid_actions:
        print(f"❌ 无效操作: {action}")
        print(f"可用操作: {' '.join(valid_actions)}")
        sys.exit(1)

    run_workflow(month_dir, action)


if __name__ == '__main__':
    main()
