# -*- coding: utf-8 -*-
"""
税务数据自动校验模块（R31新增）
将《校验规则说明.md》中的 VAT/ADD/IT/REL 规则落地为系统级自动校验，
实际运行时自动拦截异常数据，输出校验报告。

设计原理:
  - 输入: data_extractor.extract_all_tax_data() 返回的 tax_data 字典
  - 输出: 校验结果列表，每条含 {rule, name, severity, status, actual, expected, message}
  - 阈值从 config.json 的 validation.thresholds 段读取，缺省用规则说明文档默认值（零硬编码）
  - 高严重度失败只警告不阻断申报流程，但校验报告显性标注"需人工复核"
  - 数据不足时标记"跳过"而非误报失败（如营业收入为0时比率规则无意义）

用法:
  from tax_validator import validate_tax_data, summarize_results, export_validation_report
  results = validate_tax_data(tax_data)
  summary = summarize_results(results)
  export_validation_report(results, output_dir, month_label)

税务口径说明（2026-08-04 确认）:
  示例商业管理有限公司（含示例分公司、茶溪、园洲、金湾等核算账簿）
  实为一个经营主体、分账簿核算，缴税义务人为同一法人主体，
  各账簿数据合并后按单一主体口径申报，故合并取数是正确口径，无需分账簿拆分计税。
"""

import sys
from pathlib import Path
from typing import Dict, List, Optional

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

from data_extractor import _to_float


# ── 默认阈值（与《校验规则说明.md》一致，可被 config.json 覆盖）──
DEFAULT_THRESHOLDS = {
    "sales_revenue_ratio_min": 0.05,    # VAT-003 销项/收入比下限 5%
    "sales_revenue_ratio_max": 0.15,    # VAT-003 销项/收入比上限 15%
    "input_sales_ratio_max": 1.5,       # VAT-005 进项/销项比上限 1.5
    "vat_burden_min": 0.01,             # VAT-009 增值税税负率下限 1%
    "vat_burden_max": 0.05,             # VAT-009 增值税税负率上限 5%
    "composite_burden_min": 0.012,      # ADD-005 综合税负率下限 1.2%
    "composite_burden_max": 0.06,       # ADD-005 综合税负率上限 6%
    "history_variance": 0.30,           # VAT-002 销项税额历史波动容忍 ±30%
}


def _load_thresholds() -> Dict[str, float]:
    """从config.json加载校验阈值，失败或未配置时用规则说明文档默认值。"""
    try:
        from config_manager import get_config_manager
        config = get_config_manager()
        user = config.get('validation.thresholds', {}) or {}
        thresholds = dict(DEFAULT_THRESHOLDS)
        for k, v in user.items():
            try:
                thresholds[k] = float(v)
            except (ValueError, TypeError):
                continue
        return thresholds
    except Exception:
        return dict(DEFAULT_THRESHOLDS)


def _load_tolerance() -> float:
    """从config.json加载勾稽容差（默认0.01）。"""
    try:
        from config_manager import get_config_manager
        tol = get_config_manager().get('validation.tolerance', 0.01)
        return float(tol) if tol else 0.01
    except Exception:
        return 0.01


def _load_rates() -> Dict[str, float]:
    """从config.json加载附加税/所得税税率（用于ADD-001~003、IT-007校验）。"""
    try:
        from config_manager import get_config_manager
        config = get_config_manager()
        rates = {
            "城市维护建设税": config.get_tax_rate('city_maintenance'),
            "教育费附加": config.get_tax_rate('education'),
            "地方教育附加": config.get_tax_rate('local_education'),
            "企业所得税": config.get_tax_rate('corporate_income_tax'),
        }
        # 未配置(-1.0)用法定默认值（与data_extractor/tax_calculator一致）
        defaults = {"城市维护建设税": 0.07, "教育费附加": 0.03,
                    "地方教育附加": 0.02, "企业所得税": 0.25}
        for k, v in rates.items():
            if v < 0:
                rates[k] = defaults[k]
        return rates
    except Exception:
        return {"城市维护建设税": 0.07, "教育费附加": 0.03,
                "地方教育附加": 0.02, "企业所得税": 0.25}


def _ratio(val: float, denom: float) -> Optional[float]:
    """计算比率，分母<=0时返回None（无法判定，调用方标记跳过）。"""
    if denom is None or _to_float(denom) <= 0:
        return None
    return _to_float(val) / _to_float(denom)


