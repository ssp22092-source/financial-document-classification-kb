"""任务15一键入口：配置相对路径 + ASCII 临时 Chroma 库，并运行同批对比。

前置条件（二选一或同时）：
1. 本机 SGLang 服务已按 `本地部署脚本/start_sglang_fixed_ubuntu.sh` 启动，
   监听 http://127.0.0.1:30000/v1；
2. 研究所兼容入口可访问（默认配置中的内网地址），并设置 TASK15_API_KEY。

只跑本地模型可加 `--profile local_sglang`；两个都跑则做完整对比。
本机 HNSW 索引无法从中文路径加载，因此先把 Chroma 库复制到 %TEMP%
下的纯 ASCII 路径。
"""

import os
import shutil
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
ROOT_DIR = SCRIPT_DIR.parent

DB_SOURCE = ROOT_DIR / "Chroma向量库" / "chroma_db"
DB_TEMP = Path(os.environ.get("TEMP", "/tmp")) / "task15_chroma_ascii" / "chroma_db"

if __name__ == "__main__":
    if DB_TEMP.parent.exists():
        shutil.rmtree(DB_TEMP.parent)
    DB_TEMP.parent.mkdir(parents=True, exist_ok=True)
    shutil.copytree(DB_SOURCE, DB_TEMP)

    os.environ["TASK15_CHROMA_DB"] = str(DB_TEMP)
    os.environ["TASK15_SOURCE_DIR"] = str(ROOT_DIR / "任务6数据集" / "data_md_desensitized")
    os.environ["TASK15_DICTIONARY"] = str(ROOT_DIR / "任务6数据集" / "task5_dictionary_auto.csv")
    os.environ["TASK15_OUTPUT_DIR"] = str(ROOT_DIR / "实验结果")
    os.environ["TASK15_MODEL_DIR"] = os.environ.get(
        "TASK15_MODEL_DIR", r"E:\financial_document_project\models\bge-m3"
    )

    sys.path.insert(0, str(SCRIPT_DIR))
    from task15_llm_inference_compare import main

    raise SystemExit(main())
