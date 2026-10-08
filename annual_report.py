# -*- coding: utf-8 -*-
"""
年度汇算清缴引擎（阶段C）

聚合 annual/tax_core 的 5 个年度税种模块，从统一财务数据+企业信息计算各税种，
输出结构化结果 + 文本报告 + Excel 年度底稿。

与月度流程（main.py / 一键处理）相互独立，不改变月度生产逻辑。
"""
from __future__ import annotations

import os
import sys
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from typing import Any, Dict, List, Optional

# 确保 v6.2 根目录可导入（兼容便携 Python 的 _pth 行为；对 EXE 冻结模式无害）
_ROOT = os.path.dirname(os.path.abspath(__file__))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from config_manager import get_config_manager
from business_names import COMPANY_FULL

# annual 包（阶段A移植）
from annual.tax_core.calculators.disabled_persons_guarantee import DisabledPersonsGuarantee
from annual.tax_core.calculators.loss_carryforward import (
    LossCarryforwardCalculator, LossType, LossStatus,
)
from annual.tax_core.calculators.tax_adjustment import TaxAdjustment
from annual.tax_core.calculators.enterprise_income_tax import (
    TaxpayerTypeInspector, EnterpriseIncomeTaxCalculator,
)


# ==================== 数据模型 ====================

@dataclass
class AnnualFinancialData:
    """年度财务数据输入（汇算清缴用）"""
    # 通用
    enterprise_name: str = ""
    tax_year: int = 0
    # 残保金
    previous_year_employees: int = 0
    actual_disabled_employees: int = 0
    previous_year_average_wage: float = 0.0
    # 纳税调整 / 企税
    sales_revenue: float = 0.0
    total_wages: float = 0.0
    total_profit: float = 0.0
    total_income: float = 0.0
    total_deductions: float = 0.0
    accounting_profit: float = 0.0
    previous_loss: float = 0.0
    # 纳税调整 7 项
    entertainment_expense: float = 0.0
    advertising_expense: float = 0.0
    welfare_expense: float = 0.0
    union_expense: float = 0.0
    education_expense: float = 0.0
    donation_expense: float = 0.0
    rd_expense: float = 0.0
    # 以前年度结转（广告/教育/捐赠）
    previous_carry_forwards: Dict[str, float] = field(default_factory=dict)
    # 亏损台账（历史亏损，按年份）
    loss_ledger: List[Dict[str, Any]] = field(default_factory=list)


@dataclass
class AnnualEnterpriseInfo:
    """企业信息输入"""
    business_type: str = "limited_company"  # limited_company/individual_enterprise/partnership/sole_proprietorship
    registered_location: str = "China"
    actual_management_location: str = "China"
    annual_income: float = 0.0      # 年应纳税所得额（小微企业判定）
    total_assets: float = 0.0
    employees: int = 0
    is_high_tech: bool = False
    is_tech_sme: bool = False
    industry_code: str = ""          # 研发加计行业代码（None/空=非负面清单）
    enterprise_type: str = "non_high_tech"


# ==================== 引擎 ====================

