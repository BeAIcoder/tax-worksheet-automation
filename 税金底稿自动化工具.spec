# -*- mode: python ; coding: utf-8 -*-
from PyInstaller.utils.hooks import collect_submodules

hiddenimports = ['pandas', 'openpyxl', 'numpy']
hiddenimports += collect_submodules('openpyxl')
hiddenimports += collect_submodules('pandas')
hiddenimports += collect_submodules('numpy')

# 本地模块（函数内延迟import，显式声明更安全；与build.spec保持一致）
hiddenimports += [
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
    'tax_validator',
]


a = Analysis(
    ['gui_app_ultimate.py'],
    pathex=[],
    binaries=[],
    datas=[('config.json', '.'), ('config_rpa.json', '.'), ('icon.ico', '.')],
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=['matplotlib', 'pywin32', 'python_calamine', 'calamine', 'PyQt5', 'PySide6', 'pytest', 'unittest', 'bandit', 'safety', 'playwright', 'torch', 'cv2', 'llvmlite', 'pyarrow', 'scipy', 'scipy.libs', 'transformers', 'onnxruntime', 'sklearn', 'hf_xet', 'duckdb', 'IPython', 'jupyter', 'notebook', 'sympy', 'sqlalchemy', 'pymysql', 'psycopg2', 'numpy.testing', 'pandas.tests', 'tkinter.test'],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name='税金底稿自动化工具',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=['icon.ico'],
)
