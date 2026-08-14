# -*- coding: utf-8 -*-
"""
年度汇算清缴引擎测试（阶段C）
"""
import os
import sys
from decimal import Decimal
from pathlib import Path

import pytest

# 确保 v6.2 根目录在 sys.path
_ROOT = Path(__file__).parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from annual_report import (
    AnnualFinancialData,
    AnnualEnterpriseInfo,
    AnnualSettlementEngine,
    export_excel,
)


@pytest.fixture()
def engine():
    return AnnualSettlementEngine()


@pytest.fixture()
def fd():
    return AnnualFinancialData(
        enterprise_name="测试企业",
        tax_year=2025,
        previous_year_employees=100,
        actual_disabled_employees=0,
        previous_year_average_wage=50000.0,
        sales_revenue=10000000,
        total_wages=2000000,
        total_profit=1000000,
        total_income=10000000,
        accounting_profit=1000000,
        entertainment_expense=100000,
        advertising_expense=300000,
        welfare_expense=250000,
        union_expense=40000,
        education_expense=150000,
        donation_expense=100000,
        rd_expense=500000,
    )


@pytest.fixture()
def einfo():
    return AnnualEnterpriseInfo(
        annual_income=1000000,
        total_assets=20000000,
        employees=100,
        is_high_tech=True,
        industry_code="",
    )


def test_run_returns_all_sections(engine, fd, einfo):
    result = engine.run(fd, einfo)
    assert "disabled_persons_guarantee" in result
    assert "tax_adjustment" in result
    assert "loss_carryforward" in result
    assert "enterprise_income_tax" in result
    assert "summary" in result
    assert result["tax_year"] == 2025


def test_dpf_calculated(engine, fd, einfo):
    result = engine.run(fd, einfo)
    dpf = result["disabled_persons_guarantee"]
    assert dpf["skipped"] is False
    # 100人*1.5%=1.5人，无残疾 -> 1.5*50000=75000
    assert float(dpf["result"]["guarantee_fund"]) == pytest.approx(75000.0, abs=0.01)


def test_dpf_skipped_when_no_employees(engine, fd, einfo):
    fd.previous_year_employees = 0
    result = engine.run(fd, einfo)
    assert result["disabled_persons_guarantee"]["skipped"] is True


def test_adjustment_sections_present(engine, fd, einfo):
    result = engine.run(fd, einfo)
    adj = result["tax_adjustment"]
    # calculate_all_adjustments 返回各税种键
    for key in ("entertainment_expense", "advertising_expense", "welfare_expense",
                "union_expense", "education_expense", "donation_expense", "rd_deduction"):
        assert key in adj, f"纳税调整缺少 {key}"


def test_enterprise_income_tax_keys(engine, fd, einfo):
    result = engine.run(fd, einfo)
    eit = result["enterprise_income_tax"]
    assert "taxpayer_info" in eit
    assert "final_result" in eit
    final = eit["final_result"]
    assert "taxable_income" in final
    assert "tax_amount" in final


def test_loss_carryforward_empty_ok(engine, fd, einfo):
    # 无历史亏损台账时也能运行
    result = engine.run(fd, einfo)
    loss = result["loss_carryforward"]
    assert "carryforward" in loss
    assert "summary" in loss


def test_loss_carryforward_with_ledger(engine, fd, einfo):
    fd.loss_ledger = [{"year": 2024, "amount": 200000, "loss_type": "normal"}]
    result = engine.run(fd, einfo)
    carry = result["loss_carryforward"]["carryforward"]
    # 本年利润 100万，先亏先补 20万
    assert float(carry["total_carryforward_amount"]) == pytest.approx(200000.0, abs=0.01)


def test_text_report_contains_sections(engine, fd, einfo):
    result = engine.run(fd, einfo)
    text = engine.generate_text_report(result)
    assert "年度汇算清缴底稿" in text
    assert "残疾人就业保障金" in text
    assert "纳税调整" in text
    assert "企业所得税" in text
    assert "合计" in text


def test_export_excel(tmp_path, engine, fd, einfo):
    result = engine.run(fd, einfo)
    out = tmp_path / "年度汇算底稿.xlsx"
    path = export_excel(result, out)
    assert Path(path).exists()
    assert Path(path).stat().st_size > 0
    # 验证 sheet 结构
    from openpyxl import load_workbook
    wb = load_workbook(path)
    assert "汇算清缴汇总" in wb.sheetnames
    assert "纳税调整明细" in wb.sheetnames
    assert "亏损弥补台账" in wb.sheetnames


def test_direct_indirect_mismatch_uses_indirect(engine, fd, einfo):
    """两法不一致时按年度汇算口径采用间接法（利润总额±调整），而非失真的直接法。"""
    # 制造"直接法=收入-限额扣除"失真的典型场景：大额收入+大额成本，
    # 直接法(收入-扣除)远大于间接法(利润总额±调整)
    fd.sales_revenue = 100_000_000
    fd.total_income = 100_000_000
    fd.total_deductions = 95_000_000
    fd.accounting_profit = 1_000_000
    fd.total_profit = 1_000_000
    result = engine.run(fd, einfo)
    eit = result["enterprise_income_tax"]
    validation = eit["validation_result"]
    # 修正后应标记为一致（已统一到间接法口径）
    assert validation["consistent"] is True
    final = eit["final_result"]
    indirect = eit["indirect_method"]
    # 最终应纳税所得额 = 间接法（利润总额±调整）
    assert Decimal(str(final["taxable_income"])) == Decimal(str(indirect["taxable_income"]))
    # 不应采用失真的直接法大额结果
    assert Decimal(str(final["taxable_income"])) < Decimal(str(eit["direct_method"]["taxable_income"]))
    assert "间接法" in validation["message"]


def test_summary_non_negative(engine, fd, einfo):
    result = engine.run(fd, einfo)
    for k, v in result["summary"].items():
        assert Decimal(str(v)) >= 0, f"{k} 为负值: {v}"
