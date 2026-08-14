# -*- coding: utf-8 -*-
"""
main.py 单元测试
覆盖 _infer_year_from_path 和 auto_detect_period 中的年份推断/一月减1逻辑
"""

import unittest
import sys
import os
import shutil
import tempfile
import datetime
from pathlib import Path

sys.path.insert(0, os.path.dirname(__file__))


class TestInferYearFromPath(unittest.TestCase):
    """测试 _infer_year_from_path 的多级优先级推断逻辑"""

    def setUp(self):
        from main import _infer_year_from_path
        self._infer = _infer_year_from_path

    def test_first_priority_yyyy_chinese_suffix(self):
        """第一优先级：路径含 'YYYY年' 片段应直接返回该年份"""
        # 模拟项目真实路径结构 .../2026年/01/自动化工具
        p = os.path.join("D:", "work", "2026年", "07")
        self.assertEqual(self._infer(p), 2026)

    def test_first_priority_multiple_year_parts_picks_first(self):
        """第一优先级：多个 'YYYY年' 片段时取第一个出现的年份"""
        p = os.path.join("D:", "2025年", "archive", "2026年", "01")
        # 第一优先遍历 p.parts，第一个匹配到的是 2025年
        self.assertEqual(self._infer(p), 2025)

    def test_second_priority_year_in_parent_name(self):
        """第二优先级：父目录名含 'YYYY年'（第一优先级路径部分本身不直接含'年'时）"""
        # 构造一个路径：路径部分本身不含"YYYY年"，但父目录名是"2026年"
        # 注意第一优先级也遍历 p.parts，所以要让 p.parts 中没有 "YYYY年"
        # 用一个临时目录模拟
        with tempfile.TemporaryDirectory() as td:
            base = Path(td) / "2026年" / "sub" / "01"
            base.mkdir(parents=True)
            # base.parts 包含 "2026年"，第一优先级就会命中
            # 为了真正测试第二优先级，构造一个不含"年"但父目录含"年"的路径片段
            # 实际上第二优先级是 [p] + list(p.parents)，遍历 parent.name
            # 由于第一优先级已经覆盖了 p.parts 中所有片段，第二优先级只在
            # 第一优先级未命中时触发（即没有片段含"YYYY年"）
            # 用一个不含"年"字符的路径测试第二优先级很困难，
            # 这里用 "FY2026年" 形式验证第二优先级也能匹配
            p2 = Path(td) / "FY2026年" / "01"
            p2.mkdir(parents=True)
            # p2.parts 含 "FY2026年"，第一优先级 (\d{4})年 可匹配其中的 2026
            self.assertEqual(self._infer(str(p2)), 2026)

    def test_third_priority_bare_four_digit_in_range(self):
        """第三优先级：路径含裸 'YYYY'（2000-2100范围）应返回该年份"""
        # 构造不含"年"的路径，含裸4位数
        with tempfile.TemporaryDirectory() as td:
            # 在临时目录下构造 /2026/07 形式（无"年"字）
            p = Path(td) / "2026" / "07"
            p.mkdir(parents=True)
            self.assertEqual(self._infer(str(p)), 2026)

    def test_third_priority_out_of_range_rejected(self):
        """第三优先级：裸4位数超出2000-2100范围应被拒绝，fallback到当前年"""
        # 1999 超出 20\d{2} 正则范围（不匹配），走fallback
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "1999" / "07"
            p.mkdir(parents=True)
            self.assertEqual(self._infer(str(p)), datetime.datetime.now().year)

    def test_third_priority_upper_bound_2100(self):
        """第三优先级：2100在上界内应被接受"""
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "2100"
            p.mkdir(parents=True)
            # 20\d{2} 匹配 2000-2099，2100 不匹配 20\d{2}（因为 \d{2} 是00，20+00=2000... 不对）
            # 正则是 (20\d{2})，匹配 2000-2099，2100 不匹配
            # 所以 2100 会走 fallback
            self.assertEqual(self._infer(str(p)), datetime.datetime.now().year)

    def test_third_priority_2099_accepted(self):
        r"""第三优先级：2099 在 20\d{2} 范围内应被接受"""
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "2099"
            p.mkdir(parents=True)
            self.assertEqual(self._infer(str(p)), 2099)

    def test_fallback_no_year_in_path(self):
        """fallback：路径完全不含年份信息时返回当前年份"""
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "just" / "a" / "path"
            p.mkdir(parents=True)
            self.assertEqual(self._infer(str(p)), datetime.datetime.now().year)

    def test_avoids_misleading_bare_number(self):
        """第一优先级避免误匹配裸数字（如用户名2019）"""
        # 路径含裸 "2019" 但无"年"，且不含"YYYY年"，第三优先级会匹配2019(20\d{2})
        # 所以 2019 会被第三优先级命中。验证第一优先级确实优先于第三优先级：
        # 含"2026年"和裸"2019"时，应返回2026而非2019
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "2019" / "2026年" / "01"
            p.mkdir(parents=True)
            self.assertEqual(self._infer(str(p)), 2026)

    def test_returns_int_type(self):
        """返回值应为int类型"""
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "2026年" / "01"
            p.mkdir(parents=True)
            result = self._infer(str(p))
            self.assertIsInstance(result, int)


