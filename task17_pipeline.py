"""任务17 顶层统一入口：转调工程包 task17_submission/src/main.py。

在 hi/outputs 目录下运行：
    python task17_pipeline.py                     # 正常样本全流程
    python task17_pipeline.py --with-anomalies    # 注入三类异常验证
"""

from __future__ import annotations

import runpy
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SRC = HERE / "task17_submission" / "src" / "main.py"


def main() -> int:
    if not SRC.is_file():
        print(f"[任务17] 找不到工程入口：{SRC}")
        return 2
    # 让被调脚本以自身目录为 sys.path[0]，正确导入 common/stages
    sys.argv[0] = str(SRC)
    runpy.run_path(str(SRC), run_name="__main__")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