def _compute_profit_articulation(tax_data: Dict) -> float:
    """
    按利润表勾稽公式计算利润总额的勾稽值（REL-003使用）。

    勾稽链路（与BIP M02利润表行结构一致）:
      营业利润 = 营业总收入 - 营业总成本 + 其他收益 + 投资收益 + 公允价值变动收益
               + 信用减值损失 + 资产减值损失 + 资产处置收益
      利润总额 = 营业利润 + 营业外收入 - 营业外支出

    无"营业总成本"汇总行时，由明细行拼装成本侧:
      营业成本 + 税金及附加 + 销售费用 + 管理费用 + 研发费用 + 财务费用

    注: BIP利润表中"营业外支出/减值损失"等损失项以负数填列（损失以"-"号填列），
    直接累加即可，符号约定与利润表一致，勾稽自洽。
    """
    def _v(key):
        return _to_float(tax_data.get(key))

    gross_revenue = _v('营业总收入')
    if gross_revenue == 0:
        gross_revenue = _v('营业收入')
    total_cost = _v('营业总成本')
    if total_cost == 0:
        total_cost = (_v('营业成本') + _v('税金及附加') + _v('销售费用')
                      + _v('管理费用') + _v('研发费用') + _v('财务费用'))
    operating = gross_revenue - total_cost
    for k in ['其他收益', '投资收益', '公允价值变动收益', '信用减值损失',
              '资产减值损失', '资产处置收益', '营业外收入']:
        operating += _v(k)
    operating -= _v('营业外支出')
    return round(operating, 2)


def _make(rule, name, severity, status, actual=None, expected=None, message=''):
    """构造一条校验结果记录。"""
    return {
        'rule': rule,
        'name': name,
        'severity': severity,   # 高/中（高=必须人工复核，对应规则说明）
        'status': status,       # 通过/失败/跳过
        'actual': actual,
        'expected': expected,
        'message': message,
    }


