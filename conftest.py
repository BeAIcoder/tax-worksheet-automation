"""pytest 根配置：单元测试一律使用示例业务名称（真实名称不入库、不参与断言）。

必须在任何测试模块 import business_names 之前设置环境变量，conftest 先于测试模块加载。
"""

import os
import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

os.environ["TAX_BUSINESS_EXAMPLE"] = "1"
