# 税金底稿自动化填报系统（泛用版 v6.2）

## 📋 项目简介

示例商业管理有限公司税务申报自动化工具。通过 Python 自动化实现月度/季度税务申报全流程数字化：**BIP数据导出 → 数据清洗 → 计算 → 回填 → 校验 → 底稿生成**，每月零修改复用。

> **v6.2 重大更新（2026-08-04）：** 5项增强全部落地。①**REL-003利润勾稽落地**：`data_extractor` 新增利润表明细提取（营业总成本/税金及附加/期间费用/营业外收支），`tax_validator` 按 收入-成本-费用±其他 实际勾稽（01月真实数据勾稽一致）；②**VAT-002历史自动加载**：月度校验自动加载上一月销项税额作为同比基准（跨月目录推断，02月验证捕获 −73.1% 异常波动）；③**校验进全流程**：`--all` 结果汇总与 GUI 日志区均展示校验统计；④**利润表损坏降级**：M02 样式表 XML 非法不再阻断计算；⑤**EXE重新打包**：`tax_validator` 已打包进 EXE（145MB onedir），GUI 启动验证通过；03/05月数据缺失说明更新补全方案。**168→194 测试全部通过**。

> **v6.1 重大更新（2026-08-04）：** 校验规则系统级落地。新增 `tax_validator.py`，将《校验规则说明.md》中 VAT-001~009/ADD-001~005/IT-007/REL-001~003 共16条规则实现为自动校验：`--calc` 计算后自动执行，阈值从 config.json 读取（零硬编码），失败项显性告警并导出 `税金校验报告_月份_日期.xlsx`（原子保存），数据不足场景标记"跳过"不误报。新增24个校验测试，**144→168 全部通过**。清理 EXE 构建产物（build/dist/pyc 约232MB），01月目录 238MB→6.1MB。税务口径确认并固化：示例（含示例分公司、茶溪、园洲、金湾）实为一个经营主体、分账簿核算、缴税义务人为同一法人，合并申报为正确口径。

> **v6.0 重大更新（2026-08-04）：** 经30轮深度审计与优化，144个测试全部通过。新增DEBUG日志功能（RotatingFileHandler 10MB×5自动轮转+TAX_DEBUG=1启用DEBUG级别含文件名:行号+GUI日志区DEBUG级别自动切换）。重新打包EXE（26MB onedir模式），E2E打包后自动测试8/8全部通过。全流程端到端验证：--calc/--clean/--fill/--compare/--check/--all/--help全部实际运行通过。三个Excel写入点全部原子保存(清理/回填/比对)、线程安全缓存(Lock+双重检查锁)、辅助表优先(申报口径)、日记账格式检测、税金底稿全局选最新、GUI日志转发(GUILogHandler)、8项安全扫描全通过。01月财务数据验证：增值税162230.09、附加税19467.61。

## ✨ 核心特性

- 🤖 **BIP RPA导出** — `bip_exporter.py` 自动登录用友BIP，全选账簿，导出科目辅助余额表
- 🗂️ **自动文件发现** — `file_finder.py` 自动发现各月数据文件，兼容6种命名变体，多文件时优先选最大，线程安全缓存
- 📊 **动态数据提取** — `data_extractor.py` 从余额表按科目名称自动提取税务数据，支持本地格式+BIP导出格式，辅助表优先(申报口径)
- 🚀 **统一CLI入口** — `main.py --month-dir` 参数化，任意月份零修改运行
- 🧹 **Excel数据清理** — 清空数值保留公式，原子保存(防断电损坏)
- 🔄 **数据回填** — 从参考文件复制数据，跳过公式单元格，原子保存
- 🔢 **税费计算** — 增值税/附加税/企业所得税自动计算，税率从config.json读取，round一致
- ✅ **自动校验** — `tax_validator.py` 落地16条校验规则(VAT/ADD/IT/REL)，`--calc`/`--all`/GUI全流程自动执行，失败显性告警+导出校验报告，阈值从config.json读取；VAT-002自动加载上月销项税额历史基准，REL-003利润总额勾稽自动执行
- 🔍 **数据比对** — 文件哈希+Excel内容双重比对，Backup缺失检测
- 🖥️ **GUI界面** — Tkinter图形界面，支持「BIP导出」和「执行全流程」，校验统计展示在日志区，Enter/Escape竞态保护
- 🛡️ **安全加固** — 密码通过环境变量读取，文件验证，路径安全
- 📝 **DEBUG日志** — RotatingFileHandler(10MB×5自动轮转)，`set TAX_DEBUG=1`启用DEBUG级别含文件名:行号，GUI日志区实时显示
- ✅ **194个测试** — 全部通过（含32个R31/R32校验规则测试+8个上月历史加载测试+10个利润表提取/降级测试，覆盖边界值/跨模块一致性/错误路径/跨月泛用/DEBUG日志）

