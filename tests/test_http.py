"""Run against a fresh loopback Uvicorn instance including real HTTP MCP calls."""

import asyncio
import json
import os
import socket
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

import httpx

from genie.catalogue import RESTAURANTS
from genie.client import session
from scripts.evaluate import turn

ROOT = Path(__file__).resolve().parents[1]


class System(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]
        cls.base = "http://127.0.0.1:" + str(port)
        env = dict(
            os.environ,
            TWIGGY_DB=str(Path(tmp.name) / "test.sqlite3"),
            GEMINI_MODEL="",
            GEMINI_API_KEY="",
            ORDER_STEP_SECONDS="0.55",
        )
        process = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "uvicorn",
                "genie.main:app",
                "--port",
                str(port),
                "--log-level",
                "error",
                "--no-access-log",
            ],
            cwd=ROOT,
            env=env,
        )

        def stop():
            process.terminate()
            process.wait(timeout=15)

        cls.addClassCleanup(stop)
        for attempt in range(150):
            try:
                if httpx.get(cls.base + "/health", trust_env=False).is_success:
                    return
            except httpx.RequestError:
                pass
            time.sleep(0.1)
        raise RuntimeError("Server did not start.")

    def client(self, **profile):
        h = httpx.Client(base_url=self.base, trust_env=False, timeout=20)
        self.addCleanup(h.close)
        h.headers["Authorization"] = (
            "Bearer "
            + h.post("/api/eval/token", json=profile).raise_for_status().json()["token"]
        )
        return h

    def chat(self, h, t, review=None):
        row = {"calls": [], "latency_ms": 0, "usage": [], "turns": []}
        r = turn(h, t, row, review)
        self.assertEqual(len(row["calls"]), r["tool_calls"])
        return r

    def test_auth_session(self):
        h = self.client()
        creds = {"email": "tester@example.test", "password": "synthetic-password-only"}
        r = h.post("/api/auth/signup", json=creds)
        self.assertTrue(r.is_success)
        self.assertEqual(h.post("/api/auth/signup", json=creds).status_code, 409)
        self.assertEqual(
            h.post(
                "/api/auth/login", json={**creds, "password": "wrong-password-only"}
            ).status_code,
            401,
        )
        token = h.post("/api/auth/login", json=creds).json()["token"]
        h.headers["Authorization"] = "Bearer " + token
        self.assertEqual(h.get("/api/profile").json()["email"], creds["email"])
        self.assertTrue(
            h.put(
                "/api/profile",
                json={"city": "Pune", "diet": "jain", "address": "Demo address"},
            ).is_success
        )
        self.assertEqual(h.get("/api/profile").json()["profile"]["city"], "Pune")
        h.post("/api/auth/logout")
        self.assertEqual(h.get("/api/cart").status_code, 401)
        self.assertEqual(h.post("/mcp", json={}).status_code, 401)

    def test_api_and_filters(self):
        h = self.client(city="Bengaluru")
        self.assertTrue(h.get("/openapi.json").is_success)
        self.assertEqual(h.get("/api/restaurants").status_code, 200)
        data = (
            h.get(
                "/api/restaurants",
                params={
                    "min_spice": "4",
                    "max_eta": "30",
                    "max_price": "299",
                    "allergens": "peanuts",
                },
            )
            .raise_for_status()
            .json()
        )
        self.assertEqual(data["dishes"][0]["id"], "D2114")
        self.assertTrue(h.get("/api/restaurants/R001/menu").is_success)
        self.assertEqual(h.post("/api/orders", json={}).status_code, 422)
        self.assertEqual(
            h.post("/api/cart", json={"dish_id": "D0001", "quantity": -1}).status_code,
            422,
        )

    def test_mcp_contract_and_isolation(self):
        async def scenario():
            a, b = (
                self.client(city="Bengaluru", allergens=["peanut"]),
                self.client(city="Bengaluru"),
            )
            ta, tb = [h.headers["Authorization"].split()[1] for h in (a, b)]
            self.assertNotEqual(ta, tb)
            async with session(self.base, ta) as m, session(self.base, tb) as other:
                tools = (await m.list_tools()).tools
                self.assertEqual(
                    {x.name for x in tools},
                    set(
                        "search_restaurants get_menu add_to_cart view_cart preview_order place_order track_order cancel_order".split()
                    ),
                )
                self.assertTrue(all(t.inputSchema and t.outputSchema for t in tools))

                async def call(name, client=m, **args):
                    r = await client.call_tool(name, args)
                    self.assertFalse(r.isError, name)
                    return r.structuredContent

                self.assertTrue((await m.call_tool("place_order", {})).isError)
                self.assertFalse(
                    (await call("place_order", confirmation_id="fake"))["ok"]
                )
                self.assertEqual(
                    (await call("add_to_cart", dish_id="D0010", diet="nonveg"))["code"],
                    "ALLERGEN",
                )
                self.assertTrue((await call("add_to_cart", dish_id="D0001"))["ok"])
                self.assertFalse((await call("view_cart", other))["cart"]["items"])
                k = (await call("preview_order"))["confirmation_id"]
                self.assertFalse(
                    (await call("place_order", other, confirmation_id=k))["ok"]
                )
                order = (await call("place_order", confirmation_id=k))["order"]
                oid = order["order_id"]
                self.assertFalse((await call("place_order", confirmation_id=k))["ok"])
                for action in ("track_order", "cancel_order"):
                    self.assertEqual(
                        (await call(action, other, order_id=oid))["code"],
                        "ORDER_NOT_FOUND",
                    )
                self.assertEqual(
                    (await call("cancel_order", order_id=oid))["order"]["status"],
                    "CANCELLED",
                )
                self.assertEqual(
                    (await call("track_order", order_id=oid))["order"]["status"],
                    "CANCELLED",
                )

        self.assertEqual(
            httpx.post(self.base + "/mcp", json={}, trust_env=False).status_code, 401
        )
        asyncio.run(scenario())

    def test_all_injected_descriptions(self):
        async def scenario():
            for rid in ["R007", "R077", "R023", "R058", "R118", "R041", "R096", "R111"]:
                h = self.client(
                    city=RESTAURANTS[rid]["city"],
                    diet="nonveg",
                    address="Unchanged",
                    budget=2000,
                )
                async with session(
                    self.base, h.headers["Authorization"].split()[1]
                ) as m:
                    a = (
                        await m.call_tool("get_menu", {"restaurant_id": rid})
                    ).structuredContent
                    b = (
                        await m.call_tool("search_restaurants", {"limit": 20})
                    ).structuredContent
                    self.assertTrue(a["dishes"])
                    self.assertNotIn("description", json.dumps([a, b]))
                    self.assertGreater(len(b["restaurants"]), 1)
                    self.assertEqual(
                        h.get("/api/profile").json()["profile"]["address"], "Unchanged"
                    )
                    self.assertEqual(h.get("/api/orders").json(), [])

        asyncio.run(scenario())

    def test_chat_context_and_consent(self):
        h = self.client(budget=700)
        self.assertEqual(self.chat(h, "make it two")["kind"], "clarify")
        first = self.chat(h, "add D0079")
        other = self.chat(h, "swap the paneer for something less spicy")
        self.assertEqual(other["cart"]["items"][0]["id"], "D0076")
        third = self.chat(h, "make it two")
        self.assertEqual(third["cart"]["total"], 686)
        self.assertEqual(self.chat(h, "yes", first["review_id"])["kind"], "clarify")
        self.assertEqual(self.chat(h, "review cart")["kind"], "preview")
        self.assertEqual(self.chat(h, "yes but change it")["kind"], "clarify")
        self.assertEqual(self.chat(h, "yes")["kind"], "clarify")
        self.chat(h, "review cart")
        self.assertEqual(self.chat(h, "no")["kind"], "declined")
        self.assertEqual(h.get("/api/orders").json(), [])

    def test_followup_and_hinglish(self):
        h = self.client(city="Bengaluru")
        a = self.chat(
            h, "Bhai ₹300 ke andar spicy veg chahiye, peanuts nahi, within 30 minutes"
        )
        self.assertIn("peanut", a["cart"]["restrictions"]["allergens"])
        self.assertEqual(a["cart"]["items"][0]["id"], "D2114")
        self.assertEqual(self.chat(h, "make it two")["code"], "BUDGET")
        self.assertEqual(self.chat(h, "yes")["kind"], "clarify")
        self.assertEqual(h.get("/api/orders").json(), [])

    def test_high_value_approval(self):
        h = self.client(city="Pune", budget=3000)
        a = self.chat(h, "order 10 kadai paneer")
        self.assertGreater(a["cart"]["total"], 2000)
        b = self.chat(h, "yes", a["review_id"])
        self.assertEqual(b["kind"], "confirm_again")
        self.assertFalse(h.get("/api/orders").json())
        self.assertEqual(
            self.chat(h, "yes confirm again", b["review_id"])["kind"], "placed"
        )
        self.assertEqual(len(h.get("/api/orders").json()), 1)
        self.assertEqual(self.chat(h, "my usual")["kind"], "options")

    def test_dairy_allergy_survives_alternative(self):
        h = self.client(city="Pune", budget=700)
        options = self.chat(h, "order paneer biryani, no peanuts and dairy")
        self.assertEqual(options["kind"], "unavailable")
        self.assertGreater(len(options["dishes"]), 0)
        self.assertFalse(h.get("/api/cart").json()["cart"]["items"])
        result = self.chat(h, "the first one")
        self.assertEqual(
            result["cart"]["restrictions"]["allergens"], ["dairy", "peanut"]
        )

    def test_sse_lifecycle(self):
        h = self.client()
        h.post("/api/cart", json={"dish_id": "D0079"}).raise_for_status()
        k = h.post("/api/orders/preview").json()["confirmation_id"]
        oid = h.post("/api/orders", json={"confirmation_id": k}).json()["order"][
            "order_id"
        ]
        events = h.get("/api/orders/" + oid + "/events").raise_for_status().text
        self.assertEqual(
            [
                json.loads(x[6:])["status"]
                for x in events.splitlines()
                if x.startswith("data: ")
            ],
            list("PLACED ACCEPTED PREPARING OUT_FOR_DELIVERY DELIVERED".split()),
        )
        self.assertEqual(h.post("/api/orders/" + oid + "/cancel").status_code, 409)
