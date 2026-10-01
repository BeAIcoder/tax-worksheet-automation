# -*- mode: python ; coding: utf-8 -*-
"""
PyInstaller打包配置 — 税金底稿自动化工具
用法: pyinstaller --noconfirm build.spec
产物: dist/税金底稿自动化工具/ (onedir模式)
"""

from PyInstaller.utils.hooks import collect_submodules

block_cipher = None

# 打包的只读资源（运行时通过resource_path()从_MEIPASS读取）
datas = [
    ('config.json', '.'),       # 税率配置（初始模板，运行时用app_dir()的可写副本）
    ('config_rpa.json', '.'),   # BIP RPA配置（初始模板）
    ('icon.ico', '.'),          # GUI图标
]

# 显式声明的hidden-import
# R26修复：补全本地模块+numpy子模块，确保PyInstaller不遗漏函数内延迟import的模块
hiddenimports = ['pandas', 'openpyxl', 'numpy'] + \
    collect_submodules('openpyxl') + collect_submodules('pandas') + collect_submodules('numpy') + [
        # 本地模块（函数内延迟import，显式声明更安全）
        'app_paths',
        'bip_exporter',
        'config_manager',
        'data_comparator',
        'data_extractor',
        'encoding_fix',
        'excel_cleaner_v2',
        'file_finder',
        'fill_tax_worksheet_v2',
        'gui_app_ultimate',
        'log_config',
        'main',
        'system_checker',
        'tax_calculator',
        'tax_validator',   # R31新增校验模块（main.py运行期延迟import，R32随EXE交付）
    ]

# 排除不需要的模块（减小体积）
excludes = [
    'matplotlib',       # 仅07财报用
    'pywin32',          # 仅07财报用
    'python_calamine',  # 仅07财报用
    'calamine',
    'PyQt5', 'PySide6', # 不用Qt
    'pytest',           # 测试框架不打包
    'unittest',         # 测试框架
    'bandit', 'safety', # 安全扫描工具
    'playwright',       # BIP RPA（可选，单独运行python脚本）
    # 以下是被pandas/numpy间接带入的大型无关库
    'torch',            # 365MB PyTorch
    'cv2',              # 124MB OpenCV
    'llvmlite',         # 102MB LLVM
    'pyarrow',          # 79MB Arrow
    'scipy',            # 53MB+20MB SciPy
    'scipy.libs',
    'transformers',     # 43MB HuggingFace
    'onnxruntime',      # 29MB ONNX
    'sklearn',          # 13MB scikit-learn
    'hf_xet',           # HuggingFace
    'duckdb',           # 36MB DuckDB
    'IPython', 'jupyter', 'notebook',  # Jupyter
    'sympy',            # 符号计算
    'sqlalchemy',       # ORM
    'pymysql', 'psycopg2',  # 数据库驱动
    'numpy.testing',    # numpy测试模块
    'pandas.tests',     # pandas测试模块
    'tkinter.test',     # tkinter测试模块
]

a = Analysis(
    ['gui_app_ultimate.py'],
    pathex=[],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    runtime_hooks=[],
    excludes=excludes,
    cipher=block_cipher,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='税金底稿自动化工具',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,          # 无控制台窗口（--windowed）
    icon='icon.ico',
)

coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=True,
    name='税金底稿自动化工具',
)
