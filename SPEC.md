# SPEC: 税务申报自动化系统

> **版本**: 6.2  
> **日期**: 2026-08-04  
> **适用范围**: 月度税务申报（增值税/附加税/企业所得税）+ 季度财务报表  
> **经过32轮深度改进+EXE打包+DEBUG日志+校验规则系统级落地+历史接VAT-002+利润勾稽落地，194个测试全部通过**

---

## 1. 系统概述

### 1.1 目的
自动化示例商业管理有限公司月度/季度税务申报全流程：从用友BIP导出原始数据，到税金计算、底稿回填、数据比对，实现每月零修改复用。

### 1.2 全流程架构

```
main.py --month-dir ../XX --all
    │
    ├── 步骤0: BIP数据导出 (bip_exporter.py RPA)
    │     自动登录 → 全选账簿(包含下级) → 一至末级 → 导出Excel
    │
    ├── 步骤1: 税金计算+数据校验 (data_extractor.py + tax_validator.py)
    │     从余额表按科目名称提取增值税/附加税/所得税数据
    │     支持本地格式 + BIP导出格式自动检测
    │     计算后自动执行16条VAT/ADD/IT/REL校验（含VAT-002历史同比、REL-003利润勾稽）
    │
    ├── 步骤2: 底稿清理 (excel_cleaner_v2.py)
    │     清空数值保留公式
    │
    ├── 步骤3: 底稿回填 (fill_tax_worksheet_v2.py)
    │     从参考文件复制数据，跳过公式单元格
    │
    └── 步骤4: 数据比对 (data_comparator.py)
          文件哈希 + Excel内容双重比对

校验贯穿: --calc / --all / GUI全流程均执行数据校验，
校验汇总进入全流程结果并在GUI日志区展示（R32）
```

### 1.3 核心设计原则
- **零硬编码**：文件路径由file_finder自动发现，税率从config.json读取，业务数据从余额表动态提取
- **校验规则系统级落地**：VAT/ADD/IT/REL规则由tax_validator.py在计算后自动执行，阈值从config.json读取，失败显性告警并导出报告（R31）
- **历史数据自动接VAT-002**：月度校验自动加载上一月"税金计算结果"中的销项税额作为同比基准（`_load_previous_sales_tax`，跨月目录自动推断），找不到时VAT-002诚实"跳过"不阻断（R32）
- **REL-003利润勾稽落地**：data_extractor新增`_extract_income_statement`提取利润表营业总成本/税金及附加/期间费用/营业外收支等明细，REL-003按 收入-成本-费用±其他 实际勾稽（R32）
- **利润表损坏降级**：M02样式表XML非法等读取失败时降级为空提取并警告，不阻断计算流程（R32）
- **密码安全**：BIP密码通过环境变量`BIP_PASSWORD`读取，不存储在配置文件中
- **双格式兼容**：data_extractor自动检测本地余额表格式和BIP导出格式
- **非阻塞设计**：bip_exporter的input()通过interactive参数自动检测stdin.isatty()
- **EXE兼容**：app_paths.py提供冻结/非冻结双模式路径解析，subprocess改直接调用
- **原子保存**：三个Excel写入点(清理/回填/比对)全部原子保存，断电/崩溃不损坏原文件（R15/R29）
- **线程安全**：file_finder缓存锁+config单例双重检查锁，GUI工作线程与主线程并发安全（R15/R22）
- **辅助表优先**：优先使用应交税费辅助表(auxiliary类型)提取，与税务申报口径一致（R16）
- **日记账检测**：自动检测日记账/明细账格式，拒绝并回退到余额表（R18）
- **DEBUG日志**：RotatingFileHandler(10MB×5)自动轮转，TAX_DEBUG=1启用DEBUG级别含文件名行号（R30）

### 1.4 EXE打包