def validate_tax_data(tax_data: Dict, rates: Optional[Dict] = None,
                      thresholds: Optional[Dict] = None,
                      tolerance: Optional[float] = None,
                      history: Optional[Dict] = None) -> List[Dict]:
    """
    校验税务数据，返回校验结果列表。

    Args:
        tax_data: extract_all_tax_data() 返回的数据字典
        rates: 税率字典（可选，默认从config.json读取）
        thresholds: 阈值字典（可选，默认从config.json读取）
        tolerance: 勾稽容差（可选，默认从config.json读取）
        history: 历史数据字典（可选，如 {'销项税额': 250000.0}，用于VAT-002）

    Returns:
        校验结果列表，每条: {rule, name, severity, status, actual, expected, message}
    """
    rates = rates or _load_rates()
    thresholds = thresholds or _load_thresholds()
    tol = tolerance if tolerance is not None else _load_tolerance()

    # ── 提取关键数据（统一转float，兼容字符串）──
    sales = _to_float(tax_data.get('销项税额'))
    input_tax = _to_float(tax_data.get('进项税额'))
    transfer = _to_float(tax_data.get('进项税额转出'))
    carryover = _to_float(tax_data.get('上期留抵税额'))
    revenue = _to_float(tax_data.get('营业收入'))
    vat_payable = _to_float(tax_data.get('增值税应纳税额'))
    vat_net = _to_float(tax_data.get('增值税净额(含留抵)', tax_data.get('增值税应纳税额')))
    city = _to_float(tax_data.get('城市维护建设税'))
    edu = _to_float(tax_data.get('教育费附加'))
    local_edu = _to_float(tax_data.get('地方教育附加'))
    add_total = _to_float(tax_data.get('附加税合计'))
    profit = _to_float(tax_data.get('利润总额'))
    taxable = _to_float(tax_data.get('应纳税所得额'))
    income_tax = _to_float(tax_data.get('应纳税额'))

    results: List[Dict] = []

    # ── VAT-001 销项税额非负（高）──
    if sales < 0:
        results.append(_make('VAT-001', '销项税额非负检查', '高', '失败',
                             sales, '>= 0', '销项税额为负，需核查红字发票或取数错误'))
    else:
        results.append(_make('VAT-001', '销项税额非负检查', '高', '通过', sales, '>= 0'))

    # ── VAT-002 销项税额合理性（历史±30%，中）──
    if history and history.get('销项税额') is not None:
        hist_sales = _to_float(history.get('销项税额'))
        variance = (sales - hist_sales) / hist_sales if hist_sales != 0 else 1.0
        limit = _to_float(thresholds.get('history_variance', 0.30))
        if abs(variance) > limit:
            results.append(_make('VAT-002', '销项税额合理性检查（同比历史）', '中', '失败',
                                 round(variance * 100, 2), f'波动 ±{limit*100:.0f}% 以内',
                                 f'销项税额环比波动 {variance*100:.1f}%，超出 ±{limit*100:.0f}% 容忍区间'))
        else:
            results.append(_make('VAT-002', '销项税额合理性检查（同比历史）', '中', '通过',
                                 round(variance * 100, 2), f'波动 ±{limit*100:.0f}% 以内'))
    else:
        results.append(_make('VAT-002', '销项税额合理性检查（同比历史）', '中', '跳过',
                             None, '需传入 history={"销项税额": ...}', '未提供历史数据，跳过历史波动校验'))

    # ── VAT-003 销项与收入匹配 5%-15%（高）──
    ratio = _ratio(sales, revenue)
    if ratio is None:
        results.append(_make('VAT-003', '销项与收入匹配检查', '高', '跳过',
                             None, '5%-15%', '营业收入为0或缺失，无法判定（检查未开票收入/免税收入）'))
    else:
        lo = _to_float(thresholds.get('sales_revenue_ratio_min', 0.05))
        hi = _to_float(thresholds.get('sales_revenue_ratio_max', 0.15))
        if not (lo <= ratio <= hi):
            results.append(_make('VAT-003', '销项与收入匹配检查', '高', '失败',
                                 round(ratio * 100, 2), f'{lo*100:.0f}%-{hi*100:.0f}%',
                                 f'销项/收入比 {ratio*100:.2f}% 超出 {lo*100:.0f}%-{hi*100:.0f}% 区间，'
                                 '需检查未开票收入/免税收入或适用税率'))
        else:
            results.append(_make('VAT-003', '销项与收入匹配检查', '高', '通过',
                                 round(ratio * 100, 2), f'{lo*100:.0f}%-{hi*100:.0f}%'))

    # ── VAT-004 进项税额非负（高）──
    if input_tax < 0:
        results.append(_make('VAT-004', '进项税额非负检查', '高', '失败',
                             input_tax, '>= 0', '进项税额为负，需核查红字发票或取数错误'))
    else:
        results.append(_make('VAT-004', '进项税额非负检查', '高', '通过', input_tax, '>= 0'))

    # ── VAT-005 进项税额合理性 进项<=销项×1.5（中）──
    input_limit = sales * _to_float(thresholds.get('input_sales_ratio_max', 1.5))
    if input_tax > input_limit:
        results.append(_make('VAT-005', '进项税额合理性检查', '中', '失败',
                             input_tax, f'<= 销项×{thresholds.get("input_sales_ratio_max", 1.5)} ({input_limit:.2f})',
                             '进项税额明显大于销项税额，需核实大额进项发票真实性'))
    else:
        results.append(_make('VAT-005', '进项税额合理性检查', '中', '通过',
                             input_tax, f'<= 销项×{thresholds.get("input_sales_ratio_max", 1.5)}'))

    # ── VAT-007/REL-001 应纳税额计算勾稽（高）──
    expected_net = sales - input_tax + transfer - carryover
    if abs(vat_net - expected_net) > tol:
        results.append(_make('VAT-007', '应纳税额计算勾稽', '高', '失败',
                             round(vat_net, 2), f'= 销项-进项+转出-留抵 ({expected_net:.2f})',
                             f'增值税净额 {vat_net:.2f} 与勾稽值 {expected_net:.2f} 不一致'))
        results.append(_make('REL-001', '增值税计算勾稽关系', '高', '失败',
                             round(vat_net, 2), f'= 销项-进项+转出-留抵 ({expected_net:.2f})'))
    else:
        results.append(_make('VAT-007', '应纳税额计算勾稽', '高', '通过',
                             round(vat_net, 2), f'= 销项-进项+转出-留抵 ({expected_net:.2f})'))
        results.append(_make('REL-001', '增值税计算勾稽关系', '高', '通过',
                             round(vat_net, 2), f'= 销项-进项+转出-留抵 ({expected_net:.2f})'))

    # ── VAT-009 增值税税负率 1%-5%（中）──
    burden = _ratio(vat_payable, revenue)
    if burden is None:
        results.append(_make('VAT-009', '增值税税负率检查', '中', '跳过',
                             None, '1%-5%', '营业收入为0或缺失，无法判定'))
    else:
        lo = _to_float(thresholds.get('vat_burden_min', 0.01))
        hi = _to_float(thresholds.get('vat_burden_max', 0.05))
        if not (lo <= burden <= hi):
            results.append(_make('VAT-009', '增值税税负率检查', '中', '失败',
                                 round(burden * 100, 2), f'{lo*100:.0f}%-{hi*100:.0f}%',
                                 f'增值税税负率 {burden*100:.2f}% 超出 {lo*100:.0f}%-{hi*100:.0f}% 区间'))
        else:
            results.append(_make('VAT-009', '增值税税负率检查', '中', '通过',
                                 round(burden * 100, 2), f'{lo*100:.0f}%-{hi*100:.0f}%'))

    # ── ADD-001~003 附加税税率检查（高）──
    add_checks = [
        ('ADD-001', '城市维护建设税税率检查', '城市维护建设税', city, rates.get('城市维护建设税', 0.07)),
        ('ADD-002', '教育费附加税率检查', '教育费附加', edu, rates.get('教育费附加', 0.03)),
        ('ADD-003', '地方教育附加税率检查', '地方教育附加', local_edu, rates.get('地方教育附加', 0.02)),
    ]
    base = max(vat_payable, 0)  # 与data_extractor一致：负增值税不计附加税
    for rule, name, key, actual_val, rate in add_checks:
        exp = round(base * float(rate), 2)
        if abs(actual_val - exp) > tol:
            results.append(_make(rule, name, '高', '失败',
                                 round(actual_val, 2), f'= 增值税×{float(rate):.2f} ({exp:.2f})',
                                 f'{key} {actual_val:.2f} 与 {exp:.2f} 不一致（税率或基期口径异常）'))
        else:
            results.append(_make(rule, name, '高', '通过',
                                 round(actual_val, 2), f'= 增值税×{float(rate):.2f} ({exp:.2f})'))

    # ── ADD-004/REL-002 附加税合计勾稽（高）──
    exp_total = round(city + edu + local_edu, 2)
    if abs(add_total - exp_total) > tol:
        results.append(_make('ADD-004', '附加税合计检查', '高', '失败',
                             round(add_total, 2), f'= 城建+教育+地教 ({exp_total:.2f})',
                             f'附加税合计 {add_total:.2f} 与分项之和 {exp_total:.2f} 不一致'))
        results.append(_make('REL-002', '附加税计算勾稽关系', '高', '失败',
                             round(add_total, 2), f'= 城建+教育+地教 ({exp_total:.2f})'))
    else:
        results.append(_make('ADD-004', '附加税合计检查', '高', '通过',
                             round(add_total, 2), f'= 城建+教育+地教 ({exp_total:.2f})'))
        results.append(_make('REL-002', '附加税计算勾稽关系', '高', '通过',
                             round(add_total, 2), f'= 城建+教育+地教 ({exp_total:.2f})'))

    # ── ADD-005 综合税负率 1.2%-6%（中）──
    composite = _ratio(vat_payable + add_total, revenue)
    if composite is None:
        results.append(_make('ADD-005', '综合税负率检查', '中', '跳过',
                             None, '1.2%-6%', '营业收入为0或缺失，无法判定'))
    else:
        lo = _to_float(thresholds.get('composite_burden_min', 0.012))
        hi = _to_float(thresholds.get('composite_burden_max', 0.06))
        if not (lo <= composite <= hi):
            results.append(_make('ADD-005', '综合税负率检查', '中', '失败',
                                 round(composite * 100, 2), f'{lo*100:.1f}%-{hi*100:.1f}%',
                                 f'综合税负率 {composite*100:.2f}% 超出 {lo*100:.1f}%-{hi*100:.1f}% 区间'))
        else:
            results.append(_make('ADD-005', '综合税负率检查', '中', '通过',
                                 round(composite * 100, 2), f'{lo*100:.1f}%-{hi*100:.1f}%'))

    # ── IT-007 企业所得税税率检查（高）──
    it_rate = float(rates.get('企业所得税', 0.25))
    if taxable <= 0:
        results.append(_make('IT-007', '企业所得税税率检查', '高', '跳过',
                             None, f'= 应纳税所得额×{it_rate:.2f}',
                             '应纳税所得额<=0（亏损或持平），无需计税'))
    else:
        exp_tax = round(taxable * it_rate, 2)
        if abs(income_tax - exp_tax) > tol:
            results.append(_make('IT-007', '企业所得税税率检查', '高', '失败',
                                 round(income_tax, 2), f'= 应纳税所得额×{it_rate:.2f} ({exp_tax:.2f})',
                                 f'企业所得税 {income_tax:.2f} 与 {exp_tax:.2f} 不一致（税率或纳税调整口径异常）'))
        else:
            results.append(_make('IT-007', '企业所得税税率检查', '高', '通过',
                                 round(income_tax, 2), f'= 应纳税所得额×{it_rate:.2f} ({exp_tax:.2f})'))

    # ── REL-003 利润总额勾稽（高，R32增强：data_extractor已提取成本费用明细）──
    # 勾稽公式（《校验规则说明.md》REL-003）:
    #   营业利润 = 营业总收入 - 营业总成本 + 其他收益 + 投资收益 + 公允价值变动收益
    #             + 信用减值损失 + 资产减值损失 + 资产处置收益
    #   利润总额 = 营业利润 + 营业外收入 - 营业外支出
    # 数据充分性: 需"利润总额"行 + 收入/成本费用明细均提取到，否则诚实标记跳过
    #   （区分"行缺失"与"数值为0"，避免对真实亏损误判或对缺失数据误报失败）。
    has_profit_row = tax_data.get('利润总额') is not None
    has_revenue_row = (tax_data.get('营业总收入') is not None
                       or tax_data.get('营业收入') is not None)
    has_cost_row = (tax_data.get('营业总成本') is not None
                    or tax_data.get('营业成本') is not None
                    or any(tax_data.get(k) is not None for k in
                           ['税金及附加', '销售费用', '管理费用', '财务费用']))
    if not has_revenue_row or not has_cost_row:
        results.append(_make('REL-003', '利润总额计算勾稽关系', '高', '跳过',
                             None, '= 收入-成本-费用±其他',
                             '利润表未提取到收入或成本费用明细，无法勾稽（需人工核对）'))
    elif not has_profit_row:
        results.append(_make('REL-003', '利润总额计算勾稽关系', '高', '跳过',
                             None, '= 收入-成本-费用±其他',
                             '利润表未提取到"利润总额"行，无法勾稽（需从申报表核对利润总额）'))
    else:
        computed = _compute_profit_articulation(tax_data)
        diff = abs(profit - computed)
        if diff <= tol:
            results.append(_make('REL-003', '利润总额计算勾稽关系', '高', '通过',
                                 round(profit, 2), f'= 收入-成本-费用±其他 ({computed:.2f})'))
        else:
            results.append(_make('REL-003', '利润总额计算勾稽关系', '高', '失败',
                                 round(profit, 2), f'= 收入-成本-费用±其他 ({computed:.2f})',
                                 f'利润总额 {profit:.2f} 与勾稽值 {computed:.2f} 差异 {diff:.2f} 元，'
                                 '需核对利润表口径或营业外收支'))

    logger.info(f"✅ 校验完成: 共{len(results)}条规则，"
                f"通过{sum(1 for r in results if r['status']=='通过')}，"
                f"失败{sum(1 for r in results if r['status']=='失败')}，"
                f"跳过{sum(1 for r in results if r['status']=='跳过')}")
    return results


