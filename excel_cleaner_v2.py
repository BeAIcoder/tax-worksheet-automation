# -*- coding: utf-8 -*-
"""
Excel数据清理工具 (改进版)
清空Excel文件中的数值数据，同时保留所有公式和格式
使用配置管理和安全验证
"""

import openpyxl
import os
import sys
import shutil
import tempfile
from pathlib import Path

# 确保能导入同目录模块（放在所有本地import之前）
sys.path.insert(0, str(Path(__file__).parent))

from config_manager import get_config_manager

# 导入日志
try:
    from log_config import get_logger
    logger = get_logger(__name__)
except Exception:
    import logging
    logger = logging.getLogger(__name__)
    logging.basicConfig(level=logging.INFO)


def is_numeric_value(value):
    """
    判断一个值是否为数值类型（仅限int/float，不含字符串数字）。
    
    重要: 字符串形式的数字（如科目编码"22210103"）不应被当作数值清空，
    否则会破坏底稿中的编码列。只有真正的数值类型才应被清空。
    """
    if value is None:
        return False
    # 仅接受int/float类型，不接受字符串形式的数字
    if isinstance(value, (int, float)):
        # 排除bool（bool是int的子类，但不是数值数据）
        if isinstance(value, bool):
            return False
        return True
    return False


def clean_excel_file(file_path, dry_run=False):
    """
    清空Excel文件中的数值数据，保留公式和格式
    
    Args:
        file_path: Excel文件路径
        dry_run: 是否为演示模式（不实际修改文件）
        
    Returns:
        清空的单元格数量
    """
    config = get_config_manager()
    
    path = Path(file_path)
    
    if not path.exists():
        raise FileNotFoundError(f"文件不存在: {file_path}")
    
    if not path.is_file():
        raise ValueError(f"不是文件: {file_path}")
    
    if not config.check_file_access(file_path, 'w'):
        raise PermissionError(f"没有文件写入权限: {file_path}")
    
    if not config.validate_file(file_path, allowed_extensions=['.xlsx'], max_size_mb=50):
        raise ValueError(f"文件验证失败(仅支持.xlsx): {file_path}")
    
    logger.info("="*80)
    logger.info(f"正在加载文件: {path.name}")
    logger.info("="*80)

    workbook = openpyxl.load_workbook(file_path, data_only=False)
    try:
        total_cells_cleared = 0
        sheets_processed = 0

        for sheet_name in workbook.sheetnames:
            worksheet = workbook[sheet_name]
            logger.info(f"\n处理工作表: {sheet_name}")

            cells_cleared = 0
            cells_skipped_formula = 0
            cells_skipped_empty = 0
            
            max_row = worksheet.max_row
            max_col = worksheet.max_column
            
            # 根据dry_run参数决定是否实际清空数据
            for row in range(1, max_row + 1):
                for col in range(1, max_col + 1):
                    cell = worksheet.cell(row=row, column=col)
                    
                    if cell.data_type == 'f':
                        cells_skipped_formula += 1
                        continue
                    
                    # is_numeric_value已经检查了None，无需重复检查
                    if is_numeric_value(cell.value):
                        if not dry_run:
                            cell.value = None
                        cells_cleared += 1
                        total_cells_cleared += 1
                    else:
                        cells_skipped_empty += 1
            
            mode_str = "(演示模式)" if dry_run else ""
            logger.info(f"  清空了 {cells_cleared} 个数字单元格 {mode_str}")
            logger.info(f"  保留了 {cells_skipped_formula} 个公式单元格")
            logger.info(f"  跳过了 {cells_skipped_empty} 个空/非数字单元格")
            sheets_processed += 1
        
        logger.info("\n" + "="*80)
        if dry_run:
            logger.info(f"保存文件: {path.name} (演示模式 - 未实际修改)")
        else:
            logger.info(f"保存文件: {path.name}")
            # 原子保存：先写临时文件，成功后替换原文件（P0-1修复：防断电/崩溃损坏）
            tmp_fd, tmp_path = tempfile.mkstemp(suffix='.xlsx', dir=str(path.parent))
            os.close(tmp_fd)
            try:
                workbook.save(tmp_path)
                shutil.move(tmp_path, file_path)  # 原子rename（同分区）
            except Exception:
                Path(tmp_path).unlink(missing_ok=True)
                raise
        logger.info("="*80)
        
        mode_str = "(演示模式 - 未实际清空数据)" if dry_run else ""
        logger.info(f"\n清理完成! {mode_str}")
        logger.info(f"处理工作表数: {sheets_processed}")
        logger.info(f"清空单元格总数: {total_cells_cleared}")
        logger.info("所有公式和格式已保留")
        
        return total_cells_cleared
    finally:
        # 确保工作簿被关闭，避免文件句柄泄漏（P1-12修复）
        try:
            workbook.close()
        except Exception:
            pass


if __name__ == "__main__":
    import argparse
    
    parser = argparse.ArgumentParser(description="Excel数据清理工具")
    parser.add_argument("--file", "-f", help="要清理的Excel文件路径")
    parser.add_argument("--execute", action="store_true", help="实际执行清理（默认为演示模式）")
    
    args = parser.parse_args()
    
    base_path = Path(__file__).parent.parent
    
    # 如果没有提供文件参数，使用默认文件名（仅作示例）
    if args.file:
        file_path = Path(args.file)
        dry_run = not args.execute
    else:
        # 默认文件名（需要用户根据实际情况修改）
        logger.warning("⚠️  警告: 使用默认文件名，建议通过参数指定文件路径")
        logger.info("用法: python excel_cleaner_v2.py --file 文件.xlsx [--execute]")
        logger.info()
        file_path = base_path / "税金底稿-待清理.xlsx"
        dry_run = True  # 默认使用演示模式，避免误操作
    
    try:
        clean_excel_file(str(file_path), dry_run=dry_run)
    except Exception as e:
        logger.info(f"\n程序终止: {e}")
        exit(1)
