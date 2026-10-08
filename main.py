#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
税务申报自动化工具 - 统一CLI入口（泛用版）

用法:
  python main.py                          # 自动推断当前月份目录
  python main.py --month-dir ../08        # 指定月份目录
  python main.py --month-dir ../08 --all  # 执行全流程
  python main.py --month-dir ../08 --calc # 仅计算税费
  python main.py --month-dir ../08 --fill # 仅回填底稿
  python main.py --month-dir ../08 --compare  # 仅比对数据

设计原理（参照 07/26Q2财报/fill_report.py 的零硬编码范式）:
  - argparse 参数化，支持 --month-dir 指定任意月份
  - auto_detect() 从目录名或路径自动推断征期
  - file_finder 自动发现数据文件，无需硬编码文件名
  - data_extractor 动态提取税务数据，无需硬编码业务数据
  - 每月零修改复用
"""

import sys
import os
import re
import argparse
import datetime
from pathlib import Path

# 确保能导入同目录模块（放在所有本地import之前）
sys.path.insert(0, str(Path(__file__).parent))

# 导入日志模块（替代 print）
try:
    from log_config import get_logger
    logger = get_logger(__name__)
except Exception:
    import logging
    logger = logging.getLogger(__name__)
    logging.basicConfig(level=logging.INFO)

from file_finder import discover_month_files, auto_detect_month_dir
from data_extractor import extract_all_tax_data
from business_names import COMPANY_SHORT


def auto_detect_period(month_dir, files=None):
    """
    从目录路径或文件名推断征期月份。
    返回 (year, month) 元组，如 (2026, 7)。

    Args:
        month_dir: 月份目录路径
        files: 已发现的文件dict（可选，避免重复调discover_month_files）
    """
    # 从税金底稿文件名解析（最可靠）
    if files is None:
        files = discover_month_files(month_dir)
    ws_path = files.get('税金底稿')
    if ws_path:
        m = re.search(r'(\d{4})\.(\d{1,2})月', ws_path.name)
        if m:
            return int(m.group(1)), int(m.group(2))
        # 12月特有格式: "<公司简称>12月"
        m = re.search(re.escape(COMPANY_SHORT) + r'(\d{1,2})月', ws_path.name)
        if m:
            # 从父目录名推断年份（如"2026年"）
            year = _infer_year_from_path(month_dir)
            period_month = int(m.group(1))
            # 01月目录对应上年12月属期，需-1年（P1-7修复）
            dir_name = Path(month_dir).name
            if re.match(r'^0?1$', dir_name) and period_month == 12:
                year -= 1
            return year, period_month

    # 从目录名推断: 01月目录 → 上月属期
    dir_name = Path(month_dir).name
    if re.match(r'^(0?[1-9]|1[0-2])$', dir_name):
        month_num = int(dir_name)
        # 征期月份 = 目录月份 - 1（如01月目录对应12月属期）
        period_month = month_num - 1 if month_num > 1 else 12
        year = _infer_year_from_path(month_dir)
        # R17修复：1月目录(period_month=12)应对应上年12月，与工作表分支逻辑统一
        if period_month == 12:
            year -= 1
        return year, period_month

    return None, None


def _infer_year_from_path(month_dir) -> int:
    """
    从路径中推断年份。
    优先匹配含"年"后缀的路径部分（如"2026年"），避免误匹配裸数字（如用户名"2019"）。
    """
    p = Path(month_dir)
    # 第一优先：匹配 "YYYY年" 格式（精确，避免裸数字误匹配）
    for part in p.parts:
        m = re.search(r'(\d{4})年', part)
        if m:
            return int(m.group(1))
    # 第二优先：向上找含"YYYY年"的父目录
    for parent in [p] + list(p.parents):
        m = re.search(r'(\d{4})年', parent.name)
        if m:
            return int(m.group(1))
    # 第三优先：路径任意部分的裸"YYYY"（最后手段，限制2000-2100范围避免误匹配）
    for part in p.parts:
        m = re.search(r'(20\d{2})', part)
        if m:
            year = int(m.group(1))
            if 2000 <= year <= 2100:
                return year
    # 最终fallback: 当前年份
    return datetime.datetime.now().year


def _load_previous_sales_tax(month_dir):
    """
    加载上一月份"税金计算结果"文件中的销项税额，供VAT-002历史波动校验使用（R32新增）。

    查找逻辑（按优先级）:
      1. 上一月份目录的 自动化工具/生成的底稿/（按月独立工具目录布局）
      2. 上一月份目录的 生成的底稿/（EXE模式下EXE同级的按月布局）
      3. 当前月份目录的 自动化工具/生成的底稿/（开发模式：所有月份CLI输出共用
         01/自动化工具/生成的底稿，文件名带月份标识防覆盖）
      4. 当前月份目录的 生成的底稿/
      目标文件: 税金计算结果_<上一月label>_*.xlsx（取修改时间最新），读取"销项税额"行

    Returns:
        {'销项税额': float} 或 None（找不到时返回None，VAT-002自动标记"跳过"，不阻断流程）
    """
    month_dir = Path(month_dir)
    label = month_dir.name
    if not re.match(r'^0?[1-9]$|^1[0-2]$', label):
        return None
    num = int(label)
    prev_num = num - 1 if num > 1 else 12
    prev_label = str(prev_num).zfill(len(label))
    parent = month_dir.parent

    # 候选上一月份目录名（优先与当前命名位数一致，如08→07；其次裸数字/补零）
    prev_dirs = [parent / prev_label]
    for l in {str(prev_num), str(prev_num).zfill(2)}:
        d = parent / l
        if d not in prev_dirs:
            prev_dirs.append(d)

    # 搜索目录清单: [上一月/自动化工具/生成的底稿, 上一月/生成的底稿,
    #               当前月/自动化工具/生成的底稿, 当前月/生成的底稿]
    search_dirs = []
    for prev_dir in prev_dirs:
        if prev_dir.is_dir():
            search_dirs.append(prev_dir / '自动化工具' / '生成的底稿')
            search_dirs.append(prev_dir / '生成的底稿')
    search_dirs.append(month_dir / '自动化工具' / '生成的底稿')
    search_dirs.append(month_dir / '生成的底稿')

    seen = set()
    for out_dir in search_dirs:
        if not out_dir.is_dir() or out_dir in seen:
            continue
        seen.add(out_dir)
        files = sorted(out_dir.glob(f'税金计算结果_{prev_label}_*.xlsx'),
                       key=lambda p: p.stat().st_mtime, reverse=True)
        for f in files:
            try:
                import openpyxl
                wb = openpyxl.load_workbook(str(f), data_only=True)
                try:
                    ws = wb.worksheets[0]
                    for r in range(1, ws.max_row + 1):
                        if str(ws.cell(r, 1).value or '').strip() == '销项税额':
                            val = ws.cell(r, 2).value
                            if val is not None:
                                return {'销项税额': float(val)}
                finally:
                    wb.close()
            except Exception:
                continue  # 文件损坏/格式异常时跳过该文件
    return None


class TaxAutomationTool:
    """税务申报自动化工具 - 参数化版本"""

    def __init__(self, month_dir):
        self.month_dir = Path(month_dir)
        if not self.month_dir.is_dir():
            # R18修复：原用sys.exit(1)绕过GUI的except Exception捕获（SystemExit继承BaseException）
            # 改为raise FileNotFoundError，GUI线程能正确捕获并显示错误
            raise FileNotFoundError(f"目录不存在: {self.month_dir}")

        from app_paths import app_dir, get_output_dir
        self.tools_dir = app_dir()
        self.output_dir = get_output_dir()

        # 发现文件
        self.files = discover_month_files(self.month_dir)

        # R32新增: 校验结果暂存（run_tax_calculation写入，run_all/GUI读取）
        self.last_validation = None

        # 推断征期（复用已发现的files，避免重复扫描）
        self.year, self.month = auto_detect_period(self.month_dir, self.files)

        logger.info(f"\n{'='*60}")
        logger.info(f"税务申报自动化工具")
        logger.info(f"{'='*60}")
        logger.info(f"📁 月份目录: {self.month_dir}")
        if self.year and self.month:
            logger.info(f"📅 推断征期: {self.year}年{self.month}月属期")
        logger.info("")

    def run_tax_calculation(self):
        """执行税金计算（从余额表动态提取，零硬编码）"""
        logger.info("=" * 50)
        logger.info("执行税金计算...")
        logger.info("=" * 50)

        # 优先使用应交税费辅助余额表（auxiliary类型，只取汇总行=申报口径）
        # 普通余额表是full类型，会把多项目明细行全部计入（如园洲22355.87），
        # 导致进项税额偏大。辅助表只取汇总行，与税务申报口径一致。
        # R16修复: R15错误改为余额表优先，现已改回应交税费优先
        # R18修复: 应交税费可能是日记账格式(02/04月)，extract_vat_data会返回{}，
        #   需检测并回退到余额表
        balance_path = self.files.get('应交税费') or self.files.get('余额表')
        if balance_path is None:
            logger.error("❌ 未找到余额表或应交税费文件")
            return None

        # R18修复：检测应交税费文件是否为日记账格式，若是则回退到余额表
        from data_extractor import _load_balance_worksheet, _is_journal_format
        if self.files.get('应交税费') and self.files.get('余额表'):
            try:
                ws, hr, wb = _load_balance_worksheet(self.files['应交税费'])
                if _is_journal_format(ws, hr):
                    logger.warning(f"  ⚠️  应交税费文件是日记账格式，回退到余额表")
                    balance_path = self.files['余额表']
                wb.close()
            except Exception:
                pass  # 检测失败时保持原优先级

        # 查找利润表（用于提取营业收入和利润总额）
        report_path = None
        fin_reports = self.files.get('财务报表', [])
        for r in fin_reports:
            if 'M02' in r.name or '利润表' in r.name:
                report_path = r
                break

        # 动态提取全部税务数据
        tax_data = extract_all_tax_data(balance_path, report_path)

        # R31新增: 税务数据自动校验（VAT/ADD/IT/REL规则系统级落地）
        # 校验失败不阻断流程，但打印显式警告并在汇总中体现，报告输出到"生成的底稿"
        from tax_validator import (validate_tax_data, summarize_results,
                                   format_validation_report, export_validation_report)
        month_label = Path(self.month_dir).name  # R31: 提前定义，供校验报告文件名使用
        # R32新增: 自动加载上一月"税金计算结果"中的销项税额作为VAT-002历史基准，
        #   使同比波动校验真正生效（找不到时VAT-002自动"跳过"，不阻断流程）
        history = _load_previous_sales_tax(self.month_dir)
        if history:
            logger.info(f"📊 已加载上月销项税额 {history['销项税额']:,.2f} 作为VAT-002历史基准")
        validation_results = validate_tax_data(tax_data, history=history)
        v_summary = summarize_results(validation_results)
        v_failed = v_summary.get('失败', 0)
        v_high = v_summary.get('高严重度失败', 0)
        if v_failed > 0:
            logger.warning(f"⚠️  数据校验: {v_failed} 条未通过（高严重度 {v_high} 条），需人工复核后再申报")
            for r in validation_results:
                if r['status'] == '失败':
                    logger.warning(f"    ❌ [{r['rule']}] {r['name']}: 实际 {r['actual']}，预期 {r['expected']}")
        else:
            logger.info(f"✅ 数据校验全部通过（{v_summary.get('总规则数', 0)} 条规则）")
        # R32新增: 保存校验结果到self，供 run_all 全流程汇总与 GUI 日志区展示
        self.last_validation = {'results': validation_results, 'summary': v_summary}
        try:
            export_validation_report(validation_results, self.output_dir, month_label)
        except Exception as e:
            logger.warning(f"⚠️  校验报告导出失败: {e}")

        # 导出结果（R22修复：文件名加月份标识，避免同日运行多月份互相覆盖）
        output_name = f"税金计算结果_{month_label}_{datetime.datetime.now().strftime('%Y%m%d')}.xlsx"
        output_path = self.output_dir / output_name

        import pandas as pd
        summary = []
        for key in ['销项税额', '进项税额', '进项税额转出', '上期留抵税额',
                     '增值税应纳税额', '城市维护建设税', '教育费附加',
                     '地方教育附加', '附加税合计', '营业收入', '利润总额',
                     '应纳税所得额', '应纳税额']:
            summary.append({"项目": key, "金额": tax_data.get(key, 0)})

        df = pd.DataFrame(summary)
        with pd.ExcelWriter(output_path, engine='openpyxl') as writer:
            df.to_excel(writer, sheet_name="税金计算汇总", index=False)

        logger.info(f"\n✅ 税金计算完成，输出文件: {output_path}")
        return tax_data

    def run_worksheet_cleaning(self):
        """清空税金底稿数值（保留公式），生成待回填的空白底稿"""
        logger.info("=" * 50)
        logger.info("执行底稿清理...")
        logger.info("=" * 50)

        ws_path = self.files.get('税金底稿')
        if ws_path is None:
            logger.error("❌ 未找到税金底稿文件")
            return None

        from excel_cleaner_v2 import clean_excel_file

        # 生成"已清空"副本
        cleared_name = f"已清空数据{ws_path.name}"
        cleared_path = self.month_dir / cleared_name

        # 检查已清空底稿是否已存在，避免覆盖已回填数据（P1-4修复）
        # R16增强：比对模板mtime，模板更新后自动重新生成
        if cleared_path.exists():
            ws_mtime = ws_path.stat().st_mtime
            cleared_mtime = cleared_path.stat().st_mtime
            if ws_mtime <= cleared_mtime:
                # 模板未更新，安全复用
                logger.info(f"  复用已有已清空底稿（模板未更新）: {cleared_name}")
                self.files['已清空底稿'] = cleared_path
                from file_finder import clear_cache
                clear_cache(self.month_dir)
                return cleared_path
            else:
                # 模板已更新，删除旧的重新生成
                logger.warning(f"  ⚠️  原始底稿模板已更新，重新生成已清空底稿")
                cleared_path.unlink()

        # 复制原文件
        import shutil
        shutil.copy2(str(ws_path), str(cleared_path))
        # R17修复：copy2保留源mtime，若clean前崩溃会复用未清空文件。touch确保mtime更新
        import os as _os
        _os.utime(str(cleared_path), None)  # 更新mtime为当前时间
        logger.info(f"  复制底稿: {ws_path.name} → {cleared_name}")

        # 清空数值
        count = clean_excel_file(str(cleared_path), dry_run=False)
        logger.info(f"✅ 底稿清理完成，清空 {count} 个单元格: {cleared_path}")
        # 更新self.files，避免后续步骤重复清理（P0-3修复）
        self.files['已清空底稿'] = cleared_path
        # 清除文件缓存（新增了已清空底稿文件）
        from file_finder import clear_cache
        clear_cache(self.month_dir)
        return cleared_path

    def run_worksheet_filling(self):
        """从参考文件回填税金底稿数据"""
        logger.info("=" * 50)
        logger.info("执行底稿数据回填...")
        logger.info("=" * 50)

        source_path = self.files.get('税金底稿')
        target_path = self.files.get('已清空底稿')

        # 如果没有已清空底稿，先生成
        if target_path is None:
            logger.info("  未找到已清空底稿，先生成...")
            target_path = self.run_worksheet_cleaning()
            if target_path is None:
                return None

        if source_path is None:
            logger.error("❌ 未找到源税金底稿")
            return None

        from fill_tax_worksheet_v2 import copy_data_between_workbooks
        count = copy_data_between_workbooks(str(source_path), str(target_path))
        logger.info(f"✅ 底稿回填完成，填充 {count} 个单元格: {target_path}")
        return target_path

    def run_comparison(self):
        """比对数据差异"""
        logger.info("=" * 50)
        logger.info("执行数据比对...")
        logger.info("=" * 50)

        from data_comparator import DataComparator
        # 报告输出到生成的底稿目录，避免污染源目录
        comparator = DataComparator(self.month_dir, output_dir=self.output_dir)

        # R16增强：检测Backup目录是否存在，不存在时提示用户（避免比对无意义）
        if not comparator.backup_path.exists():
            logger.warning("⚠️  Backup目录不存在，比对将所有文件标记为'新增'（无基线可比）")
            logger.warning(f"  如需比对，请在 {self.month_dir / 'Backup'} 放置基线文件")

        report = comparator.generate_comparison_report()
        output = comparator.export_report(report)

        logger.info(f"\n=== 比对结果汇总 ===")
        summary = report.get('文件变更汇总', {})
        logger.info(f"总文件数: {summary.get('总文件数', 0)}")
        logger.info(f"未修改: {summary.get('未修改', 0)}")
        logger.info(f"已修改: {summary.get('已修改', 0)}")
        logger.info(f"新增: {summary.get('新增', 0)}")
        logger.info(f"已删除: {summary.get('已删除', 0)}")
        # R29修复：补全"读取失败"统计（原日志遗漏此项）
        failed = summary.get('读取失败', 0)
        if failed:
            logger.info(f"读取失败: {failed}")
        logger.info(f"\n比对报告已生成: {output}")

        return report

    def run_bip_export(self):
        """从BIP导出科目辅助余额表等数据（RPA自动化）"""
        logger.info("=" * 50)
        logger.info("执行BIP数据导出...")
        logger.info("=" * 50)

        try:
            from bip_exporter import load_config, export_data
            config = load_config()
            month_name = Path(self.month_dir).name
            # R16修复：传入完整month_dir路径，避免export_data用BASE_DIR重建路径不一致
            export_data(config, month_name, month_dir_override=self.month_dir)
            # 导出后清除缓存并重新发现文件（新增了导出文件）
            from file_finder import clear_cache
            clear_cache(self.month_dir)
            self.files = discover_month_files(self.month_dir)
            logger.info("✅ BIP数据导出完成")
            return True
        except Exception as e:
            logger.warning(f"⚠️  BIP导出失败（可能缺少playwright或配置错误）: {e}")
            logger.info("  可手动运行: python bip_exporter.py --month " + Path(self.month_dir).name)
            return False

    def run_all(self):
        """执行全流程，每步检查返回值，关键步骤失败则中止"""
        logger.info(f"执行时间: {datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")

        results = {'bip_export': None, 'tax_data': None,
                   'cleared_worksheet': None, 'filled_worksheet': None,
                   'comparison': None, 'validation': None,
                   'success': True, 'errors': []}

        # 步骤0: BIP数据导出（可选，失败不阻塞后续）
        results['bip_export'] = self.run_bip_export()
        logger.info("")

        # 步骤1: 税金计算（关键步骤 — 失败则中止）
        tax_data = self.run_tax_calculation()
        if tax_data is None:
            results['success'] = False
            results['errors'].append('税金计算失败（未找到余额表或提取失败）')
            logger.error("❌ 税金计算失败，中止后续步骤")
            self._print_summary(results)
            return results
        results['tax_data'] = tax_data
        # R32新增: 校验结果进入全流程汇总（run_tax_calculation内已执行校验并写入self.last_validation）
        results['validation'] = getattr(self, 'last_validation', None)
        logger.info("")

        # 步骤2: 底稿清理（关键步骤 — 失败则中止回填）
        cleared = self.run_worksheet_cleaning()
        if cleared is None:
            results['success'] = False
            results['errors'].append('底稿清理失败（未找到税金底稿文件）')
            logger.error("❌ 底稿清理失败，中止后续步骤")
            self._print_summary(results)
            return results
        results['cleared_worksheet'] = cleared
        logger.info("")

        # 步骤3: 底稿回填
        filled = self.run_worksheet_filling()
        if filled is None:
            results['success'] = False
            results['errors'].append('底稿回填失败')
            logger.warning("⚠️  底稿回填失败，继续执行数据比对")
        else:
            results['filled_worksheet'] = filled
        logger.info("")

        # 步骤4: 数据比对（非关键，失败不中止）
        try:
            report = self.run_comparison()
            results['comparison'] = report
        except Exception as e:
            results['errors'].append(f'数据比对失败: {e}')
            logger.warning(f"⚠️  数据比对失败: {e}")

        self._print_summary(results)
        return results

    def _print_summary(self, results):
        """打印最终汇总，反映真实成功/失败状态"""
        logger.info("\n" + "=" * 60)
        if results['success']:
            logger.info("✅ 所有任务执行完成!")
        else:
            logger.error("❌ 部分任务失败，详情见上方日志")
        logger.info("=" * 60)
        if results['tax_data']:
            td = results['tax_data']
            logger.info(f"  增值税应纳税额: {td.get('增值税应纳税额', 0):,.2f}")
            logger.info(f"  附加税合计: {td.get('附加税合计', 0):,.2f}")
        # R32新增: 校验汇总进入全流程结果展示（VAT/ADD/IT/REL规则）
        validation = results.get('validation')
        if validation and validation.get('summary'):
            v = validation['summary']
            v_failed = v.get('失败', 0)
            v_high = v.get('高严重度失败', 0)
            logger.info(f"  数据校验: 共{v.get('总规则数', 0)}条规则，"
                        f"通过{v.get('通过', 0)}/失败{v_failed}/跳过{v.get('跳过', 0)}")
            if v_failed > 0:
                logger.warning(f"  ⚠️ 校验未通过 {v_failed} 条（高严重度 {v_high} 条），"
                               "请查看 生成的底稿/税金校验报告_*.xlsx 逐条复核")
        if results['errors']:
            logger.info(f"  问题列表:")
            for err in results['errors']:
                logger.info(f"    - {err}")


def main():
    parser = argparse.ArgumentParser(
        description='税务申报自动化工具（泛用版）',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例:
  python main.py                          # 自动推断当前月份
  python main.py --month-dir ../08        # 指定8月目录
  python main.py --month-dir ../08 --all  # 执行全流程（含BIP导出）
  python main.py --month-dir ../08 --calc # 仅计算税费
  python main.py --month-dir ../08 --export # 仅BIP导出
  python main.py --month-dir ../08 --clean # 仅清理底稿
  python main.py --month-dir ../08 --fill  # 仅回填底稿
  python main.py --month-dir ../08 --compare  # 仅比对数据
  python main.py --check                  # 系统健康检查
        """)
    parser.add_argument('--month-dir', '-m',
                        help='月份目录路径（默认自动推断）')
    parser.add_argument('--all', '-a', action='store_true',
                        help='执行所有自动化任务（含BIP导出→计算→清理→回填→比对）')
    parser.add_argument('--calc', '-c', action='store_true',
                        help='仅计算税费')
    parser.add_argument('--export', '-e', action='store_true',
                        help='仅BIP数据导出（RPA自动化）')
    parser.add_argument('--clean', action='store_true',
                        help='仅清理税金底稿（清空数值保留公式）')
    parser.add_argument('--fill', '-f', action='store_true',
                        help='仅回填税金底稿')
    parser.add_argument('--compare', action='store_true',
                        help='仅比对数据')
    parser.add_argument('--check', action='store_true',
                        help='系统健康检查')

    args = parser.parse_args()

    # 确定月份目录
    month_dir = args.month_dir
    if month_dir is None:
        month_dir = auto_detect_month_dir()
    if month_dir is None:
        logger.error("❌ 无法推断月份目录，请用 --month-dir 指定")
        logger.info("示例: python main.py --month-dir ../08")
        sys.exit(1)

    # 系统检查（不需要月份目录）
    if args.check:
        from system_checker import SystemChecker
        checker = SystemChecker()
        checker.run_all_checks()
        return

    tool = TaxAutomationTool(month_dir)

    if args.all:
        tool.run_all()
    elif args.calc:
        tool.run_tax_calculation()
    elif args.export:
        tool.run_bip_export()
    elif args.clean:
        tool.run_worksheet_cleaning()
    elif args.fill:
        tool.run_worksheet_filling()
    elif args.compare:
        tool.run_comparison()
    else:
        logger.info("请指定要执行的命令，使用 --help 查看帮助")
        logger.info("\n示例:")
        logger.info("  python main.py --month-dir ../08 --all        # 执行所有任务")
        logger.info("  python main.py --month-dir ../08 --calc       # 仅计算税费")
        logger.info("  python main.py --month-dir ../08 --export     # 仅BIP导出")
        logger.info("  python main.py --month-dir ../08 --clean     # 仅清理底稿")
        logger.info("  python main.py --month-dir ../08 --fill       # 仅回填底稿")
        logger.info("  python main.py --month-dir ../08 --compare    # 仅比对数据")


if __name__ == "__main__":
    main()
