# -*- coding: utf-8 -*-
"""MCP 协议层端到端测试：起 server 子进程，走 stdio 完整 handshake + 工具调用。"""
import asyncio
import os
import sys

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

BAT = r"D:\dsh-space\qgis-mcp\qgis_env.bat"


async def main():
    params = StdioServerParameters(command="cmd.exe", args=["/c", BAT])
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            tools = await session.list_tools()
            print("=== tools ===")
            for t in tools.tools:
                print("-", t.name)

            # info
            r = await session.call_tool("qgis_info", {
                "data_path": r"D:\资料\SINUS-旧账号备份\GIS_Data\disaster_points.shp"})
            print("=== qgis_info ===")
            print(r.content[0].text[:400])

            # render
            r = await session.call_tool("qgis_render", {
                "data_paths": [
                    r"D:\资料\SINUS-旧账号备份\GIS_Data\hengzhou.shp",
                    r"D:\资料\SINUS-旧账号备份\GIS_Data\river.shp",
                    r"D:\资料\SINUS-旧账号备份\GIS_Data\disaster_points.shp",
                ],
                "out_path": r"D:\dsh-space\qgis-mcp\out\mcp_e2e.png",
                "title": "MCP 协议层端到端测试",
                "width": 1400, "height": 1000,
            })
            print("=== qgis_render ===")
            print(r.content[0].text[:400])

            print("DONE", os.path.exists(r"D:\dsh-space\qgis-mcp\out\mcp_e2e.png"))


if __name__ == "__main__":
    asyncio.run(main())
