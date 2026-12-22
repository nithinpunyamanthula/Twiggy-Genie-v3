import asyncio
import os
import json
import unittest
from unittest.mock import patch

import httpx
from genie.language import assisted


class Provider(unittest.TestCase):
    def run_plan(self, result):
        local = {"budget": 350, "allergens": ["dairy"], "max_eta": 40, "min_spice": 3}

        def handle(req):
            payload = json.loads(req.content)
            self.assertNotIn("private address", str(payload))
            self.assertNotIn("private review", str(payload))
            self.assertIn("biryani", str(payload))
            if result == "timeout":
                raise httpx.ReadTimeout("timeout")
            if isinstance(result, int):
                return httpx.Response(result)
            return httpx.Response(
                200,
                json={
                    "candidates": [{"content": {"parts": result}}],
                    "usageMetadata": {
                        "totalTokenCount": 25,
                        "promptTokenCount": 20,
                        "candidatesTokenCount": 5,
                    },
                },
            )

        with patch.dict(os.environ, GEMINI_MODEL="mock", GEMINI_API_KEY="fake"):
            client = httpx.AsyncClient(transport=httpx.MockTransport(handle))
            with patch("genie.language.httpx.AsyncClient", return_value=client):
                plan, usage = asyncio.run(
                    assisted(
                        "under 350",
                        local,
                        {
                            "query": "biryani",
                            "review": "private review",
                            "address": "private address",
                        },
                    )
                )
        return local, plan, usage

    @staticmethod
    def call(**args):
        return {"functionCall": {"name": "search_restaurants", "args": args}}

    def fallback(self, result):
        local, plan, usage = self.run_plan(result)
        self.assertEqual(plan, local)
        self.assertIn("local", usage["engine"])

    def test_timeout(self):
        self.fallback("timeout")

    def test_rate_limit(self):
        self.fallback(429)

    def test_service_down(self):
        self.fallback(503)

    def test_unstructured(self):
        self.fallback([{"text": "yes"}])

    def test_mixed_actions(self):
        self.fallback(
            [
                self.call(query="rice"),
                {"functionCall": {"name": "place_order", "args": {}}},
            ]
        )

    def test_unknown_field(self):
        self.fallback([self.call(address="do not send")])

    def test_unknown_cuisine(self):
        self.fallback([self.call(cuisine="unlisted")])

    def test_overflow(self):
        self.fallback([self.call(quantity=51)])

    def test_inverted(self):
        self.fallback([self.call(max_spice=2)])

    def test_invalid_tags(self):
        self.fallback([self.call(allergens=["unknown"])])

    def test_validated_intersection(self):
        _, plan, usage = self.run_plan(
            [
                self.call(
                    budget=200,
                    allergens=["peanut"],
                    max_eta=60,
                    min_spice=2,
                    query="dosa",
                )
            ]
        )
        self.assertEqual(
            plan,
            dict(
                budget=200,
                allergens=["dairy", "peanut"],
                max_eta=40,
                min_spice=3,
                query="dosa",
            ),
        )
        self.assertEqual(
            (usage["tokens"], usage["input_tokens"], usage["output_tokens"]),
            (25, 20, 5),
        )