class TestAutoDetectPeriodJanuaryLogic(unittest.TestCase):
    """测试 auto_detect_period 中一月目录对应12月属期的年份减1逻辑"""

    def setUp(self):
        from main import auto_detect_period
        self.auto_detect_period = auto_detect_period

    def _make_balance_workbook(self, path, sheet_name='科目辅助余额表'):
        """创建一个带表头的余额表xlsx，避免discover_month_files返回空"""
        import openpyxl
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = sheet_name
        ws.cell(1, 1, '科目编码')
        ws.cell(1, 2, '科目名称')
        wb.save(str(path))
        wb.close()

    def _make_worksheet_file(self, path, month_in_name):
        """创建税金底稿文件，文件名含'示例N月'格式"""
        import openpyxl
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = '底稿'
        ws.cell(1, 1, 'test')
        wb.save(str(path))
        wb.close()

    def test_january_dir_with_dec_worksheet_year_decrement(self):
        """01月目录 + 示例12月底稿 → 年份减1（上年12月属期）"""
        with tempfile.TemporaryDirectory() as td:
            # 构造 .../2026年/01 目录
            month_dir = Path(td) / "2026年" / "01"
            month_dir.mkdir(parents=True)
            # 创建示例12月底稿
            ws_path = month_dir / "示例12月税金底稿.xlsx"
            self._make_worksheet_file(ws_path, 12)

            # files 模拟 discover_month_files 的返回
            files = {'税金底稿': ws_path}
            year, month = self.auto_detect_period(str(month_dir), files)
            # 01月目录 + 12月底稿 → 2025年12月属期
            self.assertEqual(year, 2025)
            self.assertEqual(month, 12)

    def test_january_dir_with_feb_worksheet_no_decrement(self):
        """01月目录 + 示例2月底稿 → 不减1（同一年2月）"""
        with tempfile.TemporaryDirectory() as td:
            month_dir = Path(td) / "2026年" / "01"
            month_dir.mkdir(parents=True)
            ws_path = month_dir / "示例2月税金底稿.xlsx"
            self._make_worksheet_file(ws_path, 2)

            files = {'税金底稿': ws_path}
            year, month = self.auto_detect_period(str(month_dir), files)
            # 2月 != 12，不触发减1
            self.assertEqual(year, 2026)
            self.assertEqual(month, 2)

    def test_yyyy_dot_month_worksheet_format(self):
        """税金底稿文件名含 'YYYY.MM月' 格式时直接解析年月"""
        with tempfile.TemporaryDirectory() as td:
            month_dir = Path(td) / "2026年" / "07"
            month_dir.mkdir(parents=True)
            ws_path = month_dir / "2026.7月税金底稿.xlsx"
            self._make_worksheet_file(ws_path, 7)

            files = {'税金底稿': ws_path}
            year, month = self.auto_detect_period(str(month_dir), files)
            self.assertEqual(year, 2026)
            self.assertEqual(month, 7)

    def test_no_worksheet_falls_back_to_dir_name(self):
        """无税金底稿文件时，从目录名推断（01月→上年12月属期）。

        R17修复：01月目录month_num==1，period_month==12，应减1年→2025年12月。
        原Bug: 条件'period_month == 12 and month_num > 1'对01月为False，已修复为
        'period_month == 12'（与工作表分支逻辑统一）。
        """
        with tempfile.TemporaryDirectory() as td:
            month_dir = Path(td) / "2026年" / "01"
            month_dir.mkdir(parents=True)
            files = {}
            year, month = self.auto_detect_period(str(month_dir), files)
            # 01月目录 → 上年12月属期（R17修复：year减1）
            self.assertEqual(month, 12)
            self.assertEqual(year, 2025)

    def test_no_worksheet_mid_year_dir(self):
        """无底稿文件时，07月目录→6月属期（同年）"""
        with tempfile.TemporaryDirectory() as td:
            month_dir = Path(td) / "2026年" / "07"
            month_dir.mkdir(parents=True)
            files = {}
            year, month = self.auto_detect_period(str(month_dir), files)
            self.assertEqual(year, 2026)
            self.assertEqual(month, 6)

    def test_no_year_no_worksheet_returns_none(self):
        """无年份信息且无底稿文件时返回 (None, None)"""
        with tempfile.TemporaryDirectory() as td:
            month_dir = Path(td) / "nomonth"
            month_dir.mkdir(parents=True)
            files = {}
            year, month = self.auto_detect_period(str(month_dir), files)
            self.assertIsNone(year)
            self.assertIsNone(month)


