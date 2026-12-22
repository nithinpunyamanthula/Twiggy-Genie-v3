"""The web agent uses the same HTTP wire protocol as the judges."""

import time
from contextlib import asynccontextmanager

import httpx
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client


@asynccontextmanager
async def session(base, token):
    async with httpx.AsyncClient(
        headers={"Authorization": "Bearer " + token}, timeout=20, trust_env=False
    ) as client:
        async with streamable_http_client(
            base.rstrip("/") + "/mcp", http_client=client
        ) as (read, write, _):
            async with ClientSession(read, write) as m:
                await m.initialize()
                yield m


class Tools:
    def __init__(self, m, send):
        self.m = m
        self.send = send
        self.count = 0

    async def __call__(self, name, **args):
        self.count += 1
        start = time.monotonic()
        await self.send("tool", {"name": name, "state": "running", "index": self.count})
        response = await self.m.call_tool(name, args)
        out = response.structuredContent
        if response.isError or not isinstance(out, dict):
            out = {
                "ok": False,
                "code": "TOOL_ERROR",
                "message": "I couldn't validate this request. Check your filters and try again.",
            }
        event = {
            "name": name,
            "index": self.count,
            "state": "done",
            "ms": round((time.monotonic() - start) * 1000),
            "code": out["code"],
            "ok": out["ok"],
        }
        if name in ("get_menu", "search_restaurants"):
            event["matches"] = len(out.get("dishes", []))
        await self.send("tool", event)
        return out
