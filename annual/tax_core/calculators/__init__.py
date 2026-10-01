# -*- coding: utf-8 -*-
"""年度税种计算器导出（v6.2 作用域裁剪版）。

说明：本文件由 v6.2 自行维护，不在 sync_tax_core.py 同步范围内——
权威源（税金底稿自动填报/tax_core）中的 tax_calculator.py 未移植到本项目，
故不提供 TaxCalculator 导出。各计算器实现文件由 sync_tax_core.py 自动同步。
"""
from annual.tax_core.calculators.tax_adjustment import TaxAdjustment
from annual.tax_core.calculators.enterprise_income_tax import (
    TaxpayerTypeInspector,
    EnterpriseIncomeTaxCalculator,
)
from annual.tax_core.calculators.disabled_persons_guarantee import DisabledPersonsGuarantee
from annual.tax_core.calculators.loss_carryforward import LossCarryforwardCalculator
from annual.tax_core.calculators.fixed_asset_rd import (
    FixedAssetDepreciationCalculator,
    RDSuperDeductionCalculator,
    DisabledEmployeeSuperDeductionCalculator,
)
