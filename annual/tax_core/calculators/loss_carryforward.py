# -*- coding: utf-8 -*-
# 【自动生成】由 税金底稿/sync_tax_core.py 从 税金底稿自动填报/tax_core 同步，禁止手改。
# 修改计算逻辑请改权威源后重新执行同步脚本。
"""
以前年度亏损弥补模块

提供亏损认定、亏损弥补年限管理、弥补顺序规则、亏损弥补台账等功能
符合企业所得税法及相关政策法规要求
"""

from decimal import Decimal
from typing import Dict, Any, List, Optional, Tuple
from datetime import datetime, date
import logging
import json
from pathlib import Path

from annual.tax_core.exceptions import TaxCalculationError, ValidationError
from annual.tax_core.helpers import round_money

logger = logging.getLogger(__name__)


class LossType:
    """亏损类型枚举"""
    NORMAL = "normal"  # 普通亏损（5年弥补期）
    HIGH_TECH = "high_tech"  # 高新技术企业亏损（10年弥补期）
    TECH_SME = "tech_sme"  # 科技型中小企业亏损（10年弥补期）


class LossStatus:
    """亏损状态枚举"""
    PENDING = "pending"  # 待弥补
    PARTIAL = "partial"  # 部分弥补
    COMPLETED = "completed"  # 已弥补完毕
    EXPIRED = "expired"  # 已过期（超出弥补期）


