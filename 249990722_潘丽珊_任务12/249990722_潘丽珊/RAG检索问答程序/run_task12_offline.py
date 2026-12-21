"""任务12问答入口：自动把 Chroma 库复制到 ASCII 临时路径后运行。"""
import os, shutil, sys
from pathlib import Path
SCRIPT_DIR = Path(__file__).resolve().parent
ROOT_DIR = SCRIPT_DIR.parent
sys.path.insert(0, str(SCRIPT_DIR))
from task12_rag_answer import main

DB_SOURCE = ROOT_DIR / "Chroma向量库" / "chroma_db"
DB_TEMP = Path(os.environ.get("TEMP", "/tmp")) / "task12_chroma_ascii" / "chroma_db"

if __name__ == "__main__":
    if DB_TEMP.parent.exists(): shutil.rmtree(DB_TEMP.parent)
    DB_TEMP.parent.mkdir(parents=True, exist_ok=True)
    shutil.copytree(DB_SOURCE, DB_TEMP)
    os.environ["TASK12_CHROMA_DB"] = str(DB_TEMP)
    sys.argv = [str(SCRIPT_DIR / "task12_rag_answer.py")]
    raise SystemExit(main())
