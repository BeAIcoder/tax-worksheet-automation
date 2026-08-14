# -*- coding: utf-8 -*-
"""
tax_validator 模块测试（R31新增）
覆盖: 全规则通过/失败/跳过/边界值/历史波动/字符串兼容/汇总统计/报告导出
"""
import unittest
import tempfile
import shutil
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).parent))

from tax_validator import (validate_tax_data, summarize_results,
                           format_validation_report, export_validation_report)


def make_normal_data(**overrides):
    """构造一组全部校验规则均通过的标准税务数据。"""
    data = {
        '销项税额': 100000.0,
        '进项税额': 60000.0,
        '进项税额转出': 0.0,
        '上期留抵税额': 0.0,
        '增值税应纳税额': 40000.0,
        '增值税净额(含留抵)': 40000.0,
        '营业收入': 1000000.0,        # 销项/收入 = 10%，在5%-15%区间
        '城市维护建设税': 2800.0,     # 40000×0.07
        '教育费附加': 1200.0,         # 40000×0.03
        '地方教育附加': 800.0,        # 40000×0.02
        '附加税合计': 4800.0,
        '利润总额': 300000.0,
        '应纳税所得额': 300000.0,
        '应纳税额': 75000.0,          # 300000×0.25
        # R32新增：利润表明细行（REL-003勾稽数据充分性）
        # 勾稽: 1000000 - 600000 = 400000 - 100000(信用减值损失) = 300000 ✓
        '营业总收入': 1000000.0,
        '营业总成本': 600000.0,
        '信用减值损失': -100000.0,
    }
    data.update(overrides)
    return data


class TestTaxValidatorPass(unittest.TestCase):

    def test_normal_data_all_pass(self):
        """标准数据应全部通过（含REL-001/002勾稽规则）"""
        results = validate_tax_data(make_normal_data())
        failed = [r for r in results if r['status'] == '失败']
        self.assertEqual(failed, [], f"存在未通过规则: {[(r['rule'], r['message']) for r in failed]}")

    def test_all_rules_present(self):
        """应覆盖校验规则说明文档的核心规则编号"""
        results = validate_tax_data(make_normal_data())
        rules = {r['rule'] for r in results}
        for expected in ['VAT-001', 'VAT-003', 'VAT-004', 'VAT-005', 'VAT-007',
                         'VAT-009', 'ADD-001', 'ADD-002', 'ADD-003', 'ADD-004',
                         'ADD-005', 'IT-007', 'REL-001', 'REL-002', 'REL-003']:
            self.assertIn(expected, rules, f"缺少规则 {expected}")


class TestTaxValidatorFail(unittest.TestCase):

    def test_negative_sales_tax_fails(self):
        """VAT-001 销项税额为负应失败"""
        results = validate_tax_data(make_normal_data(销项税额=-100.0))
        r = next(r for r in results if r['rule'] == 'VAT-001')
        self.assertEqual(r['status'], '失败')

    def test_sales_revenue_ratio_too_high(self):
        """VAT-003 销项/收入比超上限应失败"""
        results = validate_tax_data(make_normal_data(营业收入=500000.0))  # 比值20%
        r = next(r for r in results if r['rule'] == 'VAT-003')
        self.assertEqual(r['status'], '失败')

    def test_sales_revenue_ratio_too_low(self):
        """VAT-003 销项/收入比低于下限应失败"""
        results = validate_tax_data(make_normal_data(营业收入=3000000.0))  # 比值3.3%
        r = next(r for r in results if r['rule'] == 'VAT-003')
        self.assertEqual(r['status'], '失败')

    def test_negative_input_tax_fails(self):
        """VAT-004 进项税额为负应失败"""
        results = validate_tax_data(make_normal_data(进项税额=-50.0))
        r = next(r for r in results if r['rule'] == 'VAT-004')
        self.assertEqual(r['status'], '失败')

    def test_input_tax_exceeds_limit(self):
        """VAT-005 进项税额超过销项×1.5应失败"""
        results = validate_tax_data(make_normal_data(进项税额=160000.0))  # >150000
        r = next(r for r in results if r['rule'] == 'VAT-005')
        self.assertEqual(r['status'], '失败')

    def test_vat_articulation_mismatch(self):
        """VAT-007/REL-001 增值税勾稽不一致应失败"""
        results = validate_tax_data(make_normal_data(**{'增值税净额(含留抵)': 99999.0}))
        self.assertEqual(next(r for r in results if r['rule'] == 'VAT-007')['status'], '失败')
        self.assertEqual(next(r for r in results if r['rule'] == 'REL-001')['status'], '失败')

    def test_vat_burden_out_of_range(self):
        """VAT-009 增值税税负率超界应失败（应纳税额/收入=8%>5%）"""
        results = validate_tax_data(make_normal_data(
            进项税额=20000.0, 增值税应纳税额=80000.0, **{'增值税净额(含留抵)': 80000.0},
            城市维护建设税=5600.0, 教育费附加=2400.0, 地方教育附加=1600.0, 附加税合计=9600.0))
        r = next(r for r in results if r['rule'] == 'VAT-009')
        self.assertEqual(r['status'], '失败')

    def test_city_tax_rate_mismatch(self):
        """ADD-001 城建税金额与税率不符应失败"""
        results = validate_tax_data(make_normal_data(城市维护建设税=3000.0))  # 应为2800
        r = next(r for r in results if r['rule'] == 'ADD-001')
        self.assertEqual(r['status'], '失败')

    def test_add_total_mismatch(self):
        """ADD-004/REL-002 附加税合计不符应失败"""
        results = validate_tax_data(make_normal_data(附加税合计=5000.0))  # 应为4800
        self.assertEqual(next(r for r in results if r['rule'] == 'ADD-004')['status'], '失败')
        self.assertEqual(next(r for r in results if r['rule'] == 'REL-002')['status'], '失败')

    def test_composite_burden_out_of_range(self):
        """ADD-005 综合税负率超界应失败（(8万+0.96万)/100万=8.96%>6%）"""
        results = validate_tax_data(make_normal_data(
            进项税额=20000.0, 增值税应纳税额=80000.0, **{'增值税净额(含留抵)': 80000.0},
            城市维护建设税=5600.0, 教育费附加=2400.0, 地方教育附加=1600.0, 附加税合计=9600.0))
        r = next(r for r in results if r['rule'] == 'ADD-005')
        self.assertEqual(r['status'], '失败')

    def test_income_tax_rate_mismatch(self):
        """IT-007 企业所得税金额与税率不符应失败"""
        results = validate_tax_data(make_normal_data(应纳税额=80000.0))  # 应为75000
        r = next(r for r in results if r['rule'] == 'IT-007')
        self.assertEqual(r['status'], '失败')


