# 任务16 章节测验 · 简答题答案

**题目：提交 MCP 对应代码（满分 100）**

对应代码文件：`MCP体验程序/task16_mcp_server.py`（MCP Server）+ `MCP体验程序/task16_mcp_client.py`（MCP Client）。已注册到 WorkBuddy 的 `~/.workbuddy/mcp.json`，工具名为 `task16-demo-mcp`。

---

## 一、MCP Server（task16_mcp_server.py）

用 FastMCP 把普通 Python 函数注册成工具，stdio 传输：

```python
from mcp.server.fastmcp import Context, FastMCP
from pydantic import Field

mcp = FastMCP(
    name="task16-demo-mcp",
    instructions="任务16体验用：提供加法计算和问候两个工具。",
)

@mcp.tool()
def add(a: int, b: int) -> int:
    """计算两个整数的和。用户要做加法时调用。"""
    return a + b

@mcp.tool()
async def greet(ctx: Context, name: str = Field(description="对方名字")) -> str:
    """向某人打招呼。"""
    await ctx.info(f"正在向 {name} 打招呼")
    return f"你好，{name}！"

if __name__ == "__main__":
    mcp.run()  # 默认 stdio 模式
```

## 二、MCP Client（task16_mcp_client.py，核心片段）

用标准 MCP 客户端连接、发现并调用工具：

```python
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

params = StdioServerParameters(command=sys.executable, args=[str(SERVER)])
async with stdio_client(params) as (read, write):
    async with ClientSession(read, write) as session:
        await session.initialize()                 # 握手 + 能力协商
        tools = await session.list_tools()         # 工具发现
        add_result = await session.call_tool("add", {"a": 7, "b": 5})       # -> 12
        greet_result = await session.call_tool("greet", {"name": "任务16"}) # -> 你好，任务16！
```

## 三、MCP 配置（~/.workbuddy/mcp.json）

```json
"task16-demo-mcp": {
  "command": "C:\\Users\\Administrator\\Documents\\Codex\\2026-11-23\\hi\\work\\task11_venv\\Scripts\\python.exe",
  "args": ["C:\\Users\\Administrator\\Documents\\Codex\\2026-11-23\\hi\\task16_mcp_server.py"]
}
```

---

## 四、文字说明（可直接作答）

- **MCP 能做什么**：Model Context Protocol 为大模型连接外部工具提供统一标准接口。本例 Server 用 `@mcp.tool()` 把普通函数 `add`/`greet` 暴露为工具，客户端经 stdio 拉起 Server 进程后，先握手，再 `list_tools` 发现工具（含名称、描述、参数 JSON Schema），最后 `call_tool` 传参调用。
- **如何被调用**：通过 `mcp.json` 注册 Server；客户端用 `stdio_client` 拉起进程、`ClientSession` 完成 initialize → list_tools → call_tool 的标准流程。
- **工具与代码的关系**：工具本身就是真实的 Python 函数，FastMCP 负责协议初始化、能力协商和 JSON-RPC 消息处理，并依据类型注解生成参数 Schema。**MCP 只是统一的"发现与调用协议"，真正的执行逻辑还是 Server 里的函数**；是否调用工具由客户端/模型决定，不由 Server 决定。
- **实测结果**：发现 `add`、`greet` 2 个工具；`add(7,5)=12`、`greet("任务16")="你好，任务16！"`；体验记录见 `运行结果/mcp_experience.json`，状态 passed。
