"""任务18 顶层入口：转调 安全复核程序/security_check.py。"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SCRIPT = ROOT / "安全复核程序" / "security_check.py"
sys.path.insert(0, str(SCRIPT.parent))

if __name__ == "__main__":
    import runpy
    runpy.run_path(str(SCRIPT), run_name="__main__")