class TestTaxValidatorSkipAndBoundary(unittest.TestCase):

    def test_zero_revenue_rules_skipped(self):
        """营业收入为0时比率类规则应跳过而非误报失败"""
        results = validate_tax_data(make_normal_data(营业收入=0.0))
        for rule in ['VAT-003', 'VAT-009', 'ADD-005']:
            r = next(r for r in results if r['rule'] == rule)
            self.assertEqual(r['status'], '跳过', f"{rule} 应跳过")

    def test_loss_income_tax_skipped(self):
        """应纳税所得额<=0时 IT-007 应跳过"""
        results = validate_tax_data(make_normal_data(应纳税所得额=-50000.0, 应纳税额=0.0))
        r = next(r for r in results if r['rule'] == 'IT-007')
        self.assertEqual(r['status'], '跳过')

    def test_boundary_values_pass(self):
        """恰好等于阈值边界应通过（销项/收入=15%、税负率=5%）"""
        results = validate_tax_data(make_normal_data(
            营业收入=666666.67,              # 销项/收入 = 15% 边界
            进项税额=66666.67,
            增值税应纳税额=33333.33,          # 税负率 = 5% 边界
            **{'增值税净额(含留抵)': 33333.33},
            城市维护建设税=2333.33,          # 33333.33×0.07
            教育费附加=1000.00,              # 33333.33×0.03
            地方教育附加=666.67,             # 33333.33×0.02
            附加税合计=4000.00))
        self.assertEqual(next(r for r in results if r['rule'] == 'VAT-003')['status'], '通过')
        self.assertEqual(next(r for r in results if r['rule'] == 'VAT-009')['status'], '通过')

    def test_history_within_variance_pass(self):
        """history 传参且波动在±30%内 VAT-002 通过"""
        results = validate_tax_data(make_normal_data(), history={'销项税额': 90000.0})  # +11%
        r = next(r for r in results if r['rule'] == 'VAT-002')
        self.assertEqual(r['status'], '通过')

    def test_history_exceeds_variance_fails(self):
        """history 传参且波动超±30% VAT-002 失败"""
        results = validate_tax_data(make_normal_data(), history={'销项税额': 50000.0})  # +100%
        r = next(r for r in results if r['rule'] == 'VAT-002')
        self.assertEqual(r['status'], '失败')

    def test_history_missing_skipped(self):
        """未传 history 时 VAT-002 跳过"""
        results = validate_tax_data(make_normal_data())
        r = next(r for r in results if r['rule'] == 'VAT-002')
        self.assertEqual(r['status'], '跳过')

    def test_string_values_compatible(self):
        """字符串数字输入应兼容（_to_float 转换）"""
        data = make_normal_data()
        for k in ['销项税额', '进项税额', '营业收入']:
            data[k] = str(data[k])
        results = validate_tax_data(data)
        failed = [r for r in results if r['status'] == '失败']
        self.assertEqual(failed, [])


