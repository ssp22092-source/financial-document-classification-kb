"""任务11一键复跑：在 ASCII 临时目录建库/重载查询，再把结果同步回中文成果目录。"""
import os, shutil, subprocess, sys
from pathlib import Path
SCRIPT_DIR = Path(__file__).resolve().parent
ROOT_DIR = SCRIPT_DIR.parent
SCRIPT = SCRIPT_DIR / "task11_chroma_rag.py"
TASK10_DIR = ROOT_DIR / "任务10向量数据"
OUT_TEMP = Path(os.environ.get("TEMP", "/tmp")) / "task11_chroma_ascii" / "task11_run"

def run(mode):
    cmd = [sys.executable, str(SCRIPT), "--mode", mode,
           "--task10-dir", str(TASK10_DIR), "--output-dir", str(OUT_TEMP)]
    if mode == "build": cmd.append("--reset")
    subprocess.run(cmd, check=True, cwd=str(SCRIPT_DIR))

def sync():
    groups = {
        "检索结果与重载验证": ["chroma_db", "build_validation.json", "reload_validation.json", "source_manifest.json", "query_results.csv", "query_results.jsonl"],
        "5个问题证据核对": ["evidence_check.csv", "evidence_check.jsonl", "task11_summary.png"],
        "检索进阶RRF对比": ["rrf_comparison.csv", "rrf_ranked.jsonl", "rrf_summary.csv"],
    }
    for folder, names in groups.items():
        target = ROOT_DIR / folder
        target.mkdir(parents=True, exist_ok=True)
        for name in names:
            src, dst = OUT_TEMP / name, target / name
            if not src.exists(): continue
            if dst.exists():
                shutil.rmtree(dst) if dst.is_dir() else dst.unlink()
            shutil.copy2(src, dst) if src.is_file() else shutil.copytree(src, dst)
    report = OUT_TEMP / "report.md"
    if report.exists(): shutil.copy2(report, ROOT_DIR / "任务11词向量库应用报告.md")

if __name__ == "__main__":
    if OUT_TEMP.parent.exists(): shutil.rmtree(OUT_TEMP.parent)
    OUT_TEMP.mkdir(parents=True, exist_ok=True)
    run("build")
    run("query")
    sync()
    print("任务11复跑完成，结果已同步回提交包。")
