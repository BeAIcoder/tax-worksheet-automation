# -*- coding: utf-8 -*-
"""
辅助函数模块
提供数值判断、路径验证、格式化等通用功能
"""

import os
import re
import sys
import subprocess
from decimal import Decimal, ROUND_HALF_UP
from typing import Union, Optional
import logging

logger = logging.getLogger(__name__)


def is_numeric(value: any) -> bool:
    """
    判断值是否为数值类型（包括字符串形式的数字）
    
    Args:
        value: 待判断的值
        
    Returns:
        bool: 是否为数值
    """
    if value is None:
        return False
    if isinstance(value, (int, float, Decimal)):
        return True
    if isinstance(value, str):
        value = value.strip().replace(',', '').replace(' ', '')
        if value == '':
            return False
        try:
            float(value)
            return True
        except (ValueError, TypeError):
            return False
    return False


def safe_float(value: any, default: float = 0.0) -> float:
    """
    安全转换为浮点数
    
    Args:
        value: 待转换的值
        default: 转换失败时的默认值
        
    Returns:
        float: 转换后的浮点数
    """
    if value is None:
        return default
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, str):
        value = value.strip().replace(',', '').replace(' ', '')
        if value == '':
            return default
        try:
            return float(value)
        except (ValueError, TypeError):
            return default
    return default


def validate_path(path: str, base_dir: Optional[str] = None, allow_symlinks: bool = False) -> str:
    """
    验证并返回安全的绝对路径（增强安全版本）
    
    安全措施：
    1. 规范化路径，移除 . 和 ..
    2. 解析符号链接，防止symlink攻击
    3. 检查路径是否在允许的基础目录内
    4. 检查路径注入攻击
    
    Args:
        path: 待验证的路径
        base_dir: 基础目录，用于解析相对路径和限制访问范围
        allow_symlinks: 是否允许符号链接（默认False）
        
    Returns:
        str: 安全的绝对路径（已解析符号链接）
        
    Raises:
        ValueError: 路径不安全或不存在
        
    Example:
        >>> validate_path("data/file.xlsx", base_dir="/app")
        '/app/data/file.xlsx'
    """
    if not path:
        raise ValueError("路径不能为空")
    
    # 1. 基本检查：移除空字节注入
    if '\x00' in path:
        raise ValueError("路径包含非法字符（空字节）")
    
    # 2. 获取绝对路径
    if base_dir and not os.path.isabs(path):
        abs_path = os.path.normpath(os.path.join(base_dir, path))
    else:
        abs_path = os.path.normpath(os.path.abspath(path))
    
    logger.debug(f"规范化路径: {path} -> {abs_path}")
    
    # 3. 解析符号链接（symlink攻击防护）
    try:
        real_path = os.path.realpath(abs_path)
        if real_path != abs_path:
            logger.warning(f"检测到符号链接: {abs_path} -> {real_path}")
            if not allow_symlinks:
                raise ValueError("路径包含符号链接，出于安全考虑不允许访问")
    except OSError as e:
        raise ValueError(f"路径解析失败: {str(e)}")
    
    # 4. 如果指定了base_dir，验证路径是否在允许范围内
    if base_dir:
        # 解析base_dir的真实路径
        try:
            base_real = os.path.realpath(base_dir)
        except OSError as e:
            raise ValueError(f"基础目录解析失败: {str(e)}")
        
        # 检查real_path是否在base_real目录内
        # 使用os.path.commonpath确保严格的目录包含关系
        try:
            # 确保路径以分隔符结尾，避免部分匹配
            # 例如：/app/data 不应匹配 /app/data_backup
            if not base_real.endswith(os.sep):
                base_real_with_sep = base_real + os.sep
            else:
                base_real_with_sep = base_real
            
            # 检查路径是否以base_dir开头
            if not (real_path.startswith(base_real_with_sep) or real_path == base_real):
                raise ValueError(
                    f"路径不在允许的目录范围内: {real_path} "
                    f"(允许范围: {base_real})"
                )
        except ValueError:
            raise ValueError(
                f"路径不在允许的目录范围内: {real_path} "
                f"(允许范围: {base_real})"
            )
    
    logger.debug(f"路径验证通过: {real_path}")
    return real_path


def format_number(value: Union[int, float, str, Decimal], 
                  decimal_places: int = 2, 
                  thousands_separator: bool = True) -> str:
    """
    格式化数字为字符串
    
    Args:
        value: 待格式化的数值
        decimal_places: 小数位数
        thousands_separator: 是否使用千分位分隔符
        
    Returns:
        str: 格式化后的字符串
    """
    try:
        num = Decimal(str(safe_float(value)))
        if decimal_places > 0:
            num = num.quantize(Decimal(10) ** -decimal_places, rounding=ROUND_HALF_UP)
        
        if thousands_separator:
            return f"{num:,.{decimal_places}f}"
        else:
            return f"{num:.{decimal_places}f}"
    except Exception:
        return str(value)


