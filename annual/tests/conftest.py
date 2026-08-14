# -*- coding: utf-8 -*-
"""pytest 配置：把 v6.2 项目根加入 sys.path，使 annual 包可导入。"""
import sys
from pathlib import Path

project_root = Path(__file__).parent.parent.parent
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))
