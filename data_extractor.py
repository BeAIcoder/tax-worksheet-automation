#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
动态数据提取模块
从余额表/辅助明细账中按科目名称自动提取税务数据，替代所有硬编码业务数据。

设计原理:
  - 余额表表头在第15-16行（科目编码/科目名称/期初方向/期初本币/本期借方/本期贷方/本年累计借/贷/期末方向/期末本币）
  - 按第2列"科目名称"模糊匹配提取对应行数据
  - 销项税额: 科目名含"销项税额"且不含"转出"，取贷方发生额(C7)
  - 进项税额: 科目名含"进项税额"且不含"转出"，取借方发生额(C6)
  - 进项转出: 科目名含"进项税额转出"，取贷方发生额(C7)
  - 上期留抵: 科目名含"未交增值税"，取期初借方余额(C5, 借方时)
  - 多项目汇总: 同一科目编码在不同项目行有不同余额，需要汇总

税务口径说明（2026-08-04 确认）:
  示例商业管理有限公司（含示例分公司、茶溪、园洲、金湾等核算账簿）
  实为一个经营主体、分账簿核算，缴税义务人为同一法人主体。
  各账簿数据合并后按单一主体口径申报，故合并取数是正确口径，无需分账簿拆分计税。
  本模块按科目编码汇总各账簿行即实现该合并口径（对应"辅助表只取汇总行"逻辑）。

用法:
  from data_extractor import extract_vat_data
  data = extract_vat_data(Path('余额表.xlsx'))
  # 返回: {'销项税额': <float>, '进项税额': <float>, ...}
