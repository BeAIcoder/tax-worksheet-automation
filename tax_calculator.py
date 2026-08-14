#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
税务申报自动化工具 - 税金底稿计算模块
用于自动计算增值税、附加税、企业所得税等各项税费
"""

import pandas as pd
import sys
from datetime import datetime
from pathlib import Path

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


def _load_tax_rates():
    """从config.json加载税率，失败或未配置时用法定默认值"""
    defaults = {"城市维护建设税": 0.07, "教育费附加": 0.03, "地方教育附加": 0.02}
    try:
        from config_manager import get_config_manager
        config = get_config_manager()
        rates = {
            "城市维护建设税": config.get_tax_rate('city_maintenance'),
            "教育费附加": config.get_tax_rate('education'),
            "地方教育附加": config.get_tax_rate('local_education'),
        }
        # get_tax_rate返回-1.0表示未配置，用默认值替换
        for k, v in rates.items():
            if v < 0:
                rates[k] = defaults[k]
        return rates
    except Exception:
        return defaults

class TaxCalculator:
    def __init__(self, base_path):
        self.base_path = Path(base_path)
        self.backup_path = self.base_path / "Backup"
        
    def load_balance_data(self, file_name):
        file_path = self.base_path / file_name
        if file_path.exists():
            return pd.read_excel(file_path)
        return None
    
    def load_tax_auxiliary(self, file_name=None):
        """加载应交税费辅助余额表（自动发现，零硬编码）"""
        if file_name:
            return self.load_balance_data(file_name)
        # 使用 file_finder 自动发现
        try:
            from file_finder import discover_month_files
            discovered = discover_month_files(self.base_path)
            tax_aux = discovered.get('应交税费')
            if tax_aux and tax_aux.exists():
                return pd.read_excel(tax_aux)
        except Exception:
            pass
        return None

    def load_general_ledger(self, file_name=None):
        """加载余额表（自动发现，零硬编码）"""
        if file_name:
            return self.load_balance_data(file_name)
        try:
            from file_finder import discover_month_files
            discovered = discover_month_files(self.base_path)
            ledger = discovered.get('余额表')
            if ledger and ledger.exists():
                return pd.read_excel(ledger)
        except Exception:
            pass
        return None
    
    def calculate_vat(self, sales_amount, purchase_amount, tax_rate=0.13, is_tax_inclusive=True):
        """
        计算增值税应纳税额

        Args:
            sales_amount: 销售额
            purchase_amount: 采购额
            tax_rate: 税率，默认13%
            is_tax_inclusive: 金额是否含税，默认True（含税价）

        Returns:
            增值税应纳税额（销项税额 - 进项税额）

        Raises:
            ValueError: 当税率不在合理范围内时
        """
        # 前置类型转换，防止配置文件返回字符串（P2-6修复）
        tax_rate = float(tax_rate)
        # 验证税率范围（0% - 100%）
        if not 0 <= tax_rate <= 1:
            raise ValueError(f"税率必须在0到1之间，当前税率: {tax_rate}")
        
        # 处理负数金额（退货、红字发票等情况）
        if sales_amount < 0 or purchase_amount < 0:
            # 负数金额按相同逻辑处理，结果会自动反映红字发票的影响
            pass
        
        # 根据金额是否含税计算税额
        if is_tax_inclusive:
            # 含税价：税额 = 含税金额 × 税率 / (1 + 税率)
            output_tax = sales_amount * tax_rate / (1 + tax_rate)
            input_tax = purchase_amount * tax_rate / (1 + tax_rate)
        else:
            # 不含税价：税额 = 不含税金额 × 税率
            output_tax = sales_amount * tax_rate
            input_tax = purchase_amount * tax_rate
        
        return output_tax - input_tax
    
    def calculate_additional_tax(self, vat_amount, rates=None):
        """
        计算附加税（城建税、教育费附加、地方教育附加）

        Args:
            vat_amount: 增值税应纳税额
            rates: 税率字典，默认从config.json加载

        Returns:
            各项附加税金额字典（含"附加税合计"键，与data_extractor一致）
        """
        if rates is None:
            # 从config.json加载税率
            rates = _load_tax_rates()
        # 负增值税不计附加税（与data_extractor.extract_additional_tax_data一致）
        vat_amount = max(vat_amount, 0)
        # 逐项round后求和，与data_extractor保持完全一致（P0-3修复：浮点累积误差）
        result = {}
        total = 0.0
        for name, rate in rates.items():
            val = round(vat_amount * rate, 2)
            result[name] = val
            total += val
        result['附加税合计'] = round(total, 2)
        return result
    
    def calculate_income_tax(self, revenue, expenses, tax_rate=None, tax_adjustment=0):
        """
        计算企业所得税应纳税额

        Args:
            revenue: 收入总额
            expenses: 成本费用总额
            tax_rate: 税率，默认从config读取（0.25）
            tax_adjustment: 纳税调整额（正数调增，负数调减），与data_extractor一致

        Returns:
            float: 应纳税额（亏损时返回0.0，统一返回float类型，P0-4修复）
        """
        if tax_rate is None:
            try:
                from config_manager import get_config_manager
                tax_rate = get_config_manager().get_tax_rate('corporate_income_tax')
                # get_tax_rate返回-1.0表示未配置，用默认0.25（与data_extractor一致）
                if tax_rate < 0:
                    tax_rate = 0.25
            except Exception:
                tax_rate = 0.25
        # 前置类型转换，防止配置文件返回字符串（P2-6修复）
        tax_rate = float(tax_rate)
        taxable_income = revenue - expenses + tax_adjustment
        if taxable_income <= 0:
            return 0.0  # 统一返回float（P0-4修复：原返回int 0）
        return round(taxable_income * tax_rate, 2)
    
    def generate_tax_worksheet(self):
        """生成税金计算表，使用data_extractor提取真实数据"""
        # 从data_extractor获取真实数据
        try:
            from data_extractor import extract_all_tax_data
            from file_finder import discover_month_files
            discovered = discover_month_files(self.base_path)
            ledger_name = discovered['余额表'].name if discovered.get('余额表') else "未找到"
            tax_aux_name = discovered['应交税费'].name if discovered.get('应交税费') else "未找到"
            # 优先用应交税费辅助表提取
            balance_path = discovered.get('应交税费') or discovered.get('余额表')
            # R22修复：查找利润表路径并传入，避免企业所得税数据缺失
            report_path = None
            fin_reports = discovered.get('财务报表', [])
            if isinstance(fin_reports, list):
                for r in fin_reports:
                    if 'M02' in r.name or '利润表' in r.name:
                        report_path = r
                        break
            if balance_path:
                tax_data = extract_all_tax_data(balance_path, report_path)
            else:
                tax_data = {}
        except Exception as e:
            logger.warning(f"数据提取失败，使用空值: {e}")
            tax_data = {}
            ledger_name = "未找到"
            tax_aux_name = "未找到"

        rates = _load_tax_rates()
        result = {
            "税金计算表": [
                {"项目": "计算日期", "值": datetime.now().strftime("%Y-%m-%d %H:%M:%S")},
                {"项目": "科目余额表", "值": ledger_name},
                {"项目": "税务辅助表", "值": tax_aux_name}
            ],
            "增值税": [
                {"税种": "销项税额", "金额": tax_data.get('销项税额', 0)},
                {"税种": "进项税额", "金额": tax_data.get('进项税额', 0)},
                {"税种": "应纳税额", "金额": tax_data.get('增值税应纳税额', 0)}
            ],
            "附加税": [
                {"税种": "城建税", "税率": f"{rates['城市维护建设税']*100:.0f}%", "金额": tax_data.get('城市维护建设税', 0)},
                {"税种": "教育费附加", "税率": f"{rates['教育费附加']*100:.0f}%", "金额": tax_data.get('教育费附加', 0)},
                {"税种": "地方教育附加", "税率": f"{rates['地方教育附加']*100:.0f}%", "金额": tax_data.get('地方教育附加', 0)}
            ],
            "企业所得税": [
                {"项目": "收入", "金额": tax_data.get('营业收入', 0)},
                {"项目": "成本费用", "金额": 0},
                {"项目": "应纳税所得额", "金额": tax_data.get('应纳税所得额', 0)},
                {"项目": "应纳税额", "金额": tax_data.get('应纳税额', 0)}
            ]
        }
        return result
    
    def export_to_excel(self, data, output_name=None):
        if output_name is None:
            output_name = f"税金计算结果_{datetime.now().strftime('%Y%m%d')}.xlsx"
        output_path = self.base_path / output_name
        with pd.ExcelWriter(output_path, engine='openpyxl') as writer:
            for sheet_name, sheet_data in data.items():
                if isinstance(sheet_data, list):
                    df = pd.DataFrame(sheet_data)
                elif isinstance(sheet_data, dict):
                    df = pd.DataFrame([sheet_data])
                else:
                    df = pd.DataFrame({"数据": [sheet_data]})
                df.to_excel(writer, sheet_name=sheet_name[:31], index=False)
        return output_path

def main():
    # 使用当前脚本所在目录的父目录作为默认路径
    default_path = Path(__file__).parent.parent
    calculator = TaxCalculator(default_path)
    result = calculator.generate_tax_worksheet()
    output_path = calculator.export_to_excel(result)
    logger.info(f"税金计算完成，已导出到: {output_path}")
    return result

if __name__ == "__main__":
    main()
