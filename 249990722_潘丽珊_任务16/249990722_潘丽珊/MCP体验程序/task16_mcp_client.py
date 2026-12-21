"""任务16 MCP 体验：用 MCP 客户端连接 task16_mcp_server.py 并调用工具。

记录工具发现（list_tools）、调用（call_tool）和返回，写入
task16_run/mcp_experience.json，作为"经过试用的 MCP 记录"。
"""

from __future__ import annotations

import asyncio
import json
import os
import sys
from datetime import datetime
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

ROOT = Path(__file__).resolve().parents[1]
SERVER = ROOT / "MCP体验程序" / "task16_mcp_server.py"
OUTPUT = Path(os.environ.get("TASK16_OUTPUT_DIR", str(ROOT / "运行结果"))) / "mcp_experience.json"


async def main() -> int:
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    record: dict = {
        "task": "task16_mcp_experience",
        "created_at": datetime.now().isoformat(timespec="seconds"),
        "source": "教师提供的微信文章《从零开始编写一个 MCP Server》",
        "server_script": str(SERVER),
        "transport": "stdio",
        "client": "mcp.ClientSession + mcp.client.stdio.stdio_client",
    }

    params = StdioServerParameters(
        command=sys.executable,
        args=[str(SERVER)],
    )
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            record["initialize"] = "完成 MCP 握手与能力协商"

            tools = await session.list_tools()
            record["tools_discovered"] = [
                {
                    "name": tool.name,
                    "description": tool.description,
                    "input_schema": tool.inputSchema,
                }
                for tool in tools.tools
            ]

            calls = []
            add_result = await session.call_tool("add", {"a": 7, "b": 5})
            calls.append(
                {
                    "tool": "add",
                    "arguments": {"a": 7, "b": 5},
                    "result": [getattr(c, "text", str(c)) for c in add_result.content],
                }
            )

            greet_result = await session.call_tool("greet", {"name": "任务16"})
            calls.append(
                {
                    "tool": "greet",
                    "arguments": {"name": "任务16"},
                    "result": [getattr(c, "text", str(c)) for c in greet_result.content],
                }
            )
            record["tool_calls"] = calls

    record["status"] = "passed"
    OUTPUT.write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"MCP 体验完成：发现 {len(record['tools_discovered'])} 个工具，调用 {len(calls)} 次")
    print(f"记录已写入：{OUTPUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
