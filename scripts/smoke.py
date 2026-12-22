"""Smoke test any deployed URL through the SDK, with fresh simulated accounts only."""

import argparse
import asyncio
import sys
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from genie.client import session


async def smoke(base):
    async with httpx.AsyncClient(base_url=base, timeout=30, trust_env=False) as h:
        r = await h.post("/mcp", json={})
        assert r.status_code == 401, "Anonymous MCP was not rejected"
        data = {
            "city": "Bengaluru",
            "allergens": ["peanut"],
            "diet": "veg",
            "budget": 500,
        }
        token = (
            (await h.post("/api/eval/token", json=data))
            .raise_for_status()
            .json()["token"]
        )
        async with session(base, token) as m:
            tools = (await m.list_tools()).tools
            assert len(tools) == 8 and all(
                x.inputSchema and x.outputSchema for x in tools
            )
            print("Authenticated. Eight typed MCP tools found.")

            async def call(name, **args):
                r = await m.call_tool(name, args)
                assert not r.isError and r.structuredContent, name
                print(name, r.structuredContent["code"])
                return r.structuredContent

            choices = await call(
                "search_restaurants", min_spice=4, budget=299, max_eta=30
            )
            assert choices["dishes"][0]["id"] == "D2114"
            menu = await call("get_menu", restaurant_id="R085")
            assert "D2114" in [x["id"] for x in menu["dishes"]]
            assert (await call("add_to_cart", dish_id="D0010"))["code"] == "ALLERGEN"
            assert (await call("view_cart"))["cart"]["total"] == 0
            assert (await call("add_to_cart", dish_id="D2114", budget=299))["ok"]
            p = await call("preview_order")
            assert p["cart"]["total"] == 272
            k = p["confirmation_id"]
            # This test explicitly approves one synthetic order and verifies idempotence.
            oid = (await call("place_order", confirmation_id=k))["order"]["order_id"]
            assert (await call("place_order", confirmation_id=k))[
                "code"
            ] == "INVALID_CONFIRMATION"
            assert (await call("track_order", order_id=oid))["ok"]
            assert (await call("cancel_order", order_id=oid))["order"][
                "status"
            ] == "CANCELLED"
            print("Smoke test passed. Synthetic order cancelled.")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--base", default="http://127.0.0.1:8001")
    asyncio.run(smoke(p.parse_args().base.rstrip("/")))