class AnnualSettlementEngine:
    """
    年度汇算清缴引擎：聚合 5 个年度税种模块 + 汇总 + 校验。
    """

    def __init__(self, config_manager: Optional[Any] = None):
        self.config = config_manager or get_config_manager()
        self.dpf = DisabledPersonsGuarantee(config_manager=self.config)
        self.adjustment = TaxAdjustment(config_manager=self.config)
        self.loss = LossCarryforwardCalculator(config_manager=self.config)
        self.taxpayer = TaxpayerTypeInspector()
        self.eit = EnterpriseIncomeTaxCalculator(config_manager=self.config)

    # ---------- 残保金 ----------
    def _calc_dpf(self, fd: AnnualFinancialData) -> Dict[str, Any]:
        if fd.previous_year_employees <= 0:
            return {"skipped": True, "reason": "上年职工人数为0或未填，跳过残保金"}
        result = self.dpf.calculate_disabled_persons_guarantee(
            previous_year_employees=fd.previous_year_employees,
            actual_disabled_employees=fd.actual_disabled_employees,
            previous_year_average_wage=fd.previous_year_average_wage,
        )
        return {"skipped": False, "result": result}

    # ---------- 纳税调整 7 项 ----------
    def _calc_adjustment(self, fd: AnnualFinancialData) -> Dict[str, Any]:
        financial_data = {
            "sales_revenue": fd.sales_revenue,
            "total_wages": fd.total_wages,
            "total_profit": fd.total_profit,
            "entertainment_expense": fd.entertainment_expense,
            "advertising_expense": fd.advertising_expense,
            "welfare_expense": fd.welfare_expense,
            "union_expense": fd.union_expense,
            "education_expense": fd.education_expense,
            "donation_expense": fd.donation_expense,
            "rd_expense": fd.rd_expense,
            "previous_carry_forwards": fd.previous_carry_forwards,
        }
        return self.adjustment.calculate_all_adjustments(financial_data)

    # ---------- 亏损结转 ----------
    def _calc_loss(self, fd: AnnualFinancialData, einfo: AnnualEnterpriseInfo) -> Dict[str, Any]:
        # 登记历史亏损台账
        for rec in fd.loss_ledger:
            self.loss.register_loss(
                loss_year=rec.get("year", fd.tax_year - 1),
                loss_amount=Decimal(str(rec.get("amount", 0))),
                loss_type=rec.get("loss_type", LossType.NORMAL),
                enterprise_info={
                    "is_high_tech": einfo.is_high_tech,
                    "is_tech_sme": einfo.is_tech_sme,
                },
            )
        # 用本年利润弥补
        result = self.loss.calculate_loss_carryforward(
            current_year_profit=Decimal(str(fd.accounting_profit)),
        )
        return {
            "carryforward": result,
            "ledger": self.loss.get_loss_ledger(),
            "summary": self.loss.get_loss_summary(),
        }

    # ---------- 企业所得税（双轨） ----------
    def _calc_eit(self, fd: AnnualFinancialData, einfo: AnnualEnterpriseInfo) -> Dict[str, Any]:
        financial_data = {
            "total_income": fd.total_income,
            "total_deductions": fd.total_deductions,
            "previous_loss": fd.previous_loss,
            "accounting_profit": fd.accounting_profit,
            "sales_revenue": fd.sales_revenue,
            "total_wages": fd.total_wages,
            "total_profit": fd.total_profit,
            "entertainment_expense": fd.entertainment_expense,
            "advertising_expense": fd.advertising_expense,
            "welfare_expense": fd.welfare_expense,
            "union_expense": fd.union_expense,
            "education_expense": fd.education_expense,
            "donation_expense": fd.donation_expense,
            "rd_expense": fd.rd_expense,
        }
        enterprise_info = {
            "business_type": einfo.business_type,
            "registered_location": einfo.registered_location,
            "actual_management_location": einfo.actual_management_location,
            "annual_income": einfo.annual_income,
            "total_assets": einfo.total_assets,
            "employees": einfo.employees,
        }
        result = self.eit.calculate_income_tax(financial_data, enterprise_info)

        # 口径修正：直接法（收入-限额扣除）易失真（忽略营业成本等全额扣除），
        # 年度汇算以"间接法=利润总额±纳税调整"为权威口径。两法不一致时以间接法为准，
        # 用企税模块的税额计算方法按间接法所得额重算。
        validation = result.get("validation_result", {})
        if not validation.get("consistent", True):
            indirect = result.get("indirect_method", {})
            taxable = Decimal(str(indirect.get("taxable_income", 0)))
            taxpayer = result.get("taxpayer_info", {})
            amount_result = self.eit._calculate_tax_amount(taxable, taxpayer)
            result["final_result"] = {
                "taxable_income": taxable,
                **amount_result,
            }
            validation["message"] = (
                "两种方法不一致，已按年度汇算口径采用间接法（利润总额±纳税调整）"
            )
            validation["final_taxable_income"] = taxable
            validation["consistent"] = True
        return result

    # ---------- 主入口 ----------
    def run(self, fd: AnnualFinancialData, einfo: AnnualEnterpriseInfo) -> Dict[str, Any]:
        """计算全部年度税种并汇总"""
        dpf = self._calc_dpf(fd)
        adj = self._calc_adjustment(fd)
        loss = self._calc_loss(fd, einfo)
        eit = self._calc_eit(fd, einfo)

        # 汇总
        summary: Dict[str, Decimal] = {}
        if not dpf.get("skipped"):
            summary["残保金"] = Decimal(str(dpf["result"].get("guarantee_fund", 0)))
        # 企业所得税取最终应纳税额
        eit_final = eit.get("final_result", {})
        summary["企业所得税"] = Decimal(str(eit_final.get("tax_amount", 0)))

        return {
            "enterprise": fd.enterprise_name or einfo.business_type,
            "tax_year": fd.tax_year,
            "timestamp": datetime.now().isoformat(timespec="seconds"),
            "disabled_persons_guarantee": dpf,
            "tax_adjustment": adj,
            "loss_carryforward": loss,
            "enterprise_income_tax": eit,
            "summary": summary,
        }

    # ---------- 文本报告 ----------
    def generate_text_report(self, result: Dict[str, Any]) -> str:
        lines: List[str] = []
        lines.append("=" * 62)
        lines.append(f"  年度汇算清缴底稿 — {result.get('enterprise', '')}  {result.get('tax_year', '')}年度")
        lines.append(f"  生成时间: {result.get('timestamp', '')}")
        lines.append("=" * 62)

        # 残保金
        dpf = result.get("disabled_persons_guarantee", {})
        lines.append("")
        lines.append("【一、残疾人就业保障金】")
        if dpf.get("skipped"):
            lines.append(f"  ⏭️ {dpf.get('reason', '')}")
        else:
            r = dpf["result"]
            lines.append(f"  应缴纳残保金: {r.get('guarantee_fund', 0):,.2f} 元")
            if r.get("exemption_reason"):
                lines.append(f"  🎉 {r['exemption_reason']}")

        # 纳税调整
        adj = result.get("tax_adjustment", {})
        lines.append("")
        lines.append("【二、纳税调整（7项）】")
        if isinstance(adj, dict) and adj:
            total_adj = adj.get("summary", {}).get("total_adjustment")
            lines.append(f"  纳税调整净额: {total_adjustment(total_adj)}")
            details = adj.get("summary", {}).get("adjustment_details", [])
            for d in details:
                lines.append(f"    - {d.get('item')}: {d.get('type')} {d.get('amount', 0):,.2f}")

        # 亏损结转
        loss = result.get("loss_carryforward", {})
        lines.append("")
        lines.append("【三、以前年度亏损弥补】")
        c = loss.get("carryforward", {})
        lines.append(f"  本年弥补亏损: {to_amount(c.get('total_carryforward_amount'))}")
        lines.append(f"  弥补后剩余利润: {to_amount(c.get('remaining_profit'))}")

        # 企业所得税
        eit = result.get("enterprise_income_tax", {})
        lines.append("")
        lines.append("【四、企业所得税（双轨校验）】")
        taxpayer = eit.get("taxpayer_info", {})
        lines.append(f"  纳税人类型: {taxpayer.get('taxpayer_type', '居民企业')}"
                     f"{' / 小微企业' if taxpayer.get('is_small_micro') else ''}")
        final = eit.get("final_result", {})
        lines.append(f"  应纳税所得额: {to_amount(final.get('taxable_income'))}")
        lines.append(f"  适用税率: {final.get('tax_rate', '')}")
        lines.append(f"  应纳企业所得税: {to_amount(final.get('tax_amount'))}")
        validation = eit.get("validation_result", {})
        lines.append(f"  双轨校验: {validation.get('message', validation.get('status', ''))}")

        # 汇总
        lines.append("")
        lines.append("=" * 62)
        lines.append("【五、年度税费汇总】")
        summary = result.get("summary", {})
        total = Decimal("0")
        for k, v in summary.items():
            vd = Decimal(str(v))
            total += vd
            lines.append(f"  {k}: {vd:,.2f} 元")
        lines.append(f"  {'─' * 40}")
        lines.append(f"  合计: {total:,.2f} 元")
        lines.append("=" * 62)
        return "\n".join(lines)