## 📦 安装依赖

```bash
pip install -r requirements.txt
# 核心依赖: pandas, openpyxl
# BIP导出还需: playwright (pip install playwright && python -m playwright install chromium)
# 季度财报还需: matplotlib, win32com (pywin32)
```

## 🚀 快速开始

### 命令行模式（推荐）

```bash
cd 01/自动化工具

# 全流程（BIP导出→计算→清理→回填→比对）
python main.py --month-dir ../08 --all

# 单独执行各步骤
python main.py --month-dir ../08 --export  # BIP数据导出
python main.py --month-dir ../08 --calc    # 仅计算税费
python main.py --month-dir ../08 --clean   # 仅清理底稿
python main.py --month-dir ../08 --fill    # 仅回填底稿
python main.py --month-dir ../08 --compare # 仅比对数据
python main.py --check                     # 系统健康检查

# 运行测试
python run_all_tests.py
```

### BIP导出环境变量设置

```bash
# 设置BIP登录密码（不存储在配置文件中）
set BIP_PASSWORD=your_password    # Windows
export BIP_PASSWORD=your_password  # Linux/Mac
```

### GUI模式

```bash
python gui_app_ultimate.py
# 选择数据源目录 → 点击「📤 BIP导出」或「🚀 执行全流程」
```

### 一键处理

```bash
python 一键处理.py              # 交互模式（输入"08 --calc"选择月份+操作）
python 一键处理.py 08 --all     # 处理08月全流程
python 一键处理.py test         # 运行测试
python 一键处理.py gui          # 启动GUI
```

### DEBUG日志

```bash
# 启用DEBUG模式（显示详细调试信息，含文件名:行号）
set TAX_DEBUG=1
python main.py --month-dir ../01 --calc

# 日志文件位置
# 开发模式: 自动化工具/logs/tax_tool.log
# EXE模式: EXE同级/logs/tax_tool.log
# 自动轮转: 10MB×5份，最大60MB
```

GUI模式下设置TAX_DEBUG=1后启动，GUI日志区自动显示DEBUG级别日志，并在启动时显示日志文件路径。

## 📁 模块说明

### 核心模块

| 模块 | 功能 |
|-----|------|
| `main.py` | 统一CLI入口，编排全流程（--export/--calc/--clean/--fill/--compare/--all/--check） |
| `file_finder.py` | 自动发现各月数据文件（余额表/应交税费/发票/底稿），线程安全缓存 |
| `data_extractor.py` | 从余额表按科目名称动态提取税务数据（辅助表优先/多分隔符/双格式） |
| `bip_exporter.py` | 用友BIP RPA导出（自动登录/全选账簿/科目级次/导出Excel/month_dir_override） |
| `excel_cleaner_v2.py` | Excel数据清理（保留公式/原子保存） |
| `fill_tax_worksheet_v2.py` | 数据回填（跳过公式/原子保存） |
| `data_comparator.py` | 文件哈希+Excel内容双重比对（Backup缺失检测） |
| `config_manager.py` | 配置管理+安全验证 |
| `log_config.py` | 统一日志系统 |
| `encoding_fix.py` | Windows控制台编码修复 |
| `system_checker.py` | 系统健康检查 |
| `tax_calculator.py` | 税费计算（税率从config读取/round与data_extractor一致） |
| `tax_validator.py` | 税务数据自动校验（16条规则：VAT/ADD/IT/REL，R31新增；VAT-002历史/REL-003利润勾稽，R32增强） |
| `gui_app_ultimate.py` | 终极版GUI（BIP导出+执行全流程/Enter/Escape竞态保护） |
| `一键处理.py` | 跨平台交互式启动脚本 |
| `run_all_tests.py` | 测试运行器（自动发现） |
| `app_paths.py` | 冻结/非冻结双模式路径解析 |

### 测试模块（13个，194个用例）

