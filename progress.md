# 进度记录

> 税金底稿自动化工具 v6.2（泛用版）| 详细改进历史见同目录 **`进度.md`**（255 行，含 10 轮改进、版本演进、测试与 EXE 交付记录）

## 本次操作（2026-08-15）— 文档体系补全

重新分析代码后补齐文档（未修改代码）：

| 文档 | 状态 |
|------|------|
| `数据文件要求.md` | 新增：月度目录结构、余额表两种格式、科目提取约定、config.json 配置、输出文件 |
| `算法.md` | 新增：全流程编排、文件发现、数据提取、税费计算、16条校验、BIP RPA、年度汇算算法 |
| `注意事项.md` | 新增：属期错位规则、BIP导出前提、数据格式红线、校验与申报关系 |
| `progress.md` | 本文档（新建索引） |
| `README.md` / `SPEC.md` / `使用说明.md` / `进度.md` | 已有，未改动 |

## 当前状态（摘自 进度.md）

- 版本 v6.2（R32，2026-08-04）：校验进全流程，194/194 测试通过
- EXE 产物：`dist/税金底稿自动化工具/`（145MB onedir，含 tax_validator）
- 零硬编码：税率/阈值在 config.json，业务数据从余额表动态提取
- 三种入口：`一键处理.bat 08 --all` / `python main.py --month-dir ../08 --all` / `python gui_app_ultimate.py`

## 本次操作（2026-10-08）— 数据根目录可指定 + 测试守护修复

**背景**：本仓库副本中 test_file_finder.py 有 6 例失败——测试把数据根硬编码为 `__file__` 上三级（原部署为"2026年/"数据目录），在本仓库副本等非部署环境中该位置恰好是仓库父目录，存在性检查通过但月度数据目录不存在，导致"找文件全 None"。

**改动**：

| 文件 | 变更 |
|------|------|
| `app_paths.py` | `get_base_dir()` 增加两级显式指定：① 环境变量 `TAX_DATA_ROOT` ② `config.json` 的 `file_paths.base_path`（非空生效）；二者都不设置时保持原有推导（冻结=EXE同级 / 开发=上三级） |
| `test_file_finder.py` | 数据根支持 `TAX_TEST_DATA_ROOT`/`TAX_DATA_ROOT` 覆盖；跳过守卫从"根目录存在"改为"根目录下 01 月数据目录存在"——无数据环境优雅跳过而非误报失败 |

**验证**：
- 仓库副本：9 项全部优雅跳过（原 6 失败清零）→ 全量套件 306 passed / 0 failed / 21 skipped
- config.json 通道：临时写入 base_path 实测生效、恢复后 md5 一致
- 合成数据根（对齐真实目录命名：01/04/06/08 月）：官方 pytest `8 passed, 1 skipped`；原 6 个失败断言逐条复跑 6/6 通过
- annual 子套件：122 passed 不受影响

**与既有机制的关系**：`file_finder.auto_detect_month_dir()`（cwd 推断）与 `main.py --month-dir`（逐次指定）不变；`TAX_DATA_ROOT`/`config.json` 提供的是"整个数据根一次指定、全工具生效"的新通道，GUI/CLI/BIP导出共用 `get_base_dir()` 因此同步受益。