# ==================== 工具函数 ====================

def total_adjustment(value: Any) -> str:
    if value is None:
        return "—"
    try:
        return f"{Decimal(str(value)):,.2f}"
    except Exception:
        return "—"


def to_amount(value: Any) -> str:
    if value is None or value == "":
        return "0.00"
    try:
        return f"{Decimal(str(value)):,.2f}"
    except Exception:
        return "0.00"


def export_excel(result: Dict[str, Any], output_path: str | Path) -> str:
    """
    生成年度汇算清缴底稿 Excel。
    需 openpyxl（月度 requirements 已含）。返回文件路径。
    """
    from openpyxl import Workbook
    from openpyxl.styles import Font, Alignment, PatternFill

    wb = Workbook()
    ws = wb.active
    ws.title = "汇算清缴汇总"

    title_font = Font(bold=True, size=14)
    head_font = Font(bold=True)
    head_fill = PatternFill("solid", fgColor="DDEBF7")
    wrap = Alignment(vertical="top", wrap_text=True)

    ws["A1"] = f"年度汇算清缴底稿 — {result.get('enterprise', '')} {result.get('tax_year', '')}年度"
    ws["A1"].font = title_font
    ws.merge_cells("A1:C1")

    ws["A3"] = "税种/项目"
    ws["B3"] = "金额（元）"
    ws["C3"] = "说明"
    for col in ("A3", "B3", "C3"):
        ws[col].font = head_font
        ws[col].fill = head_fill

    row = 4
    summary = result.get("summary", {})
    for k, v in summary.items():
        ws.cell(row=row, column=1, value=k)
        ws.cell(row=row, column=2, value=float(Decimal(str(v))))
        ws.cell(row=row, column=2).number_format = "#,##0.00"
        ws.cell(row=row, column=3, value="")
        row += 1

    # 明细 sheet：纳税调整
    ws2 = wb.create_sheet("纳税调整明细")
    ws2["A1"] = "纳税调整项目"
    ws2["B1"] = "调整额"
    ws2["C1"] = "类型"
    for col in ("A1", "B1", "C1"):
        ws2[col].font = head_font
        ws2[col].fill = head_fill
    r = 2
    details = result.get("tax_adjustment", {}).get("summary", {}).get("adjustment_details", [])
    for d in details:
        ws2.cell(row=r, column=1, value=d.get("item"))
        ws2.cell(row=r, column=2, value=float(d.get("amount", 0)))
        ws2.cell(row=r, column=2).number_format = "#,##0.00"
        ws2.cell(row=r, column=3, value=d.get("type"))
        r += 1

    # 明细 sheet：亏损台账
    ws3 = wb.create_sheet("亏损弥补台账")
    ws3["A1"] = "亏损年度"
    ws3["B1"] = "亏损金额"
    ws3["C1"] = "剩余可弥补"
    ws3["D1"] = "状态"
    for col in ("A1", "B1", "C1", "D1"):
        ws3[col].font = head_font
        ws3[col].fill = head_fill
    r = 2
    ledger = result.get("loss_carryforward", {}).get("ledger", [])
    for rec in ledger:
        ws3.cell(row=r, column=1, value=rec.get("loss_year"))
        ws3.cell(row=r, column=2, value=float(rec.get("loss_amount", 0)))
        ws3.cell(row=r, column=3, value=float(rec.get("remaining_amount", 0)))
        ws3.cell(row=r, column=4, value=rec.get("status"))
        for c in (2, 3):
            ws3.cell(row=r, column=c).number_format = "#,##0.00"
        r += 1

    for w in (ws, ws2, ws3):
        for col_cells in w.columns:
            cells = [c for c in col_cells if getattr(c, "value", None) is not None
                     and hasattr(c, "column_letter")]
            if not cells:
                continue
            max_len = max((len(str(c.value or "")) for c in cells), default=8)
            w.column_dimensions[cells[0].column_letter].width = max(min(max_len + 2, 40), 10)

    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    wb.save(out)
    return str(out)


if __name__ == "__main__":
    # 自测示例
    fd = AnnualFinancialData(
        enterprise_name=f"{COMPANY_FULL}（示例）",
        tax_year=2025,
        previous_year_employees=120,
        actual_disabled_employees=0,
        previous_year_average_wage=80000,
        sales_revenue=50000000,
        total_wages=8000000,
        total_profit=5000000,
        total_income=50000000,
        total_deductions=43000000,
        accounting_profit=5000000,
        entertainment_expense=300000,
        advertising_expense=1000000,
        welfare_expense=1000000,
        union_expense=150000,
        education_expense=500000,
        donation_expense=200000,
        rd_expense=2000000,
    )
    einfo = AnnualEnterpriseInfo(
        annual_income=5000000, total_assets=80000000, employees=120,
        is_high_tech=True, industry_code="",
    )
    engine = AnnualSettlementEngine()
    result = engine.run(fd, einfo)
    print(engine.generate_text_report(result))
