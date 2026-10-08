#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
自动文件发现模块
按关键词模糊匹配自动发现各月份目录中的数据文件，替代所有硬编码文件名。

用法:
  from file_finder import discover_month_files
  files = discover_month_files(Path('../08'))
  # 返回: {'余额表': Path, '应交税费': Path, '发票': Path, '税金底稿': Path, ...}

设计原理:
  - 用 pathlib.Path.rglob() 遍历，Python in 包含判断（避免中文 shell glob 失败）
  - 排除 Backup/、test/、.git/、生成的底稿/、__pycache__/ 等噪音目录
  - 优先匹配根目录文件，子目录作为 fallback
  - 宽松关键词匹配，兼容各月命名变体
"""

import re
import threading
from pathlib import Path
from typing import Optional, Dict

from business_names import COMPANY_SHORT

# 导入日志模块（替代 print）
try:
    from log_config import get_logger
    logger = get_logger(__name__)
except Exception:
    # fallback: 无日志模块时用 print
    import logging
    logger = logging.getLogger(__name__)
    logging.basicConfig(level=logging.INFO)


# 排除的目录名（不递归进入）
EXCLUDED_DIRS = {'Backup', 'test', '.git', '生成的底稿', '__pycache__',
                 '.arts', '.codeartsdoer', 'archive', '.qoder'}

# 文件扩展名
EXCEL_EXTS = {'.xlsx', '.xls'}


def _walk_files(month_dir: Path):
    """遍历月份目录下的文件，排除噪音目录。返回 Path 迭代器。"""
    month_dir = Path(month_dir)
    if not month_dir.is_dir():
        return
    for item in sorted(month_dir.rglob('*')):
        # 跳过被排除目录下的文件
        parts = item.relative_to(month_dir).parts
        if any(part in EXCLUDED_DIRS for part in parts):
            continue
        if item.is_file() and item.suffix.lower() in EXCEL_EXTS:
            yield item


# 文件列表缓存：避免同一目录被反复遍历（P1-9优化）
# 格式: {month_dir.resolve(): (timestamp, [file1, file2, ...])}
# 线程安全锁：GUI工作线程与主线程可能并发访问缓存（P1-2修复）
_walk_cache = {}
_walk_cache_lock = threading.Lock()


def _list_files_cached(month_dir: Path) -> list:
    """
    获取目录下所有Excel文件列表（带缓存）。
    缓存基于目录mtime，目录变化时自动失效。
    """
    month_dir = Path(month_dir)
    if not month_dir.is_dir():
        return []
    try:
        dir_mtime = month_dir.stat().st_mtime
    except Exception:
        dir_mtime = 0
    key = str(month_dir.resolve())
    # 加锁读取缓存，避免竞态条件（P1-2修复）
    with _walk_cache_lock:
        cached = _walk_cache.get(key)
        if cached and cached[0] == dir_mtime:
            return cached[1]
    # 遍历一次（锁外执行，避免长时间持锁）
    files = list(_walk_files(month_dir))
    with _walk_cache_lock:
        _walk_cache[key] = (dir_mtime, files)
    return files


def _match_keywords(filename: str, include_kw: list, exclude_kw: list = None) -> bool:
    """
    检查文件名是否包含所有 include_kw 关键词，且不包含任何 exclude_kw 关键词。
    """
    exclude_kw = exclude_kw or []
    for kw in include_kw:
        if kw not in filename:
            return False
    for kw in exclude_kw:
        if kw in filename:
            return False
    return True


def _extract_date_prefix(filename: str) -> tuple:
    """
    从文件名提取日期数字用于排序。
    如 "2026.7.1应交税费..." → (2026, 7, 1)
    如 "2025.12余额表..." → (2025, 12, 0)
    无日期返回 (0, 0, 0)
    """
    m = re.search(r'(\d{4})[.\-/](\d{1,2})(?:[.\-/](\d{1,2}))?', filename)
    if m:
        y = int(m.group(1))
        mo = int(m.group(2))
        d = int(m.group(3)) if m.group(3) else 0
        return (y, mo, d)
    return (0, 0, 0)


def _find_file(month_dir: Path, include_kw: list, exclude_kw: list = None,
               label: str = "", prefer_latest_date: bool = False) -> Optional[Path]:
    """
    在月份目录下查找匹配的文件。优先返回根目录文件，其次子目录。
    多个匹配时按文件名日期降序排序，选择日期最晚的（通常是当月最新导出）。
    复用缓存的文件列表，避免重复遍历目录树。

    Args:
        prefer_latest_date: 若True，打破根目录优先策略，全局按日期降序选择最新文件。
            R18修复：04月根目录有旧底稿（2月属期），子目录有正确底稿（3月属期），
            根目录优先会选错文件。对税金底稿应按日期全局选最新。
    """
    exclude_kw = exclude_kw or []
    all_files = _list_files_cached(month_dir)
    root_files = []
    subdir_files = []

    for f in all_files:
        name = f.name
        if _match_keywords(name, include_kw, exclude_kw):
            # 判断是否在根目录（parts 长度为1）
            parts = f.relative_to(Path(month_dir)).parts
            if len(parts) == 1:
                root_files.append(f)
            else:
                subdir_files.append(f)

    # 按文件名日期降序排序（最新导出的排前面）
    root_files.sort(key=lambda p: _extract_date_prefix(p.name), reverse=True)
    subdir_files.sort(key=lambda p: _extract_date_prefix(p.name), reverse=True)

    # R18修复：全局按日期选最新（打破根目录优先）
    if prefer_latest_date:
        all_matches = root_files + subdir_files
        if all_matches:
            def _safe_size(p):
                try:
                    return p.stat().st_size
                except OSError:
                    return 0
            all_matches.sort(key=lambda p: (_extract_date_prefix(p.name), _safe_size(p)), reverse=True)
            if len(all_matches) > 1:
                logger.warning(f"发现多个{label}文件，按日期选最新: {all_matches[0].name}")
                for f2 in all_matches[1:]:
                    logger.info(f"  忽略: {f2.name}")
            return all_matches[0]
        return None

    if root_files:
        if len(root_files) > 1:
            # 优先按日期排序，但同日期时选文件最大的（含更多明细数据）
            # stat()加OSError防护，避免TOCTOU竞态（P2-3修复）
            def _safe_size(p):
                try:
                    return p.stat().st_size
                except OSError:
                    return 0
            root_files.sort(key=lambda p: (_extract_date_prefix(p.name), _safe_size(p)), reverse=True)
            logger.warning(f"发现多个{label}文件，选择最新最大: {root_files[0].name} ({_safe_size(root_files[0]):,} bytes)")
            for rf in root_files[1:]:
                logger.info(f"  忽略: {rf.name} ({_safe_size(rf):,} bytes)")
        return root_files[0]
    if subdir_files:
        if len(subdir_files) > 1:
            def _safe_size_sub(p):
                try:
                    return p.stat().st_size
                except OSError:
                    return 0
            subdir_files.sort(key=lambda p: (_extract_date_prefix(p.name), _safe_size_sub(p)), reverse=True)
            logger.warning(f"发现多个{label}文件(子目录)，选择最新最大: {subdir_files[0].name}")
        return subdir_files[0]
    return None


def find_balance_sheet(month_dir) -> Optional[Path]:
    """
    查找普通余额表文件。
    兼容: 余额表 / 导出余额表 / 导出BIP余额表
    排除: 应交税费/应交税金前缀、科目辅助余额表（单独归类）
    """
    return _find_file(
        month_dir,
        include_kw=['余额表'],
        exclude_kw=['应交税费', '应交税金', '已清空', '科目辅助', '所有科目', '全科目'],
        label='余额表'
    )


def find_tax_auxiliary(month_dir) -> Optional[Path]:
    """
    查找应交税费辅助明细账/余额表文件。
    兼容: 应交税费/应交税金 + 辅助明细账/余额表/科目辅助余额表
    """
    month_dir = Path(month_dir)
    # 先找"辅助明细账"类
    result = _find_file(
        month_dir,
        include_kw=['辅助明细账'],
        exclude_kw=['已清空'],
        label='应交税费辅助明细账'
    )
    if result:
        return result
    # 再找"应交税费"+"余额表"类
    result = _find_file(
        month_dir,
        include_kw=['应交税费'],
        exclude_kw=['已清空'],
        label='应交税费余额表'
    )
    if result:
        return result
    # 最后找"应交税金"+"余额表"类（05月特有写法）
    result = _find_file(
        month_dir,
        include_kw=['应交税金'],
        exclude_kw=['已清空'],
        label='应交税金余额表'
    )
    return result


def find_all_subjects_balance(month_dir) -> Optional[Path]:
    """
    查找全科目/所有科目余额表文件（完整的科目余额表）。
    兼容: 科目辅助余额表 / 所有科目余额表 / 全科目余额表 / 导出BIP余额表
    排除: 应交税费/应交税金前缀
    """
    month_dir = Path(month_dir)
    # 找"科目" + "余额表"但不含"应交税费"
    result = _find_file(
        month_dir,
        include_kw=['科目', '余额表'],
        exclude_kw=['应交税费', '应交税金', '已清空'],
        label='科目余额表'
    )
    if result:
        return result
    # 找单纯的"余额表"且不含"应交"和"科目辅助"（01月的"2025.12余额表"格式）
    # 注意: 必须排除"科目辅助"，否则BIP导出的"科目辅助余额表"会被误当作普通余额表(P0-3修复)
    result = _find_file(
        month_dir,
        include_kw=['余额表'],
        exclude_kw=['应交税费', '应交税金', '已清空', '科目辅助', '所有科目', '全科目'],
        label='余额表(单纯)'
    )
    return result


def find_invoice_data(month_dir) -> Optional[Path]:
    """
    查找抵扣勾选/进项发票文件。
    兼容: 抵扣勾选 / 进项抵扣 / 进项税抵扣
    """
    month_dir = Path(month_dir)
    # 优先找"抵扣勾选"
    result = _find_file(
        month_dir,
        include_kw=['抵扣勾选'],
        exclude_kw=['已清空'],
        label='抵扣勾选发票'
    )
    if result:
        return result
    # 再找"进项抵扣"
    result = _find_file(
        month_dir,
        include_kw=['进项'],
        exclude_kw=['已清空', '销项'],
        label='进项发票'
    )
    return result


def find_tax_worksheet(month_dir) -> Optional[Path]:
    """
    查找税金底稿文件（原始模板，非清空版）。
    兼容: 税金底稿 + 示例
    排除: 已清空数据 / 副本 / 生成

    R18修复：使用prefer_latest_date=True，打破根目录优先策略。
    04月根目录有旧底稿(2月属期)，子目录有正确底稿(3月属期)，
    应按日期全局选最新而非根目录优先。
    """
    return _find_file(
        month_dir,
        include_kw=['税金底稿', COMPANY_SHORT],
        exclude_kw=['已清空', '副本', '生成', '完整版本'],
        label='税金底稿',
        prefer_latest_date=True
    )


def find_cleared_worksheet(month_dir) -> Optional[Path]:
    """
    查找已清空数据的税金底稿（用于回填目标）。
    """
    return _find_file(
        month_dir,
        include_kw=['已清空', '税金底稿'],
        exclude_kw=['副本'],
        label='已清空税金底稿'
    )


def find_financial_reports(month_dir) -> list:
    """
    查找财务报表文件（资产负债表/利润表/现金流量表/所有者权益变动表）。
    返回 Path 列表。复用缓存的文件列表。
    """
    month_dir = Path(month_dir)
    results = []
    for f in _list_files_cached(month_dir):
        name = f.name
        if any(kw in name for kw in ['M01', 'M02', 'M03', 'M04',
                                      '资产负债表', '利润表', '现金流量表',
                                      '所有者权益变动表']):
            if '已清空' not in name and '副本' not in name:
                results.append(f)
    return results


def find_contract_data(month_dir) -> Optional[Path]:
    """
    查找合同明细表文件（印花税计税依据）。
    """
    return _find_file(
        month_dir,
        include_kw=['合同'],
        exclude_kw=['已清空'],
        label='合同明细表'
    )


def clear_cache(month_dir=None):
    """清除文件发现缓存。BIP导出/清理后调用以强制重新扫描。"""
    with _walk_cache_lock:
        if month_dir is not None:
            key = str(Path(month_dir).resolve())
            _walk_cache.pop(key, None)
        else:
            _walk_cache.clear()


def discover_month_files(month_dir) -> Dict[str, Optional[Path]]:
    """
    一键发现某月全部数据文件。

    Args:
        month_dir: 月份目录路径（如 Path('../08') 或字符串）

    Returns:
        dict，包含以下键:
        - '余额表': 全科目余额表路径
        - '应交税费': 应交税费辅助明细账/余额表路径
        - '发票': 抵扣勾选发票路径
        - '税金底稿': 税金底稿模板路径
        - '已清空底稿': 已清空数据的税金底稿路径
        - '财务报表': 财务报表文件列表
        - '合同明细': 合同明细表路径
        缺失项值为 None
    """
    month_dir = Path(month_dir)
    logger.info(f"扫描目录: {month_dir.resolve()}")

    # 余额表: 先找普通余额表，fallback到全科目余额表
    # 若两者都存在，选日期更晚的
    bs_plain = find_balance_sheet(month_dir)
    bs_all = find_all_subjects_balance(month_dir)
    if bs_plain and bs_all:
        # 比较日期，选更晚的
        if _extract_date_prefix(bs_all.name) > _extract_date_prefix(bs_plain.name):
            bs = bs_all
        else:
            bs = bs_plain
    else:
        bs = bs_plain or bs_all

    files = {
        '余额表': bs,
        '应交税费': find_tax_auxiliary(month_dir),
        '发票': find_invoice_data(month_dir),
        '税金底稿': find_tax_worksheet(month_dir),
        '已清空底稿': find_cleared_worksheet(month_dir),
        '财务报表': find_financial_reports(month_dir),
        '合同明细': find_contract_data(month_dir),
    }

    # 打印发现结果
    found = sum(1 for v in files.values() if v is not None and v != [])
    total = len(files)
    logger.info(f"发现 {found}/{total} 类文件:")
    for key, val in files.items():
        if val is None:
            logger.info(f"  ❌ {key}: 未找到")
        elif isinstance(val, list):
            if val:
                logger.info(f"  ✅ {key}: {len(val)}个文件")
                for v in val:
                    logger.info(f"     - {v.name}")
            else:
                logger.info(f"  ❌ {key}: 未找到")
        else:
            logger.info(f"  ✅ {key}: {val.name}")

    return files


def auto_detect_month_dir() -> Optional[Path]:
    """
    从当前工作目录自动推断月份目录。
    规则: 目录名形如 01-12 或包含"YYYY年"前缀的数字目录。
    """
    cwd = Path.cwd()
    # 当前目录名是数字(01-12)
    name = cwd.name
    if re.match(r'^(0?[1-9]|1[0-2])$', name):
        return cwd
    # 向上找含月份编号的父目录
    for p in [cwd] + list(cwd.parents):
        if re.match(r'^(0?[1-9]|1[0-2])$', p.name):
            return p
    return None


# ── CLI 测试入口 ──
if __name__ == '__main__':
    import sys

    if len(sys.argv) > 1:
        # 指定目录
        target = Path(sys.argv[1])
    else:
        # 自动检测
        target = auto_detect_month_dir()

    if target is None:
        print("用法: python file_finder.py [月份目录路径]")
        print("示例: python file_finder.py ../08")
        sys.exit(1)

    result = discover_month_files(target)
    print(f"\n{'='*60}")
    print("文件发现结果汇总:")
    for key, val in result.items():
        if isinstance(val, list):
            status = f"{len(val)}个文件" if val else "未找到"
        elif val:
            status = val.name
        else:
            status = "未找到"
        print(f"  {key}: {status}")
