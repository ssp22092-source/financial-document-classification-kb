$ErrorActionPreference = "Stop"
$Python = "C:\Users\Administrator\Documents\Codex\2026-11-23\hi\work\task11_venv\Scripts\python.exe"
$Script = Join-Path $PSScriptRoot "task13_context_evaluation.py"
$Root = Split-Path -Parent $PSScriptRoot

# 本机 Chroma/HNSW 无法从含中文的路径加载索引。
# 复跑 Top-k 探测前先把库复制到纯 ASCII 临时路径；结果仍写回中文成果目录。
$AsciiDb = Join-Path $env:TEMP "task13_chroma_ascii\chroma_db"
if (Test-Path $AsciiDb) { Remove-Item -Recurse -Force $AsciiDb }
New-Item -ItemType Directory -Force -Path (Split-Path -Parent $AsciiDb) | Out-Null
Copy-Item -Recurse -Force "$Root\Chroma向量库\chroma_db" $AsciiDb

& $Python -X utf8 $Script `
    --task12-dir "$Root\任务12问答结果" `
    --dictionary "$Root\任务6数据集\task5_dictionary_auto.csv" `
    --source-dir "C:\Users\Administrator\Downloads\data_md_desensitized" `
    --output-dir "$Root\评测结果与截图" `
    --probe-db $AsciiDb `
    --probe-topk