def summarize_results(results: List[Dict]) -> Dict:
    """汇总校验结果统计。"""
    total = len(results)
    passed = sum(1 for r in results if r['status'] == '通过')
    failed = sum(1 for r in results if r['status'] == '失败')
    skipped = sum(1 for r in results if r['status'] == '跳过')
    high_failed = sum(1 for r in results if r['status'] == '失败' and r['severity'] == '高')
    return {
        '总规则数': total,
        '通过': passed,
        '失败': failed,
        '跳过': skipped,
        '高严重度失败': high_failed,
        '全部通过': failed == 0,
    }


def format_validation_report(results: List[Dict], summary: Optional[Dict] = None) -> str:
    """生成文本格式的校验报告。"""
    summary = summary or summarize_results(results)
    lines = []
    lines.append("=" * 80)
    lines.append("税务数据自动校验报告")
    lines.append("=" * 80)
    lines.append(f"总规则数: {summary['总规则数']} | 通过: {summary['通过']} | "
                 f"失败: {summary['失败']} | 跳过: {summary['跳过']} | "
                 f"高严重度失败: {summary['高严重度失败']}")
    lines.append("-" * 80)
    for r in results:
        flag = {"通过": "✅", "失败": "❌", "跳过": "⏭️"}.get(r['status'], '?')
        lines.append(f"{flag} [{r['rule']}] {r['name']}（{r['severity']}）: {r['status']}")
        if r['status'] == '失败':
            lines.append(f"      实际: {r['actual']} | 预期: {r['expected']}")
            if r['message']:
                lines.append(f"      说明: {r['message']}")
        elif r['status'] == '跳过' and r['message']:
            lines.append(f"      说明: {r['message']}")
    lines.append("-" * 80)
    if summary['失败'] > 0:
        lines.append(f"⚠️  共 {summary['失败']} 条校验未通过"
                     f"（其中高严重度 {summary['高严重度失败']} 条），需人工复核后再申报")
        lines.append("⚠️  高严重度未通过项必须核实数据来源与计算口径")
    else:
        lines.append("✅ 全部校验通过（跳过项请按提示补充人工核对）")
    lines.append("=" * 80)
    return "\n".join(lines)