| 模块 | 用例数 | 覆盖范围 |
|-----|:------:|---------|
| `test_main.py` | 24 | `_infer_year_from_path`全优先级+1月period减1逻辑+上月历史加载8项(R32) |
| `test_file_finder.py` | 9 | 01-08月文件发现+03月缺失检测 |
| `test_data_extractor.py` | 49 | VAT提取+`_to_float`边界+`_parse_amount`兼容+利润表exists+利润表明细提取(R32)+损坏文件降级(R32) |
| `test_data_comparator.py` | 6 | 哈希比对+内容差异检测+backup防护 |
| `test_tax_calculator.py` | 32 | VAT/附加税/所得税+round跨模块一致性+字符串税率 |
| `test_config_manager.py` | 10 | 配置管理+路径安全 |
| `test_full_workflow.py` | 5 | 端到端+泛用性+征期推断+无硬编码 |
| `test_integration.py` | 2 | 集成测试 |
| `test_log_config.py` | 7 | 日志系统+level验证+DEBUG模式检测+RotatingFileHandler |
| `test_excel_cleaner.py` | 16 | 清理内容正确性+dry_run+原子保存+幂等性 |
| `test_fill_worksheet.py` | 2 | 数据回填 |
| `test_tax_validator.py` | 32 | 校验规则落地（通过/失败/跳过/边界/历史波动/REL-003利润勾稽8项/报告导出，R31/R32新增） |

### 归档模块（archive/，13个）

| 模块 | 说明 |
|-----|------|
| `archive/excel_cleaner.py` | v1版本 |
| `archive/fill_tax_worksheet.py` | v1版本 |
| `archive/gui_app.py` | 旧GUI |
| `archive/gui_app_modern.py` | 旧GUI |
| `archive/gui_version_selector.py` | 旧GUI选择器 |
| `archive/full_tax_filler.py` | 与data_extractor重复 |
| `archive/tax_return_filler.py` | 含空壳实现 |
| `archive/tax_worksheet_complete.py` | 与data_extractor重复 |
| `archive/financial_reports.py` | 无人引用 |
| `archive/compare_analysis.py` | 与data_comparator重叠 |
| `archive/analyze_sources.py` | 调试脚本 |
| `archive/analyze_tax_worksheet.py` | 调试脚本 |
| `archive/code_analyzer.py` | 工具自身有bug |

## 🔧 配置说明

### config.json（税率配置）

```json
{
  "tax_rates": {
    "city_maintenance": 0.07,
    "education": 0.03,
    "local_education": 0.02,
    "corporate_income_tax": 0.25
  },
  "validation": {
    "tolerance": 0.01,
    "thresholds": {
      "sales_revenue_ratio_min": 0.05,
      "sales_revenue_ratio_max": 0.15,
      "input_sales_ratio_max": 1.5,
      "vat_burden_min": 0.01,
      "vat_burden_max": 0.05,
      "composite_burden_min": 0.012,
      "composite_burden_max": 0.06,
      "history_variance": 0.30
    }
  }
}
```

### config_rpa.json（BIP RPA配置）

- 密码通过环境变量 `BIP_PASSWORD` 读取，**不存储在配置文件中**
- 导出项：科目辅助余额表（启用）、余额表（禁用）、抵扣勾选发票（电子税务局，禁用）

## 📊 验证结果

### 数据提取验证

| 月份 | 余额表类型 | 格式 | 销项税额 | 进项税额 | 状态 |
|:----:|:---------:|:----:|:--------:|:--------:|:----:|
| 01月 | 辅助余额表 | 本地 | 309,703.26 | 226,295.44 | ✅ |
| 08月 | 科目辅助余额表 | BIP导出 | 动态提取 | 动态提取 | ✅ |

## 🏗️ 架构

```
统一CLI入口: main.py --month-dir ../XX --all
    │
    ├── BIP导出: bip_exporter.py (RPA自动化)
    │     登录→全选账簿→一至末级→导出Excel
    │
    ├── 文件发现层: file_finder.py
    │     discover_month_files() → 自动发现数据文件
    │
    ├── 数据提取层: data_extractor.py
    │     extract_vat_data() → 本地格式+BIP格式自动检测
    │
    ├── 数据处理层:
    │     excel_cleaner_v2 (清理) / fill_tax_worksheet_v2 (回填)
    │     data_comparator (哈希+内容双重比对)
    │
    ├── GUI层:
    │     gui_app_ultimate.py (📤 BIP导出 + 🚀 执行全流程)
    │
    └── 测试层: 194个测试全通过
```

## 📝 变更历史

