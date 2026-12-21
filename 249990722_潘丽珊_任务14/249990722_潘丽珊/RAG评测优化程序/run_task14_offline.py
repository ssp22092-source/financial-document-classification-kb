"""任务14一键复跑入口。

本机 Chroma/HNSW 无法从含中文的路径加载索引，因此先把包内 Chroma 库
复制到纯 ASCII 临时路径，再运行单变量评测；结果仍写回中文成果目录。
RAGAS 指标为确定性非 LLM 指标，可用仓库中已保存的结果直接复现。
"""

import os
import shutil
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
ROOT_DIR = SCRIPT_DIR.parent

DB_SOURCE = ROOT_DIR / "Chroma向量库" / "chroma_db"
DB_TEMP = Path(os.environ.get("TEMP", "/tmp")) / "task14_chroma_ascii" / "chroma_db"

if __name__ == "__main__":
    if DB_TEMP.parent.exists():
        shutil.rmtree(DB_TEMP.parent)
    DB_TEMP.parent.mkdir(parents=True, exist_ok=True)
    shutil.copytree(DB_SOURCE, DB_TEMP)

    os.environ["TASK14_CHROMA_DB"] = str(DB_TEMP)
    os.environ["TASK14_SOURCE_DIR"] = str(ROOT_DIR / "任务6数据集" / "data_md_desensitized")
    os.environ["TASK14_DICTIONARY"] = str(ROOT_DIR / "任务6数据集" / "task5_dictionary_auto.csv")
    os.environ["TASK14_OUTPUT_DIR"] = str(ROOT_DIR / "评测结果")

    sys.path.insert(0, str(SCRIPT_DIR))
    # RAGAS 非 LLM 指标可复用已保存结果，避免重新请求大模型；
    # 若需重新计算，去掉 --skip-ragas 并设置 TASK12_LLM_* / TASK14_LLM_CONFIG。
    sys.argv = [str(SCRIPT_DIR / "task14_rag_optimization.py"), "--skip-ragas"]

    from task14_rag_optimization import main

    raise SystemExit(main())
