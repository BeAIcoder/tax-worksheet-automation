import hashlib
import json
import logging
from pathlib import Path
from typing import Optional

logger = logging.getLogger(__name__)


def compute_config_checksum(config_path: str) -> str:
    content = Path(config_path).read_bytes()
    return hashlib.sha256(content).hexdigest()


def verify_config_integrity(config_path: str, expected_checksum: Optional[str] = None) -> bool:
    path = Path(config_path)
    if not path.exists():
        return False
    if expected_checksum:
        actual = compute_config_checksum(config_path)
        if actual != expected_checksum:
            logger.warning("配置文件校验和不匹配: expected=%s, actual=%s", expected_checksum[:16], actual[:16])
            return False
    try:
        with open(config_path, "r", encoding="utf-8") as f:
            data = json.load(f)
        _validate_structure(data)
        return True
    except (json.JSONDecodeError, ValueError) as e:
        logger.error("配置文件验证失败: %s", e)
        return False


def _validate_structure(data: dict) -> None:
    required_top_keys = ["tax_rates", "deduction_limits"]
    for key in required_top_keys:
        if key not in data:
            raise ValueError(f"缺少顶层配置项: {key}")

    tax_rates = data["tax_rates"]
    for required_section in ["vat", "income_tax", "surcharges", "stamp_duty"]:
        if required_section not in tax_rates:
            raise ValueError(f"tax_rates 中缺少配置节: {required_section}")

    vat_rates = tax_rates["vat"].get("rates", {})
    for rate_type in ["general", "simplified"]:
        if rate_type not in vat_rates:
            raise ValueError(f"增值税税率缺少: {rate_type}")
        rate = vat_rates[rate_type]
        if not (0 < rate <= 1):
            raise ValueError(f"增值税税率 {rate_type}={rate} 超出合理范围 (0,1]")

    income_rates = tax_rates["income_tax"].get("rates", {})
    for rate_type in ["standard", "high_tech"]:
        if rate_type not in income_rates:
            raise ValueError(f"企业所得税税率缺少: {rate_type}")

    small_micro = income_rates.get("small_micro", {})
    for tier in ["tier1", "tier2"]:
        if tier not in small_micro:
            raise ValueError(f"小微企业税率缺少: {tier}")
        if "rate" not in small_micro[tier] or "threshold" not in small_micro[tier]:
            raise ValueError(f"小微企业 {tier} 缺少 rate 或 threshold")

    deduction_limits = data["deduction_limits"].get("limits", {})
    required_deductions = [
        "entertainment_expense", "advertising_expense", "welfare_expense",
        "union_expense", "education_expense", "donation_expense", "rd_deduction",
    ]
    for ded in required_deductions:
        if ded not in deduction_limits:
            raise ValueError(f"扣除限额配置缺少: {ded}")