| 产物 | 大小 | 说明 |
|------|------|------|
| onedir目录 | 26MB | `dist/税金底稿自动化工具/`，启动快，配置可改 |
| build.spec | — | PyInstaller配置，`pyinstaller --noconfirm build.spec`重新打包 |

打包排除：torch(365MB)、cv2(124MB)、scipy(53MB)、pyarrow(79MB)、playwright等15个无关库。
hiddenimports包含14个本地模块+numpy/pandas/openpyxl子模块（R26补全）。

### 1.5 DEBUG日志系统

| 功能 | 说明 |
|------|------|
| 日志文件 | `app_dir()/logs/tax_tool.log`（EXE同级/logs/目录） |
| 自动轮转 | RotatingFileHandler(maxBytes=10MB, backupCount=5)，最大60MB |
| DEBUG启用 | `set TAX_DEBUG=1` 环境变量，或代码中`setup_logging(level=logging.DEBUG)` |
| DEBUG格式 | 含文件名:行号（如`data_extractor.py:335`），方便定位bug |
| GUI日志区 | GUILogHandler通过root.after()线程安全转发，DEBUG模式自动切换级别 |
| GUI显示路径 | 启动时在日志区显示日志文件路径，方便用户查找 |

---

## 2. 文件清单

### 2.1 核心模块（16个）

| 模块 | 功能 | 行数 |
|-----|------|:----:|
| `main.py` | 统一CLI入口，编排全流程 | ~350 |
| `file_finder.py` | 自动发现各月数据文件 | ~390 |
| `data_extractor.py` | 从余额表动态提取税务数据 + 利润表明细提取(REL-003) | ~790 |
| `bip_exporter.py` | 用友BIP RPA导出 | ~680 |
| `excel_cleaner_v2.py` | Excel数据清理 | ~170 |
| `fill_tax_worksheet_v2.py` | 数据回填 | ~170 |
| `data_comparator.py` | 哈希+内容双重比对 | ~200 |
| `tax_validator.py` | 税务数据自动校验（VAT/ADD/IT/REL规则落地+利润勾稽，R31/R32） | ~420 |
| `config_manager.py` | 配置管理+安全验证 | ~140 |
| `log_config.py` | 统一日志系统 | ~80 |
| `encoding_fix.py` | Windows编码修复 | ~40 |
| `system_checker.py` | 系统健康检查 | ~260 |
| `tax_calculator.py` | 税费计算（税率从config读取） | ~190 |
| `gui_app_ultimate.py` | GUI界面（BIP导出+全流程） | ~850 |
| `一键处理.py` | 跨平台交互式启动（直接调用，无subprocess） | ~140 |
| `app_paths.py` | 冻结/非冻结双模式路径解析 | ~60 |

### 2.2 测试模块（13个，194个用例）

| 模块 | 用例数 | 说明 |
|-----|:------:|------|
| `test_file_finder.py` | 9 | 文件发现+03月缺失检测 |
| `test_data_extractor.py` | 49 | VAT提取+`_to_float`边界+`_parse_amount`兼容+利润表exists检查+利润表明细提取(R32)+损坏文件降级(R32) |
| `test_data_comparator.py` | 6 | 哈希比对+内容差异检测 |
| `test_tax_calculator.py` | 32 | VAT/附加税/所得税+round跨模块一致性+字符串税率 |
| `test_config_manager.py` | 10 | 配置管理+路径安全 |
| `test_full_workflow.py` | 5 | 端到端工作流+征期推断 |
| `test_integration.py` | 2 | 集成测试 |
| `test_log_config.py` | 7 | 日志系统+level验证+DEBUG模式检测+RotatingFileHandler |
| `test_excel_cleaner.py` | 16 | 清理内容正确性+dry_run+原子保存+幂等性 |
| `test_fill_worksheet.py` | 2 | 数据回填 |
| `test_main.py` | 24 | `_infer_year_from_path`全优先级+1月period减1逻辑+上月历史加载(R32) |
| `test_tax_validator.py` | 32 | 校验规则落地（通过/失败/跳过/边界/历史波动/REL-003利润勾稽/报告导出，R31/R32新增） |

