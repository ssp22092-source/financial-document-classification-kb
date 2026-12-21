"""任务13离线复核入口：自动把 Chroma 库复制到 ASCII 临时路径后运行评测。"""

import os
import shutil
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
ROOT_DIR = SCRIPT_DIR.parent
sys.path.insert(0, str(SCRIPT_DIR))

from task13_context_evaluation import main  # noqa: E402

DB_SOURCE = ROOT_DIR / "Chroma向量库" / "chroma_db"
DB_TEMP = Path(os.environ.get("TEMP", "/tmp")) / "task13_chroma_ascii" / "chroma_db"


def prepare_db() -> Path:
    if not DB_SOURCE.is_dir():
        raise FileNotFoundError(f"缺少 Chroma 库：{DB_SOURCE}")
    if DB_TEMP.parent.exists():
        shutil.rmtree(DB_TEMP.parent)
    DB_TEMP.parent.mkdir(parents=True, exist_ok=True)
    shutil.copytree(DB_SOURCE, DB_TEMP)
    return DB_TEMP


if __name__ == "__main__":
    db = prepare_db()
    sys.argv = [
        str(SCRIPT_DIR / "task13_context_evaluation.py"),
        "--task12-dir",
        str(ROOT_DIR / "任务12问答结果"),
        "--dictionary",
        str(ROOT_DIR / "任务6数据集" / "task5_dictionary_auto.csv"),
        "--source-dir",
        r"C:\Users\Administrator\Downloads\data_md_desensitized",
        "--output-dir",
        str(ROOT_DIR / "评测结果与截图"),
        "--probe-db",
        str(db),
        "--probe-topk",
    ]
    raise SystemExit(main())