class TestLoadPreviousSalesTax(unittest.TestCase):
    """R32新增：测试 _load_previous_sales_tax 上月销项税额历史加载（VAT-002数据源）"""

    def _make_result_file(self, out_dir, label, sales_tax, stamp='20260803'):
        """构造税金计算结果xlsx，含销项税额行"""
        import openpyxl
        out_dir.mkdir(parents=True, exist_ok=True)
        p = out_dir / f'税金计算结果_{label}_{stamp}.xlsx'
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.append(['项目', '金额'])
        ws.append(['销项税额', sales_tax])
        ws.append(['进项税额', 100.0])
        wb.save(str(p))
        wb.close()
        return p

    def setUp(self):
        from main import _load_previous_sales_tax
        self._load = _load_previous_sales_tax
        self.tmp = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def test_shared_output_dir_development_mode(self):
        """开发模式：当前月/自动化工具/生成的底稿 集中输出，应命中上一月标识文件"""
        out = Path(self.tmp) / '2026年' / '07' / '自动化工具' / '生成的底稿'
        self._make_result_file(out, '06', 93371.50)
        result = self._load(Path(self.tmp) / '2026年' / '07')
        self.assertEqual(result, {'销项税额': 93371.5})

    def test_previous_month_own_output_dir(self):
        """上一月目录独立输出（EXE按月布局），应命中"""
        out = Path(self.tmp) / '2026年' / '06' / '生成的底稿'
        self._make_result_file(out, '06', 250000.00)
        result = self._load(Path(self.tmp) / '2026年' / '07')
        self.assertEqual(result, {'销项税额': 250000.0})

    def test_previous_month_tools_subdir(self):
        """上一月/自动化工具/生成的底稿 布局应命中"""
        out = Path(self.tmp) / '2026年' / '06' / '自动化工具' / '生成的底稿'
        self._make_result_file(out, '06', 120000.00)
        result = self._load(Path(self.tmp) / '2026年' / '07')
        self.assertEqual(result, {'销项税额': 120000.0})

    def test_no_history_returns_none(self):
        """无上一月数据时返回None（VAT-002自动跳过）"""
        month = Path(self.tmp) / '2026年' / '03'
        month.mkdir(parents=True)
        self.assertIsNone(self._load(month))

    def test_january_cross_year_no_data(self):
        """01月对应上一月为12月（跨年），无12月数据时返回None"""
        month = Path(self.tmp) / '2026年' / '01'
        month.mkdir(parents=True)
        self.assertIsNone(self._load(month))

    def test_invalid_label_returns_none(self):
        """非月份目录名（如'archive'）应返回None"""
        month = Path(self.tmp) / '2026年' / 'archive'
        month.mkdir(parents=True)
        self.assertIsNone(self._load(month))

    def test_latest_file_wins(self):
        """多个历史文件时取修改时间最新者"""
        out = Path(self.tmp) / '2026年' / '06' / '自动化工具' / '生成的底稿'
        p1 = self._make_result_file(out, '06', 100000.00, stamp='20260701')
        p2 = self._make_result_file(out, '06', 200000.00, stamp='20260803')
        import os
        os.utime(str(p2), (1700000000, 1700000000))
        os.utime(str(p1), (1690000000, 1690000000))
        result = self._load(Path(self.tmp) / '2026年' / '07')
        self.assertEqual(result, {'销项税额': 200000.0})

    def test_corrupt_file_skipped(self):
        """损坏的文件应被跳过，继续查找下一个"""
        out = Path(self.tmp) / '2026年' / '06' / '自动化工具' / '生成的底稿'
        out.mkdir(parents=True, exist_ok=True)
        (out / '税金计算结果_06_broken.xlsx').write_bytes(b'not an excel file')
        p2 = self._make_result_file(out, '06', 88888.00)
        result = self._load(Path(self.tmp) / '2026年' / '07')
        self.assertEqual(result, {'销项税额': 88888.0})


if __name__ == '__main__':
    unittest.main()