class LossCarryforwardCalculator:
    """
    以前年度亏损弥补计算器

    实现以下核心功能：
    1. 亏损认定标准 - 使用税法调整后的金额作为亏损计算依据
    2. 亏损弥补年限规则 - 普通企业5年，高新/科技型中小企业10年
    3. 弥补顺序规则 - 先亏先补，后亏后补
    4. 亏损弥补台账 - 记录每笔亏损的弥补情况及剩余可弥补年限
    """

    NORMAL_CARRYFORWARD_YEARS = 5  # 普通企业亏损弥补年限
    HIGH_TECH_CARRYFORWARD_YEARS = 10  # 高新/科技型中小企业亏损弥补年限

    def __init__(self, config_path: Optional[str] = None, config_manager=None):
        """
        初始化亏损弥补计算器

        Args:
            config_path: 配置文件路径
            config_manager: 配置管理器实例（可选）
        """
        self.config = config_manager
        self.loss_ledger = []  # 亏损弥补台账
        self.audit_log = []  # 审计日志

    def determine_loss_type(self, enterprise_info: Dict[str, Any]) -> str:
        """
        确定企业亏损类型（对应不同的弥补年限）

        Args:
            enterprise_info: 企业信息，包含：
                - is_high_tech: 是否高新技术企业
                - is_tech_sme: 是否科技型中小企业
                - 其他企业属性

        Returns:
            str: 亏损类型
        """
        is_high_tech = enterprise_info.get('is_high_tech', False)
        is_tech_sme = enterprise_info.get('is_tech_sme', False)

        if is_high_tech or is_tech_sme:
            return LossType.HIGH_TECH
        return LossType.NORMAL

    def get_carryforward_years(self, loss_type: str) -> int:
        """
        获取亏损弥补年限

        Args:
            loss_type: 亏损类型

        Returns:
            int: 弥补年限
        """
        if loss_type == LossType.HIGH_TECH:
            return self.HIGH_TECH_CARRYFORWARD_YEARS
        return self.NORMAL_CARRYFORWARD_YEARS

    def calculate_tax_adjusted_loss(
        self,
        accounting_profit: Decimal,
        tax_adjustments: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        计算税法调整后的亏损金额

        使用税法调整后的金额作为亏损计算依据，而非企业财务报表中的会计亏损数据

        Args:
            accounting_profit: 会计利润（负数表示亏损）
            tax_adjustments: 纳税调整项，包含：
                - adjustment_add: 纳税调整增加额（调增项）
                - adjustment_sub: 纳税调整减少额（调减项）
                - non_taxable_income: 不征税收入
                - tax_exempt_income: 免税收入

        Returns:
            dict: 税法调整后的亏损计算结果
        """
        profit = Decimal(str(accounting_profit))
        adjustment_add = Decimal(str(tax_adjustments.get('adjustment_add', 0)))
        adjustment_sub = Decimal(str(tax_adjustments.get('adjustment_sub', 0)))
        non_taxable = Decimal(str(tax_adjustments.get('non_taxable_income', 0)))
        tax_exempt = Decimal(str(tax_adjustments.get('tax_exempt_income', 0)))

        # 税法调整后的应纳税所得额 = 会计利润 + 调增 - 调减 - 不征税收入 - 免税收入
        tax_adjusted_income = (
            profit +
            adjustment_add -
            adjustment_sub -
            non_taxable -
            tax_exempt
        )

        # 亏损金额（取绝对值）
        loss_amount = abs(tax_adjusted_income) if tax_adjusted_income < 0 else Decimal("0")

        return {
            'accounting_profit': round_money(profit),
            'tax_adjustment_add': round_money(adjustment_add),
            'tax_adjustment_sub': round_money(adjustment_sub),
            'non_taxable_income': round_money(non_taxable),
            'tax_exempt_income': round_money(tax_exempt),
            'tax_adjusted_income': round_money(tax_adjusted_income),
            'loss_amount': round_money(loss_amount),
            'is_loss': tax_adjusted_income < 0,
            'loss_year': datetime.now().year if tax_adjusted_income < 0 else None
        }

    def register_loss(
        self,
        loss_year: int,
        loss_amount: Decimal,
        loss_type: str,
        enterprise_info: Optional[Dict[str, Any]] = None,
        notes: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        登记一笔亏损

        Args:
            loss_year: 亏损发生年度
            loss_amount: 亏损金额
            loss_type: 亏损类型
            enterprise_info: 企业信息（可选）
            notes: 备注

        Returns:
            dict: 登记的亏损记录
        """
        carryforward_years = self.get_carryforward_years(loss_type)
        expiry_year = loss_year + carryforward_years

        loss_record = {
            'id': len(self.loss_ledger) + 1,
            'loss_year': loss_year,
            'loss_amount': round_money(loss_amount),
            'remaining_amount': round_money(loss_amount),
            'loss_type': loss_type,
            'carryforward_years': carryforward_years,
            'expiry_year': expiry_year,
            'status': LossStatus.PENDING,
            'enterprise_info': enterprise_info or {},
            'makeup_details': [],
            'notes': notes or '',
            'created_at': datetime.now().isoformat(),
            'updated_at': datetime.now().isoformat()
        }

        self.loss_ledger.append(loss_record)
        self._add_audit_log(
            action="REGISTER_LOSS",
            details={
                'loss_year': loss_year,
                'loss_amount': str(loss_amount),
                'loss_type': loss_type
            }
        )

        logger.info("登记亏损：%s年度，金额=%s，到期年份=%s", loss_year, loss_amount, expiry_year)
        return loss_record

    def update_loss_record(
        self,
        loss_id: int,
        makeup_amount: Decimal,
        makeup_year: int,
        notes: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        更新亏损弥补记录

        Args:
            loss_id: 亏损记录ID
            makeup_amount: 本次弥补金额
            makeup_year: 弥补年度
            notes: 备注

        Returns:
            dict: 更新后的亏损记录
        """
        loss_record = self._find_loss_record(loss_id)
        if not loss_record:
            raise ValidationError(f"亏损记录不存在：ID={loss_id}")

        current_year = datetime.now().year
        if makeup_year > loss_record['expiry_year']:
            raise ValidationError(
                f"亏损已超出弥补期限！亏损年度={loss_record['loss_year']}，"
                f"到期年度={loss_record['expiry_year']}，弥补年度={makeup_year}"
            )

        remaining_before = Decimal(str(loss_record['remaining_amount']))
        new_remaining = remaining_before - makeup_amount

        if new_remaining < 0:
            raise ValidationError(
                f"弥补金额超过剩余可弥补金额！剩余可弥补={remaining_before}，本次弥补={makeup_amount}"
            )

        loss_record['remaining_amount'] = round_money(new_remaining)
        loss_record['updated_at'] = datetime.now().isoformat()

        if new_remaining == 0:
            loss_record['status'] = LossStatus.COMPLETED
        else:
            loss_record['status'] = LossStatus.PARTIAL

        makeup_detail = {
            'makeup_year': makeup_year,
            'makeup_amount': round_money(makeup_amount),
            'remaining_after': round_money(new_remaining),
            'makeup_date': datetime.now().isoformat(),
            'notes': notes or ''
        }
        loss_record['makeup_details'].append(makeup_detail)

        self._add_audit_log(
            action="UPDATE_LOSS_CARRYFORWARD",
            details={
                'loss_id': loss_id,
                'makeup_year': makeup_year,
                'makeup_amount': str(makeup_amount),
                'remaining': str(new_remaining)
            }
        )

        logger.info(
            f"更新亏损弥补记录：ID={loss_id}，弥补年度={makeup_year}，"
            f"弥补金额={makeup_amount}，剩余={new_remaining}"
        )
        return loss_record

    def calculate_loss_carryforward(
        self,
        current_year_profit: Decimal,
        exclude_loss_ids: Optional[List[int]] = None
    ) -> Dict[str, Any]:
        """
        计算当前年度可弥补的以前年度亏损

        严格执行"先亏先补，后亏后补"原则

        Args:
            current_year_profit: 当前年度利润（正数）
            exclude_loss_ids: 排除的亏损记录ID列表（可选）

        Returns:
            dict: 亏损弥补计算结果
        """
        profit = Decimal(str(current_year_profit))
        if profit <= 0:
            return {
                'can_carryforward': False,
                'message': '当前年度为亏损或零利润，无需弥补以前年度亏损',
                'total_available_loss': Decimal("0"),
                'total_carryforward_amount': Decimal("0"),
                'remaining_profit': Decimal("0"),
                'carryforward_details': []
            }

        # 按亏损年度排序（先亏先补）
        sorted_losses = sorted(
            [loss for loss in self.loss_ledger
             if loss['id'] not in (exclude_loss_ids or [])],
            key=lambda x: x['loss_year']
        )

        # 过滤出可弥补的亏损（未过期且有剩余）
        current_year = datetime.now().year
        available_losses = [
            loss for loss in sorted_losses
            if loss['expiry_year'] >= current_year and
            Decimal(str(loss['remaining_amount'])) > 0
        ]

        total_available = sum(Decimal(str(l['remaining_amount'])) for l in available_losses)
        total_carryforward = Decimal("0")
        remaining_profit = profit
        carryforward_details = []

        for loss in available_losses:
            if remaining_profit <= 0:
                break

            loss_remaining = Decimal(str(loss['remaining_amount']))
            makeup_amount = min(remaining_profit, loss_remaining)

            self.update_loss_record(
                loss_id=loss['id'],
                makeup_amount=makeup_amount,
                makeup_year=current_year
            )

            carryforward_details.append({
                'loss_id': loss['id'],
                'loss_year': loss['loss_year'],
                'loss_type': loss['loss_type'],
                'original_loss_amount': loss['loss_amount'],
                'remaining_before': loss_remaining,
                'carryforward_amount': round_money(makeup_amount),
                'remaining_after': round_money(loss_remaining - makeup_amount)
            })

            total_carryforward += makeup_amount
            remaining_profit -= makeup_amount

        return {
            'can_carryforward': total_carryforward > 0,
            'message': f"本年弥补亏损总额={total_carryforward}，剩余利润={remaining_profit}",
            'current_year_profit': round_money(profit),
            'total_available_loss': round_money(total_available),
            'total_carryforward_amount': round_money(total_carryforward),
            'remaining_profit': round_money(remaining_profit),
            'carryforward_details': carryforward_details,
            'taxable_income_after_carryforward': round_money(max(remaining_profit, 0))
        }

    def get_loss_ledger(
        self,
        status: Optional[str] = None,
        loss_year: Optional[int] = None
    ) -> List[Dict[str, Any]]:
        """
        获取亏损弥补台账

        Args:
            status: 按状态筛选（可选）
            loss_year: 按亏损年度筛选（可选）

        Returns:
            list: 亏损记录列表
        """
        result = self.loss_ledger

        if status:
            result = [r for r in result if r['status'] == status]

        if loss_year:
            result = [r for r in result if r['loss_year'] == loss_year]

        return result

    def get_loss_summary(self) -> Dict[str, Any]:
        """
        获取亏损弥补汇总信息

        Returns:
            dict: 汇总信息
        """
        current_year = datetime.now().year

        pending_losses = [l for l in self.loss_ledger if l['status'] == LossStatus.PENDING]
        partial_losses = [l for l in self.loss_ledger if l['status'] == LossStatus.PARTIAL]
        completed_losses = [l for l in self.loss_ledger if l['status'] == LossStatus.COMPLETED]
        expired_losses = [
            l for l in self.loss_ledger
            if l['expiry_year'] < current_year and l['status'] != LossStatus.COMPLETED
        ]

        total_loss_amount = sum(Decimal(str(l['loss_amount'])) for l in self.loss_ledger)
        total_remaining = sum(Decimal(str(l['remaining_amount'])) for l in self.loss_ledger)
        total_compensated = total_loss_amount - total_remaining

        return {
            '统计日期': datetime.now().date().isoformat(),
            '总亏损笔数': len(self.loss_ledger),
            '总亏损金额': round_money(total_loss_amount),
            '已弥补金额': round_money(total_compensated),
            '剩余可弥补金额': round_money(total_remaining),
            '待弥补笔数': len(pending_losses),
            '部分弥补笔数': len(partial_losses),
            '已弥补完毕笔数': len(completed_losses),
            '已过期笔数': len(expired_losses),
            '待弥补金额': round_money(sum(Decimal(str(l['remaining_amount'])) for l in pending_losses)),
            '即将到期笔数': len([l for l in self.loss_ledger if l['expiry_year'] == current_year + 1])
        }

    def validate_loss_carryforward(
        self,
        loss_year: int,
        loss_amount: Decimal,
        enterprise_info: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        验证亏损弥补的合规性

        Args:
            loss_year: 亏损年度
            loss_amount: 亏损金额
            enterprise_info: 企业信息

        Returns:
            dict: 验证结果
        """
        errors = []
        warnings = []

        # 检查亏损金额是否为正
        if loss_amount <= 0:
            errors.append("亏损金额必须大于0")

        # 检查亏损年度是否在有效范围内
        current_year = datetime.now().year
        loss_type = self.determine_loss_type(enterprise_info)
        max_years = self.get_carryforward_years(loss_type)

        if loss_year > current_year:
            errors.append(f"亏损年度不能晚于当前年度：{loss_year} > {current_year}")

        if loss_year < current_year - max_years:
            warnings.append(
                f"亏损年度距今超过{max_years}年，可能已过弥补期限（亏损年度={loss_year}）"
            )

        # 检查企业类型与亏损类型是否匹配
        if loss_type == LossType.NORMAL and enterprise_info.get('is_high_tech'):
            warnings.append("企业为高新技术企业，但使用普通亏损类型，可能影响弥补年限")

        return {
            'is_valid': len(errors) == 0,
            'errors': errors,
            'warnings': warnings,
            'loss_type': loss_type,
            'carryforward_years': self.get_carryforward_years(loss_type),
            'expiry_year': loss_year + self.get_carryforward_years(loss_type)
        }

    def generate_loss_ledger_report(self) -> str:
        """
        生成亏损弥补台账报表

        Returns:
            str: 报表文本
        """
        summary = self.get_loss_summary()
        ledger = self.get_loss_ledger()

        report_lines = [
            "=" * 80,
            "以前年度亏损弥补台账",
            "=" * 80,
            f"生成日期：{summary['统计日期']}",
            "",
            "【汇总信息】",
            f"  总亏损笔数：{summary['总亏损笔数']}",
            f"  总亏损金额：{summary['总亏损金额']}",
            f"  已弥补金额：{summary['已弥补金额']}",
            f"  剩余可弥补金额：{summary['剩余可弥补金额']}",
            f"  待弥补笔数：{summary['待弥补笔数']}",
            f"  部分弥补笔数：{summary['部分弥补笔数']}",
            f"  已弥补完毕笔数：{summary['已弥补完毕笔数']}",
            f"  已过期笔数：{summary['已过期笔数']}",
            "",
            "【亏损明细】",
            "-" * 80,
            f"{'ID':<4} {'亏损年度':<8} {'亏损金额':<15} {'剩余金额':<15} {'到期年度':<8} {'状态':<10}",
            "-" * 80
        ]

        for loss in ledger:
            report_lines.append(
                f"{loss['id']:<4} {loss['loss_year']:<8} "
                f"{str(loss['loss_amount']):<15} {str(loss['remaining_amount']):<15} "
                f"{loss['expiry_year']:<8} {loss['status']:<10}"
            )

        report_lines.append("-" * 80)

        if ledger:
            report_lines.append("")
            report_lines.append("【弥补明细】")

            for loss in ledger:
                if loss['makeup_details']:
                    report_lines.append(f"\n亏损ID={loss['id']}，年度={loss['loss_year']}：")
                    for detail in loss['makeup_details']:
                        report_lines.append(
                            f"  {detail['makeup_year']}年度弥补 {detail['makeup_amount']}，"
                            f"弥补后剩余 {detail['remaining_after']}"
                        )

        report_lines.append("")
        report_lines.append("=" * 80)

        return "\n".join(report_lines)

    def export_loss_data(self, file_path: str) -> bool:
        """
        导出亏损弥补数据

        Args:
            file_path: 导出文件路径

        Returns:
            bool: 导出是否成功
        """
        try:
            data = {
                'export_date': datetime.now().isoformat(),
                'loss_ledger': self.loss_ledger,
                'summary': self.get_loss_summary()
            }

            with Path(file_path).open('w', encoding='utf-8') as f:
                json.dump(data, f, ensure_ascii=False, indent=2)

            self._add_audit_log(
                action="EXPORT_LOSS_DATA",
                details={'file_path': file_path}
            )

            logger.info("亏损弥补数据已导出至：%s", file_path)
            return True

        except Exception as e:
            logger.error("导出亏损弥补数据失败：%s", e)
            raise TaxCalculationError(f"导出数据失败：{e}")

    def import_loss_data(self, file_path: str) -> int:
        """
        导入亏损弥补数据

        Args:
            file_path: 导入文件路径

        Returns:
            int: 导入的记录数
        """
        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                data = json.load(f)

            imported_ledger = data.get('loss_ledger', [])
            for record in imported_ledger:
                record['id'] = len(self.loss_ledger) + 1
                self.loss_ledger.append(record)

            self._add_audit_log(
                action="IMPORT_LOSS_DATA",
                details={
                    'file_path': file_path,
                    'record_count': len(imported_ledger)
                }
            )

            logger.info("已从 %s 导入 %s 条亏损记录", file_path, len(imported_ledger))
            return len(imported_ledger)

        except Exception as e:
            logger.error("导入亏损弥补数据失败：%s", e)
            raise TaxCalculationError(f"导入数据失败：{e}")

    def _find_loss_record(self, loss_id: int) -> Optional[Dict[str, Any]]:
        """查找亏损记录"""
        for loss in self.loss_ledger:
            if loss['id'] == loss_id:
                return loss
        return None

    def _add_audit_log(self, action: str, details: Dict[str, Any]) -> None:
        """添加审计日志"""
        log_entry = {
            'timestamp': datetime.now().isoformat(),
            'action': action,
            'details': details
        }
        self.audit_log.append(log_entry)
        logger.debug("审计日志：%s - %s", action, details)

    def get_audit_log(
        self,
        action: Optional[str] = None,
        start_date: Optional[str] = None,
        end_date: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """
        获取审计日志

        Args:
            action: 按操作类型筛选（可选）
            start_date: 筛选开始日期（可选）
            end_date: 筛选结束日期（可选）

        Returns:
            list: 审计日志列表
        """
        result = self.audit_log

        if action:
            result = [log for log in result if log['action'] == action]

        if start_date:
            result = [
                log for log in result
                if log['timestamp'] >= start_date
            ]

        if end_date:
            result = [
                log for log in result
                if log['timestamp'] <= end_date
            ]

        return result

    def clear_audit_log(self) -> None:
        """清空审计日志（需要谨慎使用）"""
        self._add_audit_log(
            action="CLEAR_AUDIT_LOG",
            details={'cleared_count': len(self.audit_log)}
        )
        self.audit_log = []
        logger.warning("审计日志已清空")


class ResidentIncomeTaxCalculator:
    """
    居民企业应纳税所得额计算器

    支持两种计算方法：
    a) 直接法：收入总额-不征税收入-免税收入-各项扣除-允许弥补的以前年度亏损
    b) 间接法：会计利润+纳税调整增加额-纳税调整减少额
    """

    def __init__(self, loss_calculator: Optional[LossCarryforwardCalculator] = None):
        """
        初始化居民企业应纳税所得额计算器

        Args:
            loss_calculator: 亏损弥补计算器实例（可选）
        """
        self.loss_calculator = loss_calculator or LossCarryforwardCalculator()

    def calculate_direct_method(
        self,
        total_income: Decimal,
        non_taxable_income: Decimal,
        tax_exempt_income: Decimal,
        total_deductions: Decimal,
        previous_loss: Decimal
    ) -> Dict[str, Any]:
        """
        直接法计算应纳税所得额

        应纳税所得额 = 收入总额 - 不征税收入 - 免税收入 - 各项扣除 - 允许弥补的以前年度亏损

        Args:
            total_income: 收入总额
            non_taxable_income: 不征税收入
            tax_exempt_income: 免税收入
            total_deductions: 各项扣除
            previous_loss: 允许弥补的以前年度亏损

        Returns:
            dict: 直接法计算结果
        """
        income = Decimal(str(total_income))
        non_taxable = Decimal(str(non_taxable_income))
        exempt = Decimal(str(tax_exempt_income))
        deductions = Decimal(str(total_deductions))
        prev_loss = Decimal(str(previous_loss))

        taxable_income = income - non_taxable - exempt - deductions - prev_loss

        return {
            'method': 'direct',
            'formula': '收入总额 - 不征税收入 - 免税收入 - 各项扣除 - 以前年度亏损',
            'total_income': round_money(income),
            'non_taxable_income': round_money(non_taxable),
            'tax_exempt_income': round_money(exempt),
            'total_deductions': round_money(deductions),
            'previous_loss': round_money(prev_loss),
            'taxable_income': round_money(taxable_income),
            'is_profit': taxable_income >= 0
        }

    def calculate_indirect_method(
        self,
        accounting_profit: Decimal,
        adjustment_add: Decimal,
        adjustment_sub: Decimal
    ) -> Dict[str, Any]:
        """
        间接法计算应纳税所得额

        应纳税所得额 = 会计利润 + 纳税调整增加额 - 纳税调整减少额

        Args:
            accounting_profit: 会计利润
            adjustment_add: 纳税调整增加额
            adjustment_sub: 纳税调整减少额

        Returns:
            dict: 间接法计算结果
        """
        profit = Decimal(str(accounting_profit))
        add = Decimal(str(adjustment_add))
        sub = Decimal(str(adjustment_sub))

        taxable_income = profit + add - sub

        return {
            'method': 'indirect',
            'formula': '会计利润 + 纳税调整增加额 - 纳税调整减少额',
            'accounting_profit': round_money(profit),
            'adjustment_add': round_money(add),
            'adjustment_sub': round_money(sub),
            'taxable_income': round_money(taxable_income),
            'is_profit': taxable_income >= 0
        }

    def calculate_with_loss_carryforward(
        self,
        current_year_profit: Decimal,
        enterprise_info: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        计算当前年度应纳税所得额（含亏损弥补）

        Args:
            current_year_profit: 当前年度利润
            enterprise_info: 企业信息

        Returns:
            dict: 含亏损弥补的计算结果
        """
        profit = Decimal(str(current_year_profit))

        # 执行亏损弥补计算
        carryforward_result = self.loss_calculator.calculate_loss_carryforward(profit)

        return {
            'current_year_profit': round_money(profit),
            'loss_carryforward': carryforward_result,
            'final_taxable_income': carryforward_result['taxable_income_after_carryforward'],
            'enterprise_type': self.loss_calculator.determine_loss_type(enterprise_info)
        }


class NonResidentIncomeTaxCalculator:
    """
    非居民企业应纳税所得额计算器

    计算规则：
    a) 未设立境内机构场所且无实际联系的，以下收入全额计入应纳税所得额：
       利息、股息、红利、租金、特许权使用费
    b) 转让资产所得，以收入全额减财产净值后的余额作为应纳税所得额
    """

    INCOME_FULLY_TAXABLE = ['interest', 'dividend', 'rent', 'royalty']  # 全额计入应纳税所得额的收入类型

    def calculate_offshore_income(
        self,
        income_type: str,
        gross_income: Decimal
    ) -> Dict[str, Any]:
        """
        计算境外来源所得应纳税所得额

        Args:
            income_type: 收入类型 (interest/dividend/rent/royalty/asset_transfer)
            gross_income: 收入全额

        Returns:
            dict: 计算结果
        """
        income = Decimal(str(gross_income))

        if income_type in self.INCOME_FULLY_TAXABLE:
            # 全额计入
            taxable_income = income
            formula = f"收入全额 = {gross_income}"
        elif income_type == 'asset_transfer':
            # 转让资产所得：收入全额 - 财产净值
            # 这里假设已知财产净值，实际使用时应从参数传入
            return {
                'income_type': income_type,
                'formula': '收入全额 - 财产净值',
                'note': '需要提供财产净值进行计算',
                'taxable_income': None
            }
        else:
            return {
                'income_type': income_type,
                'formula': '未知收入类型',
                'taxable_income': Decimal("0")
            }

        return {
            'income_type': income_type,
            'is_offshore': True,
            'gross_income': round_money(income),
            'taxable_income': round_money(taxable_income),
            'formula': formula
        }