class TestRel003ProfitArticulation(unittest.TestCase):
    """R32新增：REL-003 利润总额勾稽（data_extractor提取成本费用明细后生效）"""

    def test_normal_articulation_passes(self):
        """标准数据（含营业总成本/信用减值损失）勾稽应通过"""
        results = validate_tax_data(make_normal_data())
        r = next(r for r in results if r['rule'] == 'REL-003')
        self.assertEqual(r['status'], '通过', f"REL-003应通过: {r['message']}")

    def test_profit_mismatch_fails(self):
        """利润总额与勾稽值不一致应失败"""
        results = validate_tax_data(make_normal_data(利润总额=350000.0))  # 勾稽应为300000
        r = next(r for r in results if r['rule'] == 'REL-003')
        self.assertEqual(r['status'], '失败')
        self.assertEqual(r['severity'], '高')

    def test_missing_cost_rows_skipped(self):
        """未提取到成本费用明细（收入/成本行缺失）应跳过"""
        data = make_normal_data()
        # 模拟利润表未提取到任何成本侧行
        for k in ['营业总收入', '营业总成本', '营业成本', '税金及附加',
                  '销售费用', '管理费用', '财务费用']:
            data.pop(k, None)
        data.pop('营业收入', None)
        results = validate_tax_data(data)
        r = next(r for r in results if r['rule'] == 'REL-003')
        self.assertEqual(r['status'], '跳过')

    def test_missing_profit_row_skipped(self):
        """未提取到利润总额行（行缺失≠数值0）应跳过而非失败"""
        data = make_normal_data()
        data.pop('利润总额', None)  # 模拟利润表无"利润总额"行
        results = validate_tax_data(data)
        r = next(r for r in results if r['rule'] == 'REL-003')
        self.assertEqual(r['status'], '跳过')

    def test_credit_loss_negative_handling(self):
        """信用减值损失为负（损失以-号填列）应正确参与勾稽"""
        results = validate_tax_data(make_normal_data(
            营业总收入=1000000.0, 营业总成本=600000.0, 信用减值损失=-100000.0))
        r = next(r for r in results if r['rule'] == 'REL-003')
        self.assertEqual(r['status'], '通过', f"REL-003应通过: {r['message']}")

    def test_compute_profit_articulation(self):
        """勾稽函数应按 收入-成本±其他 计算"""
        from tax_validator import _compute_profit_articulation
        data = make_normal_data()
        computed = _compute_profit_articulation(data)
        self.assertAlmostEqual(computed, 300000.0, places=2)

    def test_compute_profit_articulation_detail_cost_fallback(self):
        """无营业总成本汇总行时，应由明细行拼装成本侧"""
        from tax_validator import _compute_profit_articulation
        data = make_normal_data()
        data.pop('营业总成本')
        data.update({'营业成本': 400000.0, '税金及附加': 50000.0,
                     '销售费用': 100000.0, '管理费用': 50000.0})  # 合计600000
        computed = _compute_profit_articulation(data)
        self.assertAlmostEqual(computed, 300000.0, places=2)

    def test_compute_profit_articulation_operating_outside(self):
        """营业外收入/支出应参与利润总额计算"""
        from tax_validator import _compute_profit_articulation
        data = make_normal_data(营业外收入=20000.0, 营业外支出=5000.0)
        computed = _compute_profit_articulation(data)
        self.assertAlmostEqual(computed, 315000.0, places=2)


class TestTaxValidatorReport(unittest.TestCase):

    def setUp(self):
        self.temp_dir = Path(tempfile.mkdtemp())

    def tearDown(self):
        shutil.rmtree(self.temp_dir)

    def test_summarize_results(self):
        """汇总统计应正确计数"""
        results = validate_tax_data(make_normal_data(销项税额=-1.0))
        summary = summarize_results(results)
        self.assertEqual(summary['总规则数'], len(results))
        self.assertGreaterEqual(summary['失败'], 1)
        self.assertGreaterEqual(summary['高严重度失败'], 1)  # VAT-001为高严重度
        self.assertFalse(summary['全部通过'])

    def test_summarize_all_pass(self):
        """全部通过时 全部通过=True"""
        results = validate_tax_data(make_normal_data())
        self.assertTrue(summarize_results(results)['全部通过'])

    def test_format_report_contains_rule_ids(self):
        """文本报告应包含规则编号与统计行"""
        results = validate_tax_data(make_normal_data())
        text = format_validation_report(results)
        self.assertIn('VAT-001', text)
        self.assertIn('总规则数', text)

    def test_export_validation_report(self):
        """校验报告应导出xlsx且包含结果与汇总两个sheet"""
        results = validate_tax_data(make_normal_data())
        out = export_validation_report(results, self.temp_dir, '08')
        self.assertTrue(out.exists())
        import openpyxl
        wb = openpyxl.load_workbook(str(out), read_only=True)
        self.assertIn('校验结果', wb.sheetnames)
        self.assertIn('汇总', wb.sheetnames)
        wb.close()


if __name__ == '__main__':
    unittest.main()