def export_validation_report(results: List[Dict], output_dir, month_label: str,
                             tolerance: Optional[float] = None) -> Path:
    """
    导出校验报告到Excel（原子保存，与data_comparator.export_report一致）。

    Args:
        results: 校验结果列表
        output_dir: 输出目录（生成的底稿）
        month_label: 月份标识（如"08"），用于文件名防覆盖

    Returns:
        输出文件路径
    """
    import datetime
    import openpyxl
    from openpyxl.styles import Font, PatternFill

    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.datetime.now().strftime('%Y%m%d')
    output_path = output_dir / f"税金校验报告_{month_label}_{stamp}.xlsx"

    summary = summarize_results(results)
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "校验结果"
    headers = ["规则编号", "规则名称", "严重程度", "状态", "实际值", "预期值", "说明"]
    ws.append(headers)
    for c in range(1, len(headers) + 1):
        ws.cell(1, c).font = Font(bold=True)

    red_fill = PatternFill(start_color="FFC7CE", end_color="FFC7CE", fill_type="solid")
    yellow_fill = PatternFill(start_color="FFEB9C", end_color="FFEB9C", fill_type="solid")

    for r in results:
        ws.append([r['rule'], r['name'], r['severity'], r['status'],
                   r['actual'], r['expected'], r['message']])
        row_idx = ws.max_row
        if r['status'] == '失败' and r['severity'] == '高':
            for c in range(1, len(headers) + 1):
                ws.cell(row_idx, c).fill = red_fill
        elif r['status'] == '失败':
            for c in range(1, len(headers) + 1):
                ws.cell(row_idx, c).fill = yellow_fill

    ws2 = wb.create_sheet("汇总")
    ws2.append(["指标", "数值"])
    for k, v in summary.items():
        ws2.append([k, v])

    # 原子保存：先写临时文件再替换，断电/崩溃不损坏报告
    import os
    import tempfile
    fd, tmp_path = tempfile.mkstemp(suffix='.xlsx', dir=str(output_dir))
    os.close(fd)
    try:
        wb.save(tmp_path)
        os.replace(tmp_path, str(output_path))
    finally:
        if os.path.exists(tmp_path):
            try:
                os.remove(tmp_path)
            except OSError:
                pass

    logger.info(f"📄 校验报告已导出: {output_path}")
    return output_path


if __name__ == '__main__':
    # 自测入口: python tax_validator.py
    sample = {
        '销项税额': 309703.26, '进项税额': 226295.44, '进项税额转出': 0.0,
        '上期留抵税额': 0.0, '增值税应纳税额': 83368.82, '增值税净额(含留抵)': 83407.82,
        '营业收入': 2600000.0, '城市维护建设税': 5837.82, '教育费附加': 2501.06,
        '地方教育附加': 1667.38, '附加税合计': 10006.26,
        '利润总额': 300000.0, '应纳税所得额': 300000.0, '应纳税额': 75000.0,
    }
    res = validate_tax_data(sample)
    print(format_validation_report(res))