### 2.3 配置与打包文件

| 文件 | 说明 |
|------|------|
| `config.json` | 税率配置（7%/3%/2%/25%）+ 校验阈值（validation.thresholds，R31新增）|
| `config_rpa.json` | BIP RPA配置（URL/用户名/环境变量名，不含密码）|
| `build.spec` | PyInstaller打包配置（onedir模式，排除15个无关库）|
| `icon.ico` | GUI图标（蓝色¥符号，多尺寸ICO）|
| `app_paths.py` | 冻结模式路径兼容（`app_dir()`/`resource_path()`/`get_base_dir()`）|
| `.gitignore` | 排除凭据/缓存/dist/build/spec |

### 2.4 归档文件（archive/）

| 类别 | 数量 | 说明 |
|------|:----:|------|
| 旧版代码 | 7个 | excel_cleaner.py, fill_tax_worksheet.py, gui_app*.py等 |
| 孤岛模块 | 6个 | full_tax_filler, tax_return_filler, financial_reports等 |
| 过时文档 | 14个 | 代码审计报告、改进记录、散落txt等 |

---

## 3. 数据格式规范

### 3.1 余额表两种格式

| 格式 | 来源 | 列布局 |
|------|------|--------|
| 本地格式 | 手动导出 | C1=科目编码, C2=科目名称, C3=辅助项 |
| BIP导出格式 | bip_exporter RPA | C1=核算账簿, C2=科目编码, C3=科目名称, C4=辅助项 |

data_extractor通过`_detect_bip_format()`自动检测格式，按对应列读取。

### 3.2 科目匹配规则

| 数据项 | 科目编码 | 匹配规则 | 取值列 |
|--------|---------|---------|--------|
| 销项税额 | 22210103 | 名称末段="销项税额" | 本期贷方(fallback累计贷方) |
| 进项税额 | 22210101 | 名称末段="进项税额" | 本期借方(fallback累计借方) |
| 进项税额转出 | 22210102 | 名称末段含"转出" | 本期贷方(fallback累计贷方) |
| 上期留抵 | 222102 | 名称末段="未交增值税" | 期初借方余额(dir_begin startswith"借") |

> **名称末段分隔**: 支持多种分隔符 `re.split(r'[_/\\＿\s]+')`，兼容BIP/本地格式变体  
> **方向匹配**: `dir_begin.startswith('借')` 兼容"借"/"借方"等变体  
> **YTD回退**: 本期发生额为None时取本年累计，非1月会输出info日志提示

### 3.3 月份目录与属期映射

| 月份目录 | 属期 | 说明 |
|---------|------|------|
| 01月 | 上年12月 | 1月申报的是上年12月数据 |
| 08月 | 当年7月 | 8月申报的是7月数据 |
| 通用 | 上月 | month_dir - 1 |

### 3.4 EXE路径解析规范

| 函数 | 冻结模式 | 开发模式 | 用途 |
|------|---------|---------|------|
| `app_dir()` | EXE同级目录 | `__file__`同级 | 用户可读写(config/output) |
| `resource_path()` | `_MEIPASS` | `__file__`同级 | 只读资源(icon) |
| `get_base_dir()` | EXE同级目录 | `__file__`上三级 | 数据根目录(2026年/) |
| `get_output_dir()` | EXE同级/生成的底稿/ | `__file__`同级/生成的底稿/ | 输出目录 |

---

## 3.5 税务口径说明（2026-08-04 确认）

示例商业管理有限公司（含示例分公司、茶溪、园洲、金湾等核算账簿）
**实为一个经营主体、分账簿核算，缴税义务人为同一法人主体**。
各账簿数据合并后按单一主体口径申报，故 data_extractor 按科目编码汇总各账簿行即正确口径，
无需分账簿拆分计税。此口径已固化于 data_extractor.py 与 tax_validator.py 模块文档。

