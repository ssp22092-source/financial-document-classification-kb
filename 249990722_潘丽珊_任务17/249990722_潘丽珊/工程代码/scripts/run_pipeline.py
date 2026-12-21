"""任务17 工程内运行脚本：等价于 src/main.py，供工程化调用。"""

from __future__ import annotations

import runpy
import sys
from pathlib import Path

SRC = Path(__file__).resolve().parents[1] / "src" / "main.py"

if __name__ == "__main__":
    sys.argv[0] = str(SRC)
    runpy.run_path(str(SRC), run_name="__main__")
