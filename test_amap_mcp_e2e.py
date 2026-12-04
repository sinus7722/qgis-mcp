# -*- coding: utf-8 -*-
"""qgis_amap MCP 协议层端到端：起 server 子进程，stdio 走完整 handshake。

真实调用高德 API 2 次（geocode + poi 列表），耗 2 次配额。
run: python test_amap_mcp_e2e.py
"""
import asyncio
import json
import os

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

BAT = r"D:\dsh-space\qgis-mcp\qgis_env.bat"


async def main():
    params = StdioServerParameters(command="cmd.exe", args=["/c", BAT])
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            tools = await session.list_tools()
            names = [t.name for t in tools.tools]
            print("=== tools ===")
            print(names)
            assert "qgis_amap" in names, f"qgis_amap 未注册: {names}"

            # 1) geocode（真实 API）
            r = await session.call_tool("qgis_amap", {"action": "geocode", "query": "广西横州市"})
            d = json.loads(r.content[0].text)
            print("=== geocode ===")
            print(json.dumps(d, ensure_ascii=False)[:200])
            assert d["ok"] and d["result"]["adcode"], d

            # 2) poi 列表（真实 API，不存文件）
            r = await session.call_tool("qgis_amap", {
                "action": "poi", "query": "县政府", "city": d["result"]["adcode"],
                "page_size": 3})
            d2 = json.loads(r.content[0].text)
            print("=== poi ===")
            print(json.dumps(d2, ensure_ascii=False)[:300])
            assert d2["ok"] and "GCJ-02" in d2["crs_note"]

            # 3) district（真实 API）
            r = await session.call_tool("qgis_amap", {"action": "district", "query": "横州市"})
            d3 = json.loads(r.content[0].text)
            print("=== district ===")
            print(json.dumps(d3, ensure_ascii=False)[:200])
            assert d3["ok"] and d3["result"]["adcode"] == d["result"]["adcode"]

            print("=== ALL PASS ===")


if __name__ == "__main__":
    asyncio.run(main())
