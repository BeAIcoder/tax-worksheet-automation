# -*- coding: utf-8 -*-
"""残保金模块基础测试（原版无测试，阶段A补齐）。"""
import pytest
from decimal import Decimal

from annual.tax_core.calculators.disabled_persons_guarantee import (
    DisabledPersonsGuarantee,
    DisabledPersonsGuaranteeCalculator,
)
from annual.tax_core.exceptions import ValidationError


@pytest.fixture()
def calc():
    return DisabledPersonsGuarantee()


def test_alias_exists():
    assert DisabledPersonsGuaranteeCalculator is DisabledPersonsGuarantee


def test_calc_basic(calc):
    """100人企业，无残疾员工，年均工资10万 -> 应缴残保金 = (100*1.5%-0)*100000 = 150000"""
    r = calc.calculate_disabled_persons_guarantee(
        previous_year_employees=100,
        actual_disabled_employees=0,
        previous_year_average_wage=100000.0,
    )
    assert r["shortfall"] > 0
    assert float(r["guarantee_fund"]) == pytest.approx(150000.0, abs=0.01)
    assert "exemption_reason" not in r


def test_qualified_exempt(calc):
    """已安排残疾人数达标 -> 免缴"""
    r = calc.calculate_disabled_persons_guarantee(
        previous_year_employees=100,
        actual_disabled_employees=2,
        previous_year_average_wage=100000.0,
    )
    assert r["guarantee_fund"] == 0
    assert "exemption_reason" in r


def test_small_micro_exempt(calc):
    """30人以下企业免缴残保金"""
    r = calc.calculate_disabled_persons_guarantee(
        previous_year_employees=30,
        actual_disabled_employees=0,
        previous_year_average_wage=50000.0,
    )
    assert r["guarantee_fund"] == 0
    assert "30 人以下" in r["exemption_reason"]


def test_negative_employee_raises(calc):
    with pytest.raises(ValidationError):
        calc.calculate_disabled_persons_guarantee(
            previous_year_employees=-1,
            actual_disabled_employees=0,
            previous_year_average_wage=100000.0,
        )


def test_tiered_policy_route(calc):
    r = calc.calculate_tiered_guarantee(
        previous_year_employees=100,
        actual_disabled_employees=0,
        previous_year_average_wage=100000.0,
    )
    assert float(r["guarantee_fund"]) == pytest.approx(150000.0, abs=0.01)


def test_policy_info(calc):
    info = calc.get_policy_info()
    assert "1.5%" in info["required_ratio"]
    assert "按年申报缴纳" in info["payment_period"]