---

## 3.6 自动校验规则（R31落地，对应《校验规则说明.md》）

| 规则 | 名称 | 严重度 | 判定 |
|------|------|:------:|------|
| VAT-001 | 销项税额非负 | 高 | 销项 >= 0 |
| VAT-002 | 销项税额合理性（同比历史） | 中 | 波动 <= ±30%（自动加载上月销项税额，找不到则跳过） |
| VAT-003 | 销项与收入匹配 | 高 | 5% <= 销项/收入 <= 15% |
| VAT-004 | 进项税额非负 | 高 | 进项 >= 0 |
| VAT-005 | 进项税额合理性 | 中 | 进项 <= 销项 × 1.5 |
| VAT-007 | 应纳税额计算勾稽 | 高 | 净额 = 销项-进项+转出-留抵 |
| VAT-009 | 增值税税负率 | 中 | 1% <= 应纳税额/收入 <= 5% |
| ADD-001~003 | 附加税税率检查 | 高 | 各附加税 = 增值税 × 对应税率 |
| ADD-004 | 附加税合计检查 | 高 | 合计 = 城建+教育+地教 |
| ADD-005 | 综合税负率 | 中 | 1.2% <= (增值税+附加税)/收入 <= 6% |
| IT-007 | 企业所得税税率检查 | 高 | 应纳税额 = 应纳税所得额 × 25%（亏损跳过） |
| REL-001/002 | 增值税/附加税勾稽 | 高 | 同 VAT-007 / ADD-004 |
| REL-003 | 利润总额勾稽 | 高 | 利润总额 = 收入-成本-费用±其他（R32落地，利润表未提取到明细时跳过） |

- 阈值从 `config.json` → `validation.thresholds` 读取，缺省用规则说明文档默认值
- 勾稽容差 `validation.tolerance`（默认0.01元）
- **失败不阻断申报流程**，但打印显式告警、汇总体现、并导出报告 `税金校验报告_{月}_{日期}.xlsx`
- **VAT-002历史基准**：`main.py` 自动加载上一月"税金计算结果_{月}_{日期}.xlsx"的销项税额
  （跨月目录自动推断，开发/EXE布局均支持），找不到时该规则诚实"跳过"
- **REL-003勾稽链路**：营业利润 = 营业总收入-营业总成本+其他收益+投资收益+公允价值变动收益+信用减值损失+资产减值损失+资产处置收益；利润总额 = 营业利润+营业外收入-营业外支出
- **校验范围**：--calc / --all / GUI全流程均执行，汇总进全流程结果并在GUI日志区展示（R32）
- 营业收入为0或应纳税所得额<=0等数据不足场景标记"跳过"，不误报

---

## 4. 改进历程

