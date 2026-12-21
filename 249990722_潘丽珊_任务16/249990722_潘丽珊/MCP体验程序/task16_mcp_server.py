"""任务16 MCP 体验：复现教师教程的最小 FastMCP Server（add / greet）。

来源：教师提供的微信文章《从零开始编写一个 MCP Server》
运行方式：python task16_mcp_server.py  （stdio 模式，供 MCP 客户端拉起）
"""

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