def round_money(value: Union[int, float, str, Decimal], 
                decimal_places: int = 2) -> Decimal:
    """
    货币金额四舍五入
    
    Args:
        value: 待舍入的金额
        decimal_places: 小数位数
        
    Returns:
        Decimal: 舍入后的金额
    """
    try:
        num = Decimal(str(safe_float(value)))
        return num.quantize(Decimal(10) ** -decimal_places, rounding=ROUND_HALF_UP)
    except Exception:
        return Decimal('0.00')


def calculate_percentage(base: Union[int, float, Decimal], 
                        rate: Union[int, float, Decimal]) -> Decimal:
    """
    计算百分比金额
    
    Args:
        base: 基数金额
        rate: 比率（如0.13表示13%）
        
    Returns:
        Decimal: 计算结果
    """
    base_num = Decimal(str(safe_float(base)))
    rate_num = Decimal(str(safe_float(rate)))
    result = base_num * rate_num
    return round_money(result)


def compare_with_tolerance(a: Union[int, float, Decimal], 
                          b: Union[int, float, Decimal], 
                          tolerance: float = 0.01) -> int:
    """
    比较两个数值（考虑容差）
    
    Args:
        a: 第一个数值
        b: 第二个数值
        tolerance: 容差范围
        
    Returns:
        int: 1表示a>b, -1表示a<b, 0表示相等
    """
    a_val = safe_float(a)
    b_val = safe_float(b)
    diff = a_val - b_val
    
    if abs(diff) <= tolerance:
        return 0
    elif diff > 0:
        return 1
    else:
        return -1


def safe_file_open(file_path: str, 
                   mode: str = 'r', 
                   base_dir: Optional[str] = None,
                   encoding: Optional[str] = 'utf-8',
                   allow_symlinks: bool = False):
    """
    安全地打开文件
    
    Args:
        file_path: 文件路径
        mode: 打开模式
        base_dir: 基础目录（限制访问范围）
        encoding: 文件编码
        allow_symlinks: 是否允许符号链接
        
    Returns:
        文件对象
        
    Raises:
        ValueError: 路径验证失败
        FileNotFoundError: 文件不存在
    """
    # 验证路径
    validated_path = validate_path(file_path, base_dir, allow_symlinks)
    
    # 检查文件是否存在（对于读取模式）
    if 'r' in mode and not os.path.exists(validated_path):
        raise FileNotFoundError(f"文件不存在: {validated_path}")
    
    # 检查文件是否为目录
    if os.path.isdir(validated_path):
        raise ValueError(f"路径是目录而非文件: {validated_path}")
    
    logger.info(f"打开文件: {validated_path} (模式: {mode})")
    
    # 打开文件
    if 'b' in mode:
        # 二进制模式
        return open(validated_path, mode)
    else:
        # 文本模式
        return open(validated_path, mode, encoding=encoding)


def ensure_directory(dir_path: str, base_dir: Optional[str] = None) -> str:
    """
    确保目录存在，不存在则创建
    
    Args:
        dir_path: 目录路径
        base_dir: 基础目录（限制访问范围）
        
    Returns:
        str: 验证后的目录路径
        
    Raises:
        ValueError: 路径验证失败
    """
    # 对于新目录，不需要检查是否存在
    # 但仍需验证路径安全性
    if not dir_path:
        raise ValueError("目录路径不能为空")
    
    # 规范化路径
    if base_dir and not os.path.isabs(dir_path):
        abs_path = os.path.normpath(os.path.join(base_dir, dir_path))
    else:
        abs_path = os.path.normpath(os.path.abspath(dir_path))
    
    # 如果指定了base_dir，验证路径在允许范围内
    if base_dir:
        base_real = os.path.realpath(base_dir)
        if not abs_path.startswith(base_real):
            raise ValueError(
                f"目录路径不在允许的范围内: {abs_path} "
                f"(允许范围: {base_real})"
            )
    
    # 创建目录（如果不存在）
    try:
        os.makedirs(abs_path, exist_ok=True)
        logger.info(f"目录已准备: {abs_path}")
    except OSError as e:
        raise ValueError(f"创建目录失败: {str(e)}")
    
    return abs_path


def open_path(path: str) -> bool:
    """
    跨平台打开文件或目录

    Args:
        path: 文件或目录路径

    Returns:
        bool: 是否成功打开
    """
    if not os.path.exists(path):
        logger.warning("路径不存在: %s", path)
        return False

    try:
        if sys.platform == "win32":
            os.startfile(path)
        elif sys.platform == "darwin":
            subprocess.Popen(["open", path])
        else:
            subprocess.Popen(["xdg-open", path])
        return True
    except Exception as exc:
        logger.error("打开路径失败: %s - %s", path, exc)
        return False