| 轮次 | 日期 | 主要改进 |
|------|------|---------|
| 第1轮 | 07-29 | 零硬编码重构：file_finder + data_extractor + main.py参数化 |
| 第2轮 | 07-29 | BIP RPA：账簿全选+科目级次+期间动态计算 |
| 第3轮 | 07-30 | 归档孤岛模块、清理死代码、统一税率配置 |
| 第4轮 | 07-30 | bip_exporter接入main.py、GUI添加BIP导出按钮 |
| 第5轮 | 07-31 | 密码环境变量、encoding_fix副作用、裸异常、正则bug |
| 第6轮 | 07-31 | README重写、07财报图表动态化、补充测试 |
| 第7轮 | 07-31 | 07财报HTML动态化、GUI回填、is_relative_to |
| 第8轮 | 07-31 | 清理冗余文件、07财报HTML风险表动态化 |
| 第9轮 | 07-31 | bip_exporter文档更新、数据缺失说明、空目录清理 |
| 第10轮 | 07-31 | vat_data混装修复、config清理、fill_report公司名参数化 |
| EXE打包 | 07-31 | app_paths.py路径兼容、subprocess→直接调用、PyInstaller打包(69MB单文件/142MB onedir) |
| **第11轮** | **07-31** | **P0/P1全量修复：run_all短路逻辑、full表汇总行去重、留抵信息保留、data_only公式缓存、字符串数字误清空、GUI后台线程、报告输出隔离、下载文件名防冲突、税率未配置区分(-1.0)** |
| **第12轮** | **07-31** | **深度审查+效率优化：self.files陈旧修复(P0)、本期已交增值税文档化+本期应补退税额、bip年份路径推断、header_row+1防漏首行、discover_month_files缓存(1.7x加速)、tax_calculator统一语义、_to_float支持逗号/括号、利润表合并加载、TOCTOU防护、GUI BIP不需worksheet、bool排除、测试状态隔离** |
| **第13-14轮** | **08-03** | **全量删除历史文件+缓存清理；3个P0+12个P1+11个P2修复：0.0守卫bug、科目辅助余额表误分类、本期应补退税额语义、bip浏览器泄漏+下载mtime过滤、一月目录年份推断、openpyxl文件句柄泄漏、None哈希误判、GUI Enter重复触发；修复try/finally语法错误(data_extractor/excel_cleaner/fill_tax/bip_exporter)** |
| **第15轮** | **08-03** | **10个P0+10个P1+19个P2修复：Excel原子保存(2处)、附加税round不一致、留抵方向匹配放宽、期间设置静默失败、probe_interface浏览器泄漏、缓存线程安全(threading.Lock)、Escape竞态、覆盖已回填数据、_parse_amount统一、分隔符解耦(re.split)、应交税费优先级、TOCTOU防护(stat)、类型异常(float前置)、年份范围约束(20\d{2})、.xls验证移除** |
| **第16轮** | **08-03** | **回归+覆盖+集成审计：balance_path优先级回归修复(应交税费or余额表)、BIP导出路径重建bug(month_dir_override)、已清空底稿mtime检查、eff_debit YTD日志、Backup检测、BIP文件名去重；新增80个测试(60→140)：test_main.py(16)+_to_float边界(16)+_parse_amount兼容(7)+利润表exists(9)+round跨模块一致性(18)+excel_cleaner内容(14)** |
| **第17轮** | **08-03** | **R16代码回归+测试质量+财务数据验证：1月目录回退年份减1缺失(Bug)、YTD回退日志用debug不输出(Bug)、copy2崩溃窗口(touch)、month_dir_override防御性Path转换；修复5个假绿测试(generate_tax_worksheet空目录/setup_logging守卫/vat_payable自证/03月断言弱/compare_excel不验证差异)+1个弱断言(auto_detect_period) |
| **第18轮** | **08-03** | **跨月泛用+边界压力+文档一致性：FATAL1修复(02/04月辅助明细账日记账格式被误选为数据源→全0，新增_is_journal_format检测+回退余额表)、FATAL2修复(04月根目录旧底稿优先于子目录正确文件，新增prefer_latest_date全局选最新)、P1修复(sys.exit绕过GUI的except Exception→改raise FileNotFoundError)；文档同步(141测试+行数+架构图) |
| **第19-21轮** | **08-03** | **R18修复验证(02/04月数据正确+04月底稿选最新+sys.exit改raise)+P2风险审查(全部安全)+EXE兼容(8/8通过)+跨月端到端(02-08月6/7可运行)+最终精审(10项代码异味清零) |
| **第22轮** | **08-03** | **未测试模块深度审查+main.py端到端运行验证：P0修复(system_checker.run_complete_workflow破坏性覆盖数据→dry_run=True+只读回填检查)、P1修复(generate_report异常处理+mkdir+config单例双重检查锁)、⚠️修复(输出文件加月份标识防覆盖+tax_calculator传利润表路径)；main.py --calc/--check/--help端到端验证全部通过 |
| **第23-25轮** | **08-03** | **R22修复验证(全部PASS)+安全扫描(8/8通过)+--clean/--fill/--all端到端验证(10861单元格清空/回填一致)+最终收尾(产物检查+文档核对+原始文件完整性确认) |
| **第26轮** | **08-03** | **GUI逻辑+一键处理+build.spec审计：P0修复(bip_exporter.load_config的sys.exit→raise FileNotFoundError，修复GUI线程卡死)、P1修复(一键处理交互模式支持操作参数+EOFError防护+run_workflow/run_gui异常处理)、P2修复(build.spec hiddenimports补全14个本地模块+numpy子模块) |
| **第27轮** | **08-03** | **R26修复验证(全部PASS)+GUI日志转发实现：GUILogHandler(logging.Handler)通过root.after()线程安全转发工作线程日志到GUI日志区，emit中try/except防GUI关闭后报错，防重复注册，与StreamHandler共存非重复输出 |
| **第28轮** | **08-03** | **GUILogHandler回归验证+文档精确核对：验证emit线程安全/root销毁异常保护/日志不重复/特殊字符安全/高日志量不卡顿/test不受影响/无调试残留/无新增依赖；修复2处文档不一致(README测试总数140→141+gui注释R26→R27) |
| **第29轮** | **08-04** | **逐行审计data_comparator+data_extractor：P0修复(export_report缺少原子保存→tempfile+shutil.move，三个Excel写入点全部原子保存一致)、P1修复(汇总表+日志补全"读取失败"列+carryover_carrying注释修正)；验证增值税公式/负值截零/期末留抵/profit_total传递/calculate_file_hash分块读取全部正确 |
| **第30轮** | **08-04** | **删除旧EXE+DEBUG日志功能+重新打包+E2E测试：log_config.py增强RotatingFileHandler(10MB×5自动轮转)+TAX_DEBUG环境变量启用DEBUG级别(含文件名:行号)+GUI日志区DEBUG级别切换+日志路径显示；重新打包EXE(26MB onedir)；E2E打包后自动测试8/8通过(EXE存在+数据文件完整+文件发现+数据提取309703.26+税金计算162230.09+DEBUG日志+征期推断2025年12月+日记账检测)；新增3个日志测试(141→144) |
| **第31轮** | **08-04** | **校验规则系统级落地：新增tax_validator.py(16条规则：VAT-001~009/ADD-001~005/IT-007/REL-001~003)，阈值从config.json validation.thresholds读取(零硬编码)，勾稽容差0.01；main.py --calc自动执行校验+失败显性告警+导出税金校验报告(原子保存)；数据不足标记"跳过"不误报；新增test_tax_validator.py(24个用例)；144→168测试全部通过；清理EXE构建产物(build/dist/__pycache__/pyc约232MB)；税务口径确认并固化(同一经营主体多账簿合并申报，缴税义务人同一法人) |
| **第32轮** | **08-04** | **5项增强落地：①REL-003利润勾稽落地(data_extractor新增_extract_income_statement提取营业总成本/税金及附加/期间费用/营业外收支明细，tax_validator按 收入-成本-费用±其他 实际勾稽，真实01月数据勾稽一致)②VAT-002历史自动加载(main.py _load_previous_sales_tax跨月目录推断+共享/独立输出布局兼容，02月自动加载01月销项税额309703.26并捕获-73.1%异常波动)③校验进全流程/--all results.validation+GUI日志区展示④利润表损坏降级(05月2025年度审计版M02样式表XML非法不再阻断计算)⑤EXE重新打包(build.spec及两个备用spec补全tax_validator hiddenimport，145MB onedir，PYZ含全部本地模块，GUI启动冒烟通过)+03/05月数据缺失说明更新补全方案；192→194测试全部通过 |