| 日期 | 版本 | 变更 |
|------|------|------|
| 2026-02-15 | v1.0 | 初始版本（含硬编码） |
| 2026-02-25 | v1.1 | 添加config_manager安全验证 |
| 2026-07-29 | v2.0 | 零硬编码重构：file_finder + data_extractor + main.py参数化 |
| 2026-07-30 | v2.1 | BIP RPA导出（账簿全选+科目级次+期间动态计算） |
| 2026-07-31 | **v3.0** | **9轮深度改进：归档冗余模块、密码环境变量、bip接入main.py、60个测试** |
| 2026-07-31 | **v3.1** | **EXE打包：app_paths路径兼容、subprocess→直接调用、单文件69MB+onedir 142MB** |
| 2026-07-31 | **v3.2** | **P0/P1全量修复：8个P0关键bug+6个P1修复，run_all短路、full表去重、留抵保留、GUI后台线程、60个测试全部通过** |
| 2026-07-31 | **v3.3** | **深度审查+效率优化：3个P0+8个P1+8个P2修复，self.files陈旧、header_row+1防漏行、discover缓存1.7x加速、tax_calculator统一语义、_to_float支持逗号/括号、TOCTOU防护** |
| 2026-08-03 | **v4.0** | **R13-R17深度审计：Excel原子保存、线程安全缓存、辅助表优先、BIP路径修复(month_dir_override)、1月年份推断修复、5个假绿测试修复、80个新测试(60→141)** |
| 2026-08-03 | **v4.1** | **R18跨月泛用：日记账格式检测(_is_journal_format回退余额表)、税金底稿全局选最新(prefer_latest_date)、sys.exit改raise(FileNotFoundError)兼容GUI** |
| 2026-08-03 | **v4.2** | **R19-R22最终精审：EXE兼容验证(8/8通过)、跨月端到端(02-08月6/7可运行)、10项代码异味清零、system_checker只读检查(不再破坏数据)、输出文件加月份标识(防覆盖)、config单例线程安全(双重检查锁)、tax_calculator传利润表路径 |
| 2026-08-03 | **v5.0** | **R23-R26全流程验证+GUI/打包审计：--clean/--fill/--all端到端(10861单元格清空/回填一致)、8项安全扫描全通过(无密码泄露/eval/subprocess/pickle/SQL注入)、GUI线程SystemExit修复(bip_exporter.load_config改raise)、一键处理交互模式支持操作参数+EOFError防护、build.spec hiddenimports补全14个本地模块+numpy子模块 |
| 2026-08-03 | **v5.1** | **R27 GUI日志转发：GUILogHandler(logging.Handler)通过root.after()线程安全转发工作线程日志到GUI日志区，用户在GUI中执行全流程时能看到实时进度日志 |
| 2026-08-03 | **v5.2** | **R28 GUILogHandler回归验证+文档核对：验证emit线程安全/异常保护/日志不重复/特殊字符安全/test不受影响/无调试残留；修复2处文档不一致(README测试总数+gui注释轮次) |
| 2026-08-04 | **v5.3** | **R29 逐行审计data_comparator+data_extractor：export_report原子保存(三个Excel写入点全部一致)、比对报告补全读取失败统计、carryover_carrying注释修正**
| 2026-08-04 | **v6.0** | **R30 DEBUG日志+重新打包+E2E：RotatingFileHandler(10MB×5自动轮转)+TAX_DEBUG=1启用DEBUG级别(含文件名:行号)+GUI日志区DEBUG级别切换；重新打包EXE(26MB onedir)；E2E打包后自动测试8/8通过；新增3个日志测试(141→144)**
| 2026-08-04 | **v6.1** | **R31 校验规则系统级落地：新增tax_validator.py(16条规则VAT/ADD/IT/REL)，阈值走config.json零硬编码，--calc自动校验+失败告警+导出校验报告(原子保存)，数据不足"跳过"不误报；新增24个校验测试(144→168)；清理构建产物约232MB；税务口径确认固化(同一经营主体合并申报)** |
| 2026-08-04 | **v6.2** | **R32 5项增强落地：①REL-003利润勾稽(data_extractor提取利润表成本费用明细，01月真实数据勾稽一致)②VAT-002历史自动加载(跨月目录推断，02月验证捕获-73.1%波动)③校验进--all全流程与GUI日志区④利润表损坏降级(05月审计版M02不再阻断计算)⑤EXE重新打包(含tax_validator，145MB onedir，GUI冒烟通过)+03/05月缺失说明更新；194测试全部通过** |

## 📄 许可证

本项目仅供内部使用。

---

**最后更新**: 2026-08-04 (v6.2)