"""

import openpyxl
from pathlib import Path
from typing import Dict, Optional

# 导入日志模块（替代 print）
try:
    from log_config import get_logger
    logger = get_logger(__name__)
except Exception:
    import logging
    logger = logging.getLogger(__name__)
    logging.basicConfig(level=logging.INFO)


def _find_header_row(ws, max_check: int = 20) -> int:
    """
    定位表头行（含"科目编码"或"科目名称"的行）。
    返回行号，找不到返回0。
    支持两种格式:
    - 本地余额表: C1=科目编码, C2=科目名称
    - BIP导出科目辅助余额表: C1=核算账簿, C2=科目编码, C3=科目名称
    """
    for r in range(1, max_check + 1):
        # 先找C1含"科目编码"（本地格式）
        val = ws.cell(r, 1).value
        if val and '科目编码' in str(val):
            return r
        # 再找C2含"科目编码"（BIP格式: C1=核算账簿, C2=科目编码）
        val2 = ws.cell(r, 2).value
        if val2 and '科目编码' in str(val2):
            return r
    # 兜底: 找含"科目名称"
    for r in range(1, max_check + 1):
        for c in range(1, 4):
            val = ws.cell(r, c).value
            if val and '科目名称' in str(val):
                return r
    return 0


def _detect_bip_format(ws, header_row: int) -> bool:
    """
    检测是否为BIP导出的科目辅助余额表格式。
    BIP格式: C1=核算账簿, C2=科目编码, C3=科目名称, C4=辅助项
    本地格式: C1=科目编码, C2=科目名称
    """
    if header_row == 0:
        return False
    # 检查表头行的列名
    c1 = str(ws.cell(header_row, 1).value or '')
    c2 = str(ws.cell(header_row, 2).value or '')
    # BIP格式: C2=科目编码, C3=科目名称
    if '科目编码' in c2:
        return True
    # BIP格式特征: C1=核算账簿
    if '核算账簿' in c1 or '账簿' in c1:
        return True
    return False


def _read_subject_rows(ws, header_row: int, is_bip: bool = False) -> list:
    """
    读取表头以下的所有数据行。
    返回 [(row_num, 科目编码, 科目名称, 期初方向, 期初本币, 本期借方, 本期贷方, 本年累计借, 本年累计贷, 期末方向, 期末本币), ...]

    is_bip=False (本地格式):
      C1=科目编码, C2=科目名称, C4=期初方向, C5=期初本币, C6=本期借方, C7=本期贷方, C8=本年累计借, C9=本年累计贷
    is_bip=True (BIP格式):
      C1=核算账簿, C2=科目编码, C3=科目名称, C4=辅助项, C5=期初方向, C6=期初本币, C7=本期借方, C8=本期贷方, C9=本年累计借, C10=本年累计贷
    """
    rows = []
    # 从header_row+1开始遍历（不跳过首行），靠code/name都为None的守卫自动跳过空行
    for r in range(header_row + 1, ws.max_row + 1):
        if is_bip:
            # BIP格式: C2=科目编码, C3=科目名称
            code = ws.cell(r, 2).value
            name = ws.cell(r, 3).value
            if code is None and name is None:
                continue
            row_data = (
                r,
                str(code) if code else '',
                str(name) if name else '',
                str(ws.cell(r, 5).value or ''),     # 期初方向
                ws.cell(r, 6).value,                  # 期初本币
                ws.cell(r, 7).value,                  # 本期借方
                ws.cell(r, 8).value,                  # 本期贷方
                ws.cell(r, 9).value,                  # 本年累计借
                ws.cell(r, 10).value,                 # 本年累计贷
                '',                                   # 期末方向（BIP格式可能没有）
                None,                                 # 期末本币
            )
        else:
            # 本地格式: C1=科目编码, C2=科目名称
            code = ws.cell(r, 1).value
            name = ws.cell(r, 2).value
            if code is None and name is None:
                continue
            row_data = (
                r,
                str(code) if code else '',
                str(name) if name else '',
                str(ws.cell(r, 4).value or ''),     # 期初方向
                ws.cell(r, 5).value,                  # 期初本币
                ws.cell(r, 6).value,                  # 本期借方
                ws.cell(r, 7).value,                  # 本期贷方
                ws.cell(r, 8).value,                  # 本年累计借
                ws.cell(r, 9).value,                  # 本年累计贷
                str(ws.cell(r, 10).value or ''),     # 期末方向
                ws.cell(r, 11).value,                 # 期末本币
            )
        rows.append(row_data)
    return rows


def _to_float(val) -> float:
    """
    安全转float，None/空/非数字返回0.0。
    支持千分位逗号(如"1,313,116.34")和负数括号表示法(如"(1,234.56)")。
    与_parse_amount逻辑统一，避免格式不一致导致数据丢失。
    """
    if val is None:
        return 0.0
    if isinstance(val, (int, float)):
        # 排除bool（bool是int的子类）
        if isinstance(val, bool):
            return 0.0
        return float(val)
    s = str(val).strip().replace(',', '').replace('，', '')
    # 处理负数括号表示法 (1,234.56) → -1234.56
    if s.startswith('(') and s.endswith(')'):
        s = '-' + s[1:-1]
    try:
        return float(s)
    except (ValueError, TypeError):
        return 0.0


def _load_balance_worksheet(balance_path: Path) -> tuple:
    """
    加载余额表的工作表，返回 (worksheet, header_row, workbook)。
    调用方使用后需调用wb.close()关闭文件句柄（P1-11修复）。
    优先找"科目辅助余额表"或"余额表"工作表。
    """
    wb = openpyxl.load_workbook(str(balance_path), data_only=True)
    try:
        ws = None
        for name in ['科目辅助余额表', '余额表']:
            if name in wb.sheetnames:
                ws = wb[name]
                break
        if ws is None:
            ws = wb.worksheets[0]
        header_row = _find_header_row(ws)
        return ws, header_row, wb
    except Exception:
        wb.close()
        raise


def _is_journal_format(ws, header_row: int) -> bool:
    """
    检测工作表是否为日记账/明细账格式（而非余额表格式）。
    日记账特征：表头含"日期"/"凭证号"/"摘要"等交易流水列。
    余额表特征：表头含"期初余额"/"本期借方"/"本期贷方"/"期末余额"等汇总列。

    R18修复：02/04月"辅助明细账"文件是日记账格式，被误选为数据源导致全0。
    """
    if header_row == 0:
        return False
    # 检查表头行的所有列，收集列名
    header_texts = []
    for c in range(1, min(ws.max_column + 1, 15)):
        val = ws.cell(header_row, c).value
        if val:
            header_texts.append(str(val))
    header_str = ''.join(header_texts)
    # 日记账格式特征列
    journal_keywords = ['日期', '凭证号', '摘要']
    journal_hits = sum(1 for kw in journal_keywords if kw in header_str)
    # 余额表格式特征列
    balance_keywords = ['期初', '本期借方', '本期贷方', '期末']
    balance_hits = sum(1 for kw in balance_keywords if kw in header_str)
    # 日记账特征>=2 且 余额表特征<2 → 判定为日记账格式
    return journal_hits >= 2 and balance_hits < 2


def _detect_sheet_type(ws, header_row: int, is_bip: bool = False) -> str:
    """
    检测余额表类型:
    - 'auxiliary': 应交税费辅助余额表（辅助项列有值，汇总行辅助项为空）
    - 'full': 全科目余额表（每行是一个项目，没有汇总行概念）

    is_bip=True时:
      BIP格式 C4=辅助项, C3=科目名称
    is_bip=False时:
      本地格式 C3=辅助项或核算账簿
    """
    if is_bip:
        # BIP格式: C4=辅助项
        c4_header = str(ws.cell(header_row, 4).value or '')
        if '辅助' in c4_header:
            return 'auxiliary'
        # 检查数据行C4：如果C4为空的是汇总行 → auxiliary
        empty_c4_count = 0
        total_count = 0
        for r in range(header_row + 1, min(header_row + 50, ws.max_row + 1)):
            c4 = ws.cell(r, 4).value
            total_count += 1
            if c4 is None or str(c4).strip() == '':
                empty_c4_count += 1
        if empty_c4_count > total_count * 0.3:
            return 'auxiliary'
        return 'full'
    else:
        # 本地格式: C3=辅助项或核算账簿
        c3_header = str(ws.cell(header_row, 3).value or '')
        if '辅助' in c3_header:
            return 'auxiliary'
        if '核算' in c3_header or '账簿' in c3_header:
            return 'full'
        # 检查数据行C3
        empty_c3_count = 0
        total_count = 0
        for r in range(header_row + 1, min(header_row + 50, ws.max_row + 1)):
            c3 = ws.cell(r, 3).value
            total_count += 1
            if c3 is None or str(c3).strip() == '':
                empty_c3_count += 1
        if empty_c3_count > total_count * 0.3:
            return 'auxiliary'
        return 'full'


def _find_summary_codes_full(ws, rows: list, aux_col: int) -> set:
    """
    在full类型余额表中，找出哪些科目编码同时存在汇总行(aux为空)和明细行(aux有值)。
    这些编码的汇总行需要跳过，避免重复计数。

    返回需要跳过的 (code, row_num) 集合。
    """
    # 按科目编码分组: code → [(row_num, has_aux), ...]
    code_map = {}
    for row in rows:
        row_num, code, name = row[0], row[1], row[2]
        if not code:
            continue
        aux = ws.cell(row_num, aux_col).value
        has_aux = aux is not None and str(aux).strip() != ''
        if code not in code_map:
            code_map[code] = []
        code_map[code].append((row_num, has_aux))

    # 找出同时有汇总行和明细行的编码
    skip_rows = set()
    for code, entries in code_map.items():
        has_detail = any(h for _, h in entries)
        has_summary = any(not h for _, h in entries)
        if has_detail and has_summary:
            # 该编码有明细行，跳过汇总行
            for row_num, has_aux in entries:
                if not has_aux:
                    skip_rows.add(row_num)
    return skip_rows


def extract_vat_data(balance_path) -> Dict[str, float]:
    """
    从余额表/应交税费辅助余额表中提取增值税相关数据。

    Args:
        balance_path: 余额表文件路径

    Returns:
        dict: {
            '销项税额': float,
            '进项税额': float,
            '进项税额转出': float,
            '上期留抵税额': float,  # = 期初"未交增值税"借方余额
            '本期已交增值税': float,  # 本期"转出未交增值税"贷方发生额
        }
    """
    balance_path = Path(balance_path)
    logger.info(f"📊 提取增值税数据: {balance_path.name}")

    ws, header_row, wb = _load_balance_worksheet(balance_path)
    try:
        # R18修复：检测日记账格式（02/04月辅助明细账是交易流水非余额表）
        if _is_journal_format(ws, header_row):
            logger.warning(f"  ⚠️  该文件是日记账/明细账格式，非余额表格式，无法提取汇总数据")
            logger.warning(f"  请使用余额表或科目辅助余额表（含期初/本期借方/本期贷方列）")
            return {}

        if header_row == 0:
            logger.info("  ❌ 未找到表头行")
            return {}

        # 检测是否为BIP导出格式
        is_bip = _detect_bip_format(ws, header_row)
        logger.info(f"  格式: {'BIP导出' if is_bip else '本地'} (表头行={header_row})")

        rows = _read_subject_rows(ws, header_row, is_bip=is_bip)
        logger.info(f"  读取 {len(rows)} 行科目数据")

        # 销项税额: 科目名含"销项税额"且不含"转出"，取贷方发生额
        # 但同一科目编码有多行（不同项目/辅助项），需要只取最细粒度行（末级科目）
        # 策略: 取科目编码以"22210103"开头的最末级行
        sales_tax = 0.0
        input_tax = 0.0
        input_tax_transfer = 0.0
        carryover = 0.0
        paid_vat = 0.0

        # 检测表类型: auxiliary(辅助余额表) vs full(全科目余额表)
        sheet_type = _detect_sheet_type(ws, header_row, is_bip=is_bip)
        logger.info(f"  表类型: {sheet_type}")

        # full类型: 检测汇总行(辅助项为空且同编码有明细行)以避免重复计数
        aux_col = 4 if is_bip else 3
        skip_rows = set()
        if sheet_type == 'full':
            skip_rows = _find_summary_codes_full(ws, rows, aux_col)
            if skip_rows:
                logger.info(f"  检测到 {len(skip_rows)} 个汇总行(避免重复计数)")

        for row in rows:
            row_num, code, name, dir_begin, bal_begin, debit, credit, cum_debit, cum_credit, _, _ = row

            # full类型: 跳过汇总行（已检测到有明细行的）
            if row_num in skip_rows:
                continue

            # 获取辅助项列: BIP格式C4, 本地格式C3
            aux = ws.cell(row_num, aux_col).value
            is_summary_row = (aux is None or str(aux).strip() == '')
            # 名称最后一段：支持多种分隔符（_ / ＼ ＿ 空格）（P2-4修复：分隔符耦合）
            import re as _re
            name_parts = _re.split(r'[_/\\＿\s]+', name) if name else []
            name_last = name_parts[-1] if name_parts else ''

            # auxiliary表: 只取汇总行(辅助项为空); full表: 汇总行已跳过，剩余行都计数
            use_row = is_summary_row if sheet_type == 'auxiliary' else True

            # BIP导出格式中，本期发生额(C7/C8)可能为None，数据在本年累计列(C9/C10)
            # 取值策略: 本期发生额不为None时用它；为None时取本年累计
            # 注意: 本期发生额为0是有效值，不能当作"无数据"
            # R17修复：原用logger.debug在生产环境(INFO级别)不输出，改为info
            if debit is None and cum_debit is not None and _to_float(cum_debit) != 0:
                logger.info(f"  行{row_num} {name}: 本期借方为空，使用本年累计 {_to_float(cum_debit):.2f}")
            if credit is None and cum_credit is not None and _to_float(cum_credit) != 0:
                logger.info(f"  行{row_num} {name}: 本期贷方为空，使用本年累计 {_to_float(cum_credit):.2f}")
            eff_debit = _to_float(debit) if debit is not None else _to_float(cum_debit)
            eff_credit = _to_float(credit) if credit is not None else _to_float(cum_credit)

            # 销项税额: 编码含22210103 且 名称最后一段为"销项税额"
            if '22210103' in code and name_last == '销项税额':
                if use_row:
                    sales_tax += eff_credit
            # 进项税额: 编码含22210101 且 名称最后一段为"进项税额"
            elif '22210101' in code and name_last == '进项税额':
                if use_row:
                    input_tax += eff_debit
            # 进项税额转出: 编码含22210102 且 名称最后一段含"转出"
            elif '22210102' in code and '转出' in name_last:
                if use_row:
                    input_tax_transfer += eff_credit
            # 未交增值税: 编码含222102 且 名称最后一段为"未交增值税"
            elif '222102' in code and name_last == '未交增值税':
                # 方向匹配放宽：支持"借"/"借方"等变体（P0-1修复：方向字段变体导致留抵漏计）
                if use_row and dir_begin and str(dir_begin).startswith('借'):
                    carryover += _to_float(bal_begin)
            # 转出未交增值税: 编码含22210107 且 名称最后一段含"转出未交"
            elif '22210107' in code and '转出未交' in name_last:
                if use_row:
                    paid_vat += eff_credit

        result = {
            '销项税额': round(sales_tax, 2),
            '进项税额': round(input_tax, 2),
            '进项税额转出': round(input_tax_transfer, 2),
            '上期留抵税额': round(carryover, 2),
            '本期已交增值税': round(paid_vat, 2),
        }

        logger.info(f"  ✅ 销项税额: {result['销项税额']:.2f}")
        logger.info(f"  ✅ 进项税额: {result['进项税额']:.2f}")
        logger.info(f"  ✅ 进项税额转出: {result['进项税额转出']:.2f}")
        logger.info(f"  ✅ 上期留抵税额: {result['上期留抵税额']:.2f}")
        logger.info(f"  ✅ 本期已交增值税: {result['本期已交增值税']:.2f}")

        return result
    finally:
        wb.close()


def extract_additional_tax_data(vat_payable: float, rates: dict = None) -> Dict[str, float]:
    """
    根据增值税应纳税额计算附加税。

    Args:
        vat_payable: 增值税应纳税额
        rates: 税率字典，默认从config.json读取

    Returns:
        dict: {'城市维护建设税': float, '教育费附加': float, '地方教育附加': float, '附加税合计': float}
    """
    if rates is None:
        try:
            from config_manager import get_config_manager
            config = get_config_manager()
            rates = {
                '城市维护建设税': config.get_tax_rate('city_maintenance'),
                '教育费附加': config.get_tax_rate('education'),
                '地方教育附加': config.get_tax_rate('local_education'),
            }
            # get_tax_rate返回-1.0表示未配置，用默认值替换
            defaults = {'城市维护建设税': 0.07, '教育费附加': 0.03, '地方教育附加': 0.02}
            for k, v in rates.items():
                if v < 0:
                    rates[k] = defaults[k]
        except Exception:
            rates = {'城市维护建设税': 0.07, '教育费附加': 0.03, '地方教育附加': 0.02}

    vat_payable = max(vat_payable, 0)  # 增值税为负时不计附加税

    result = {}
    total = 0.0
    for name, rate in rates.items():
        val = round(vat_payable * rate, 2)
        result[name] = val
        total += val
    result['附加税合计'] = round(total, 2)

    logger.info(f"  附加税计算(基于增值税{vat_payable:.2f}):")
    for k, v in result.items():
        logger.info(f"    {k}: {v:.2f}")

    return result


def extract_income_tax_data(financial_report_path=None,
                             profit_total: float = None,
                             tax_adjustment: float = 0,
                             tax_rate: float = None) -> Dict[str, float]:
    """
    提取/计算企业所得税数据。

    Args:
        financial_report_path: 利润表文件路径（可选）
        profit_total: 利润总额（若提供则跳过从文件提取）
        tax_adjustment: 纳税调整额（正数调增，负数调减）
        tax_rate: 税率，默认从config读取（0.25）

    Returns:
        dict: {'利润总额': float, '纳税调整': float, '应纳税所得额': float, '应纳税额': float}
    """
    if tax_rate is None:
        try:
            from config_manager import get_config_manager
            config = get_config_manager()
            tax_rate = config.get_tax_rate('corporate_income_tax')
            # get_tax_rate返回-1.0表示未配置，用默认0.25
            if tax_rate < 0:
                tax_rate = 0.25
        except Exception:
            tax_rate = 0.25

    if profit_total is None and financial_report_path:
        # 从利润表提取利润总额
        # R32修复：文件损坏（如样式表XML非法）时降级为0并警告，不阻断计算流程
        try:
            profit_total = _extract_profit_from_report(financial_report_path)
        except Exception as e:
            logger.warning(f"  ⚠️  利润总额提取失败（{e}），按0处理（需人工核对）")
            profit_total = 0.0

    profit_total = _to_float(profit_total)
    taxable_income = profit_total + tax_adjustment
    tax_amount = max(taxable_income, 0) * tax_rate

    result = {
        '利润总额': round(profit_total, 2),
        '纳税调整': round(tax_adjustment, 2),
        '应纳税所得额': round(taxable_income, 2),
        '应纳税额': round(tax_amount, 2),
    }

    logger.info(f"  企业所得税计算:")
    for k, v in result.items():
        logger.info(f"    {k}: {v:.2f}")

    return result


def _parse_amount(val) -> float:
    """已废弃：请使用_to_float。保留仅为向后兼容（P2-1修复：逻辑已与_to_float统一）。"""
    return _to_float(val)


def _extract_profit_from_report(report_path) -> float:
    """
    从利润表中提取利润总额。
    BIP利润表格式: 左侧R1-R47为项目+本月数+累计数，右侧R1-R47为另一组项目+本月数+累计数
    利润总额在右侧第6列"四、利润总额"行，数值在第7列。
    """
    report_path = Path(report_path)
    if not report_path.exists():
        return 0.0
    wb = openpyxl.load_workbook(str(report_path), data_only=True)
    try:
        ws = wb.worksheets[0]

        for r in range(1, ws.max_row + 1):
            # 检查第1列和第6列
            for col_start in [1, 6]:
                name = str(ws.cell(r, col_start).value or '')
                if '利润总额' in name:
                    # 数值在名称右侧的下一列
                    val = ws.cell(r, col_start + 1).value
                    if val is not None:
                        return _to_float(val)
        return 0.0
    finally:
        wb.close()


def extract_revenue(financial_report_path=None) -> float:
    """
    从利润表提取营业收入（本月数）。
    BIP利润表: "其中：营业收入"在第1列，本月数在第2列。
    """
    if financial_report_path is None:
        return 0.0

    report_path = Path(financial_report_path)
    if not report_path.exists():
        return 0.0

    wb = openpyxl.load_workbook(str(report_path), data_only=True)
    try:
        ws = wb.worksheets[0]

        for r in range(1, ws.max_row + 1):
            # 检查第1列和第6列
            for col_start in [1, 6]:
                name = str(ws.cell(r, col_start).value or '')
                # 精确匹配"营业收入"行（排除"营业成本"、"营业总收入"、"其他营业收入"等）
                if (name.strip() == '营业收入' or
                    name.strip().endswith('其中：营业收入') or
                    '其中：营业收入' in name):
                    val = ws.cell(r, col_start + 1).value
                    if val is not None:
                        return _to_float(val)
        return 0.0
    finally:
        wb.close()


# ── 利润表明细行匹配规则（R32新增，供REL-003利润总额勾稽使用）──
# key → 行名匹配谓词。行名已strip()去首尾空白。
# 与 _extract_revenue_and_profit 共用"左右双栏布局"(col_start in [1,6])扫描逻辑。
INCOME_STATEMENT_ROWS = {
    '营业总收入':     lambda n: '营业总收入' in n,                        # 一、营业总收入
    '营业收入':       lambda n: n == '营业收入' or '其中：营业收入' in n,   # 其中：营业收入
    '营业总成本':     lambda n: '营业总成本' in n,                        # 二、营业总成本
    '营业成本':       lambda n: n == '营业成本' or '其中：营业成本' in n,   # 其中：营业成本
    '税金及附加':     lambda n: '税金及附加' in n,                        # 税金及附加
    '销售费用':       lambda n: n == '销售费用',
    '管理费用':       lambda n: n == '管理费用',
    '研发费用':       lambda n: n == '研发费用',
    '财务费用':       lambda n: n == '财务费用',
    '其他收益':       lambda n: '其他收益' in n and '其中' not in n,      # 加：其他收益
    '投资收益':       lambda n: n.startswith('投资收益'),
    '公允价值变动收益': lambda n: '公允价值变动收益' in n,
    '信用减值损失':   lambda n: '信用减值损失' in n,
    '资产减值损失':   lambda n: '资产减值损失' in n,
    '资产处置收益':   lambda n: '资产处置收益' in n,
    '营业外收入':     lambda n: '营业外收入' in n,
    '营业外支出':     lambda n: '营业外支出' in n,
    '利润总额':       lambda n: '利润总额' in n,                          # 四、利润总额
}


def _extract_income_statement(financial_report_path) -> Dict[str, float]:
    """
    从利润表提取与勾稽相关的明细行（本月数），供REL-003利润总额勾稽使用。

    BIP利润表布局: 左栏R1-R47(项目/本月数/累计数) + 右栏R1-R47(另一组项目/本月数/累计数)，
    与 _extract_revenue_and_profit 相同的双栏扫描逻辑（col_start in [1, 6]）。

    仅返回"确实提取到"的行（缺失行不放入结果dict），使调用方能区分
    "行缺失"与"数值为0"两种情形（REL-003勾稽的前置判断依据）。

    Args:
        financial_report_path: 利润表文件路径（M02）

    Returns:
        dict: {'营业总收入': float, '营业总成本': float, '税金及附加': float, ...}
        文件不存在/不可读时返回{}（调用方按"行缺失"处理）。
    """
    if financial_report_path is None:
        return {}
    report_path = Path(financial_report_path)
    if not report_path.exists():
        return {}

    try:
        wb = openpyxl.load_workbook(str(report_path), data_only=True)
    except Exception as e:
        logger.warning(f"  ⚠️  利润表无法用openpyxl读取（{e}），利润表明细提取为空")
        return {}

    try:
        ws = wb.worksheets[0]
        result: Dict[str, float] = {}
        for r in range(1, ws.max_row + 1):
            for col_start in [1, 6]:
                name = str(ws.cell(r, col_start).value or '').strip()
                if not name:
                    continue
                val = ws.cell(r, col_start + 1).value
                if val is None:
                    continue
                for key, predicate in INCOME_STATEMENT_ROWS.items():
                    if key in result:
                        continue  # 左栏优先，已提取则跳过
                    if predicate(name):
                        result[key] = _to_float(val)
        return result
    finally:
        wb.close()


def _extract_revenue_and_profit(financial_report_path) -> tuple:
    """
    从利润表一次性提取营业收入和利润总额（合并加载，避免重复打开文件）。
    返回 (revenue, profit_total) 元组。
    使用None哨兵避免0.0/负值被后续匹配覆盖（P0-1修复）。
    """
    if financial_report_path is None:
        return 0.0, None
    report_path = Path(financial_report_path)
    if not report_path.exists():
        return 0.0, None

    wb = openpyxl.load_workbook(str(report_path), data_only=True)
    try:
        ws = wb.worksheets[0]

        revenue = None   # None=未找到，0.0或负值是合法值
        profit_total = None

        for r in range(1, ws.max_row + 1):
            for col_start in [1, 6]:
                name = str(ws.cell(r, col_start).value or '').strip()
                if not name:
                    continue
                # 营业收入: 精确匹配（排除"其他营业收入"等）
                if revenue is None and (name == '营业收入' or
                                         name.endswith('其中：营业收入') or
                                         '其中：营业收入' in name):
                    val = ws.cell(r, col_start + 1).value
                    if val is not None:
                        revenue = _to_float(val)
                # 利润总额
                if profit_total is None and '利润总额' in name:
                    val = ws.cell(r, col_start + 1).value
                    if val is not None:
                        profit_total = _to_float(val)
                # 两者都找到则提前退出
                if revenue is not None and profit_total is not None:
                    break
            if revenue is not None and profit_total is not None:
                break

        return revenue if revenue is not None else 0.0, profit_total
    finally:
        wb.close()


def extract_all_tax_data(balance_path, financial_report_path=None) -> Dict[str, float]:
    """
    一键提取全部税务数据（增值税 + 附加税 + 企业所得税）。

    Args:
        balance_path: 余额表/辅助余额表路径
        financial_report_path: 利润表路径（可选，用于提取营业收入和利润总额）

    Returns:
        完整的税务数据dict
    """
    logger.info("=" * 60)
    logger.info("开始提取全部税务数据")
    logger.info("=" * 60)

    # 1. 提取增值税数据
    vat_data = extract_vat_data(balance_path)

    # 2. 计算增值税应纳税额
    # 公式: 销项 - 进项 + 进项转出 - 上期留抵
    # 注意: 本期已交增值税(vat_data['本期已交增值税']，科目22210107"转出未交增值税")
    #   是应交增值税科目内部的结转分录(将应交增值税→未交增值税)，
    #   不改变当期实际应纳税额，故不参与此公式计算。
    #   它是已缴税额的反映，用于"本期应补(退)税额"的二次校验：
    #   本期应补(退) = 应纳税额 - 本期已交增值税
    vat_payable_raw = (vat_data.get('销项税额', 0)
                      - vat_data.get('进项税额', 0)
                      + vat_data.get('进项税额转出', 0)
                      - vat_data.get('上期留抵税额', 0))
    # 应纳税额若为负，表示当期进项大于销项，形成期末留抵
    vat_payable = max(vat_payable_raw, 0)  # 实际应纳税额（负值=0，留抵结转下期）
    carryover_carrying = min(vat_payable_raw, 0)  # 负值表示有留抵，取负后(-carryover_carrying)为正数留抵金额

    # 3. 计算附加税（基于非负的增值税应纳税额）
    add_tax_data = extract_additional_tax_data(vat_payable)

    # 4. 提取营业收入和利润总额（合并为一次加载，避免重复打开利润表）
    profit_total = None
    revenue = 0.0
    if financial_report_path and Path(financial_report_path).exists():
        # R32增强：利润表文件损坏（如04月M02样式XML非法）时降级为空提取，
        #   不阻断整个税金计算流程（原来会抛ValueError导致--all中断）
        try:
            revenue, profit_total = _extract_revenue_and_profit(financial_report_path)
        except Exception as e:
            logger.warning(f"  ⚠️  利润表读取失败（{e}），营业收入/利润总额按缺失处理")
            revenue, profit_total = 0.0, None

    # R32增强：提取利润表明细行（营业总成本/税金及附加/期间费用等），
    #   供REL-003利润总额勾稽使用（data_extractor之前未提取成本费用明细）
    income_stmt = {}
    if financial_report_path and Path(financial_report_path).exists():
        income_stmt = _extract_income_statement(financial_report_path)

    # 5. 计算企业所得税（直接传入已提取的profit_total，避免二次加载）
    income_tax_data = extract_income_tax_data(financial_report_path, profit_total=profit_total)

    # 合并所有数据（派生值独立存放，不污染原始vat_data）
    all_data = {}
    all_data.update(vat_data)                          # 原始增值税科目数据
    all_data.update(add_tax_data)                      # 附加税计算结果
    all_data.update(income_tax_data)                   # 企业所得税计算结果
    all_data['增值税应纳税额'] = round(vat_payable, 2)  # 派生计算值（非负，实际缴纳）
    all_data['增值税净额(含留抵)'] = round(vat_payable_raw, 2)  # 含负值的完整净额
    if carryover_carrying < 0:
        all_data['期末留抵税额'] = round(-carryover_carrying, 2)  # 期末留抵金额（正数）
    # 本期应补(退)税额 = 应纳税额 - 本期已交增值税（用于申报表校验）
    # 注意: "本期已交增值税"来自科目22210107"转出未交增值税"的贷方发生额，
    #   实际是"上期应纳税额在本期缴纳"的金额（科目内部结转: 应交增值税→未交增值税），
    #   而非本期实际现金缴税。此处计算的是"申报口径应补退"，仅供参考校验。
    paid_vat = vat_data.get('本期已交增值税', 0)
    all_data['本期应补退税额'] = round(vat_payable - paid_vat, 2)
    all_data['营业收入'] = round(revenue, 2)             # 从利润表提取
    # R32增强：利润表未提取到"利润总额"行时移除income_tax_data中的0.0占位，
    #   使REL-003能识别"行缺失"而非"利润为0"（诚实跳过而非误判勾稽失败）
    if profit_total is None:
        all_data.pop('利润总额', None)
    # 合并利润表明细行（仅含确实提取到的行）
    for k, v in income_stmt.items():
        if v is not None:
            all_data[k] = round(v, 2)

    logger.info(f"  ✅ 增值税应纳税额: {vat_payable:.2f}" +
                (f"（期末留抵: {-carryover_carrying:.2f}）" if carryover_carrying < 0 else ""))
    if paid_vat > 0:
        logger.info(f"  ℹ️  转出未交增值税(22210107): {paid_vat:.2f}（上期应纳在本期结转缴纳）")
        logger.info(f"  ℹ️  本期应补退(参考): {vat_payable - paid_vat:.2f}")
    logger.info(f"\n{'=' * 60}")
    logger.info("全部税务数据提取完成:")
    for k, v in sorted(all_data.items()):
        logger.info(f"  {k}: {v:,.2f}")
    logger.info("=" * 60)

    return all_data


# ── CLI 测试入口 ──
if __name__ == '__main__':
    import sys

    if len(sys.argv) < 2:
        print("用法: python data_extractor.py <余额表路径> [利润表路径]")
        sys.exit(1)

    balance = sys.argv[1]
    report = sys.argv[2] if len(sys.argv) > 2 else None

    data = extract_all_tax_data(balance, report)
