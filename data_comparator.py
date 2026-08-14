#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
数据比对与差异分析工具
用于比对更正申报前后的数据差异，生成差异报告
"""

import pandas as pd
import os
import shutil
import tempfile
from datetime import datetime
from pathlib import Path
import json
import hashlib
import sys

# 确保能导入同目录模块（放在所有本地import之前）
sys.path.insert(0, str(Path(__file__).parent))

# 导入日志
try:
    from log_config import get_logger
    logger = get_logger(__name__)
except Exception:
    import logging
    logger = logging.getLogger(__name__)
    logging.basicConfig(level=logging.INFO)

# 排除的目录（比对时不扫描这些目录，避免噪音）
_EXCLUDED_DIRS = {'Backup', 'test', '.git', '生成的底稿', '__pycache__',
                  '.arts', '.codeartsdoer', 'archive', '.qoder'}


def _is_excluded(rel_path: Path) -> bool:
    """检查相对路径是否包含被排除的目录"""
    return any(part in _EXCLUDED_DIRS for part in rel_path.parts)


class DataComparator:
    def __init__(self, base_path, output_dir=None):
        """
        Args:
            base_path: 要比对的源目录
            output_dir: 报告输出目录（默认为base_path下的"生成的底稿"子目录，
                        避免报告文件污染源目录被后续比对误判为新增文件）
        """
        self.base_path = Path(base_path)
        self.backup_path = self.base_path / "Backup"
        self.comparison_results = []
        # 报告输出到独立目录，避免污染源目录
        if output_dir is None:
            self.output_dir = self.base_path / "生成的底稿"
        else:
            self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)
    
    def calculate_file_hash(self, file_path):
        """
        计算文件的SHA256哈希值

        Args:
            file_path: 文件路径

        Returns:
            文件的SHA256哈希值（十六进制字符串），如果文件不存在或读取失败返回None
        """
        if not os.path.exists(file_path):
            return None
        # 使用SHA256替代MD5，更安全
        hash_sha256 = hashlib.sha256()
        try:
            with open(file_path, "rb") as f:
                for chunk in iter(lambda: f.read(4096), b""):
                    hash_sha256.update(chunk)
            return hash_sha256.hexdigest()
        except (FileNotFoundError, PermissionError, OSError) as e:
            # TOCTOU防护: 文件可能在glob和读取之间被删除/锁定
            logger.warning(f"文件哈希计算失败: {file_path} ({e})")
            return None
    
    def compare_files_by_hash(self):
        results = []
        # 排除噪音目录，避免将Backup/生成的底稿/test等目录的文件计入比对
        source_files = [f for f in self.base_path.glob("**/*")
                        if f.is_file() and not _is_excluded(f.relative_to(self.base_path))]
        if not self.backup_path.exists():
            logger.warning(f"备份目录不存在: {self.backup_path}，所有文件将被标记为新增")
            backup_files = []
        else:
            backup_files = [f for f in self.backup_path.glob("**/*")
                           if f.is_file() and not _is_excluded(f.relative_to(self.backup_path))]

        source_map = {f.relative_to(self.base_path): f for f in source_files}
        backup_map = {f.relative_to(self.backup_path): f for f in backup_files} if self.backup_path.exists() else {}
        
        all_files = set(source_map.keys()) | set(backup_map.keys())
        
        for rel_path in sorted(all_files):
            source_file = source_map.get(rel_path)
            backup_file = backup_map.get(rel_path)

            source_hash = self.calculate_file_hash(source_file) if source_file else None
            backup_hash = self.calculate_file_hash(backup_file) if backup_file else None

            status = "相同"
            if source_file and not backup_file:
                status = "新增"
            elif backup_file and not source_file:
                status = "已删除"
            elif source_hash is None or backup_hash is None:
                # 文件存在但哈希读取失败（TOCTOU/文件锁定），标记为"读取失败"而非"已修改"（P1-2修复）
                status = "读取失败"
            elif source_hash != backup_hash:
                status = "已修改"
            
            results.append({
                "文件路径": str(rel_path),
                "源文件状态": status,
                "备份文件状态": status,
                "是否一致": status == "相同"
            })
        
        return results
    
    def compare_excel_data(self, original_file, revised_file):
        result = {
            "原文件": str(original_file),
            "修订文件": str(revised_file),
            "工作表对比": [],
            "数据差异": []
        }
        
        try:
            original_sheets = pd.read_excel(original_file, sheet_name=None)
            revised_sheets = pd.read_excel(revised_file, sheet_name=None)
            
            all_sheets = set(original_sheets.keys()) | set(revised_sheets.keys())
            
            for sheet_name in all_sheets:
                orig_sheet = original_sheets.get(sheet_name)
                rev_sheet = revised_sheets.get(sheet_name)
                
                sheet_comparison = {
                    "工作表名称": sheet_name,
                    "原文件存在": orig_sheet is not None,
                    "修订文件存在": rev_sheet is not None,
                    "行数差异": 0,
                    "列数差异": 0,
                    "数据差异": False
                }
                
                if orig_sheet is not None and rev_sheet is not None:
                    sheet_comparison["行数差异"] = len(rev_sheet) - len(orig_sheet)
                    sheet_comparison["列数差异"] = len(rev_sheet.columns) - len(orig_sheet.columns)
                    
                    try:
                        diff = orig_sheet.compare(rev_sheet)
                        sheet_comparison["数据差异"] = len(diff) > 0
                    except Exception:
                        sheet_comparison["数据差异"] = not orig_sheet.equals(rev_sheet)
                
                result["工作表对比"].append(sheet_comparison)
        
        except Exception as e:
            result["错误"] = str(e)
        
        return result
    
    def generate_comparison_report(self):
        file_comparison = self.compare_files_by_hash()

        # 对已修改的xlsx文件做内容级比对
        excel_diffs = []
        for f in file_comparison:
            if f["源文件状态"] == "已修改" and f["文件路径"].endswith('.xlsx'):
                orig_path = self.backup_path / f["文件路径"]
                rev_path = self.base_path / f["文件路径"]
                if orig_path.exists() and rev_path.exists():
                    diff = self.compare_excel_data(orig_path, rev_path)
                    diff["文件路径"] = f["文件路径"]
                    excel_diffs.append(diff)

        report = {
            "比对时间": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "源目录": str(self.base_path),
            "备份目录": str(self.backup_path),
            "文件变更汇总": {
                "总文件数": len(file_comparison),
                "未修改": sum(1 for f in file_comparison if f["是否一致"]),
                "已修改": sum(1 for f in file_comparison if f["源文件状态"] == "已修改"),
                "新增": sum(1 for f in file_comparison if f["源文件状态"] == "新增"),
                "已删除": sum(1 for f in file_comparison if f["源文件状态"] == "已删除"),
                "读取失败": sum(1 for f in file_comparison if f["源文件状态"] == "读取失败")
            },
            "文件详情": file_comparison,
            "Excel内容差异": excel_diffs
        }

        return report
    
    def export_report(self, report, output_name=None):
        if output_name is None:
            output_name = f"比对报告_{datetime.now().strftime('%Y%m%d_%H%M%S')}.xlsx"

        # 报告输出到独立目录，避免污染源目录
        output_path = self.output_dir / output_name
        # R29 P0修复：原子保存，与excel_cleaner/fill_tax_worksheet保持一致
        self.output_dir.mkdir(parents=True, exist_ok=True)
        tmp_fd, tmp_path = tempfile.mkstemp(suffix='.xlsx', dir=str(self.output_dir))
        os.close(tmp_fd)
        try:
            with pd.ExcelWriter(tmp_path, engine='openpyxl') as writer:
                # R29 P1修复：汇总表补全"读取失败"列
                summary_df = pd.DataFrame([{
                    "比对时间": report["比对时间"],
                    "总文件数": report["文件变更汇总"]["总文件数"],
                    "未修改": report["文件变更汇总"]["未修改"],
                    "已修改": report["文件变更汇总"]["已修改"],
                    "新增": report["文件变更汇总"]["新增"],
                    "已删除": report["文件变更汇总"]["已删除"],
                    "读取失败": report["文件变更汇总"].get("读取失败", 0)
                }])
                summary_df.to_excel(writer, sheet_name="汇总", index=False)
                
                details_df = pd.DataFrame(report["文件详情"])
                details_df.to_excel(writer, sheet_name="文件详情", index=False)
                
                modified_files = [f for f in report["文件详情"] if f["源文件状态"] == "已修改"]
                if modified_files:
                    modified_df = pd.DataFrame(modified_files)
                    modified_df.to_excel(writer, sheet_name="已修改文件", index=False)
            shutil.move(tmp_path, str(output_path))  # 原子rename（同分区）
        except Exception:
            Path(tmp_path).unlink(missing_ok=True)
            raise
        return output_path

def main():
    # 使用当前脚本所在目录的父目录作为默认路径
    base_path = Path(__file__).parent.parent
    comparator = DataComparator(base_path)
    
    report = comparator.generate_comparison_report()
    
    output_file = comparator.export_report(report)
    logger.info(f"比对报告已生成: {output_file}")
    
    logger.info("\n=== 比对结果汇总 ===")
    logger.info(f"总文件数: {report['文件变更汇总']['总文件数']}")
    logger.info(f"未修改: {report['文件变更汇总']['未修改']}")
    logger.info(f"已修改: {report['文件变更汇总']['已修改']}")
    logger.info(f"新增: {report['文件变更汇总']['新增']}")
    logger.info(f"已删除: {report['文件变更汇总']['已删除']}")
    
    return report

if __name__ == "__main__":
    main()
