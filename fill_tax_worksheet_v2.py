# -*- coding: utf-8 -*-
"""
税金底稿数据回填工具 (改进版)
从参考文件复制数据到目标文件，保留公式
使用配置管理和安全验证
"""

import sys
import os
import shutil
import tempfile
import openpyxl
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

# 注意: encoding_fix.fix_encoding() 不在import时自动调用（避免副作用）
# 需要时请显式调用: from encoding_fix import fix_encoding; fix_encoding()


def is_number(value):
    """检查值是否为数字（仅限数值类型，不含字符串数字和bool）"""
    if value is None:
        return False
    # 仅接受 int/float 类型，不接受字符串形式的数字
    # （字符串数字可能是科目编码如"22210103"，误当数字会覆盖到目标）
    if isinstance(value, bool):
        return False  # bool是int的子类，但不是数值数据
    if isinstance(value, (int, float)):
        return True
    return False


def copy_data_between_workbooks(source_path, target_path):
    """
    从源工作簿复制数据到目标工作簿
    
    Args:
        source_path: 源Excel文件路径
        target_path: 目标Excel文件路径
    """
    config = get_config_manager()
    
    logger.info("="*80)
    logger.info("从参考文件回填数据到目标文件 (改进版)")
    logger.info("="*80)
    
    source_file = Path(source_path)
    target_file = Path(target_path)
    
    if not source_file.exists():
        raise FileNotFoundError(f"源文件不存在: {source_path}")
    
    if not target_file.exists():
        raise FileNotFoundError(f"目标文件不存在: {target_path}")
    
    if not config.check_file_access(source_path, 'r'):
        raise PermissionError(f"没有源文件读取权限: {source_path}")
    
    if not config.check_file_access(target_path, 'w'):
        raise PermissionError(f"没有目标文件写入权限: {target_path}")
    
    if not config.validate_file(source_path, allowed_extensions=['.xlsx']):
        raise ValueError(f"源文件验证失败(仅支持.xlsx): {source_path}")

    if not config.validate_file(target_path, allowed_extensions=['.xlsx']):
        raise ValueError(f"目标文件验证失败(仅支持.xlsx): {target_path}")
    
    wb_source = None
    wb_target = None
    total_cells_filled = 0
    
    try:
        logger.info(f"\n加载源文件: {source_file.name}")
        # 源文件用data_only=False: 保留公式和数值（data_only=True会导致公式单元格缓存为None）
        wb_source = openpyxl.load_workbook(source_path, data_only=False)
        logger.info(f"加载目标文件: {target_file.name}")
        wb_target = openpyxl.load_workbook(target_path, data_only=False)
        
        cells_skipped_formula_in_source = 0
        sheets_processed = 0
        
        for sheet_name in wb_source.sheetnames:
            if sheet_name not in wb_target.sheetnames:
                logger.info(f"跳过: 目标文件中无工作表 '{sheet_name}'")
                continue
            
            ws_source = wb_source[sheet_name]
            ws_target = wb_target[sheet_name]
            
            logger.info(f"\n处理工作表: {sheet_name}")
            
            cells_filled = 0
            cells_skipped_formula = 0
            
            for row in range(1, ws_source.max_row + 1):
                for col in range(1, ws_source.max_column + 1):
                    source_cell = ws_source.cell(row=row, column=col)
                    target_cell = ws_target.cell(row=row, column=col)
                    
                    # 跳过目标文件中的公式单元格（保留目标公式不被覆盖）
                    if target_cell.data_type == 'f':
                        cells_skipped_formula += 1
                        continue
                    
                    # 跳过源文件中的公式单元格（不回填公式，只回填数值）
                    if source_cell.data_type == 'f':
                        cells_skipped_formula_in_source += 1
                        continue
                    
                    if source_cell.value is not None:
                        if is_number(source_cell.value):
                            target_cell.value = source_cell.value
                            cells_filled += 1
                            total_cells_filled += 1
            
            logger.info(f"  填充了 {cells_filled} 个单元格")
            logger.info(f"  跳过了 {cells_skipped_formula} 个目标公式单元格")
            sheets_processed += 1
        
        logger.info(f"  (源文件跳过 {cells_skipped_formula_in_source} 个公式单元格)")
        
        logger.info("\n" + "="*80)
        logger.info(f"保存目标文件: {target_file.name}")
        # 原子保存：先写临时文件，成功后替换原文件（P0-2修复：防断电/崩溃损坏底稿）
        tmp_fd, tmp_path = tempfile.mkstemp(suffix='.xlsx', dir=str(target_file.parent))
        os.close(tmp_fd)
        try:
            wb_target.save(tmp_path)
            shutil.move(tmp_path, target_path)  # 原子rename（同分区）
        except Exception:
            Path(tmp_path).unlink(missing_ok=True)
            raise
        logger.info("="*80)
        
        logger.info("\n✅ 数据回填完成!")
        logger.info(f"处理工作表数: {sheets_processed}")
        logger.info(f"填充单元格总数: {total_cells_filled}")
        logger.info(f"目标文件已保存: {target_file}")
        
        return total_cells_filled
    except FileNotFoundError as e:
        logger.error(f"❌ 文件错误: {e}")
        raise
    except PermissionError as e:
        logger.error(f"❌ 权限错误: {e}")
        raise
    except ValueError as e:
        logger.error(f"❌ 参数错误: {e}")
        raise
    except openpyxl.utils.exceptions.InvalidFileException as e:
        logger.error(f"❌ Excel文件格式错误: {e}")
        raise
    except Exception as e:
        logger.error(f"❌ 数据回填失败: {e}")
        import traceback
        traceback.print_exc()
        raise
    finally:
        # 确保工作簿被关闭，避免文件句柄泄漏（P1-12修复）
        if wb_source is not None:
            try:
                wb_source.close()
            except Exception:
                pass
        if wb_target is not None:
            try:
                wb_target.close()
            except Exception:
                pass


if __name__ == "__main__":
    import argparse
    
    parser = argparse.ArgumentParser(description="税金底稿数据回填工具")
    parser.add_argument("--source", "-s", help="源文件路径")
    parser.add_argument("--target", "-t", help="目标文件路径")
    
    args = parser.parse_args()
    
    base_path = Path(__file__).parent.parent
    
    # 如果没有提供参数，使用默认文件名（仅作示例）
    if args.source and args.target:
        source_file = Path(args.source)
        target_file = Path(args.target)
    else:
        # 默认文件名（需要用户根据实际情况修改）
        logger.info("⚠️  警告: 使用默认文件名，建议通过参数指定文件路径")
        logger.info("用法: python fill_tax_worksheet_v2.py --source 源文件.xlsx --target 目标文件.xlsx")
        logger.info()
        source_file = base_path / "税金底稿-源文件.xlsx"
        target_file = base_path / "税金底稿-目标文件.xlsx"
    
    try:
        copy_data_between_workbooks(str(source_file), str(target_file))
    except Exception as e:
        logger.info(f"\n程序终止: {e}")
        exit(1)
