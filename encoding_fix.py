# -*- coding: utf-8 -*-
"""
编码修复工具
解决Windows控制台GBK编码无法处理UTF-8字符的问题

用法: from encoding_fix import fix_encoding; fix_encoding()
注意: 不再在导入时自动执行，需调用方显式调用。
"""

import sys

def fix_encoding():
    """修复Windows控制台编码问题"""
    if sys.platform == 'win32':
        import io
        # 只在第一次调用时修复
        if not hasattr(sys, '_encoding_fixed'):
            try:
                # 重新配置stdout和stderr
                sys.stdout.reconfigure(encoding='utf-8', errors='replace')
                sys.stderr.reconfigure(encoding='utf-8', errors='replace')
                sys._encoding_fixed = True
            except Exception:
                # 如果reconfigure不可用，使用TextIOWrapper
                try:
                    _stdout_buffer = sys.stdout.buffer
                    _stderr_buffer = sys.stderr.buffer
                    sys.stdout = io.TextIOWrapper(_stdout_buffer, encoding='utf-8', errors='replace', line_buffering=True)
                    sys.stderr = io.TextIOWrapper(_stderr_buffer, encoding='utf-8', errors='replace', line_buffering=True)
                    sys._encoding_fixed = True
                except Exception:
                    pass
