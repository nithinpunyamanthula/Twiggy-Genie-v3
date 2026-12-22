"""No provider access. Exercise the exact permitted function and fallback paths."""

import asyncio
import json
import os
import unittest
from unittest.mock import patch

import httpx

from genie.language import assisted


class Planner(unittest.TestCase):
    def invoke(self, call):
        def handle(req):
            payload = json.loads(req.content)
            self.assertEqual(
                payload["toolConfig"]["functionCallingConfig"]["allowedFunctionNames"],
                ["search_restaurants"],
            )
            self.assertNotIn("confirmation_id", req.content.decode())
            return httpx.Response(
                200,
                json={
                    "usageMetadata": {"totalTokenCount": 83},
                    "candidates": [{"content": {"parts": [{"functionCall": call}]}}],
                },
            )

        local = {"diet": "jain", "budget": 299, "allergens": ["peanut"]}
        with patch.dict(
            os.environ, {"GEMINI_MODEL": "mocked", "GEMINI_API_KEY": "test-only"}
        ):
            client = httpx.AsyncClient(
                transport=httpx.MockTransport(handle), trust_env=False
            )
            with patch("genie.language.httpx.AsyncClient", return_value=client):
                return asyncio.run(
                    assisted("spicy vegetarian food under 300, no peanuts", local)
                )

    def test_privileged_tool_is_not_exposed(self):
        out, usage = self.invoke({"name": "place_order", "args": {}})
        self.assertIn("local", usage["engine"])
        self.assertEqual(out["budget"], 299)

    def test_stricter_rules_win(self):
        out, usage = self.invoke(
            {
                "name": "search_restaurants",
                "args": {
                    "budget": 1200,
                    "diet": "veg",
                    "allergens": ["dairy"],
                    "min_spice": 4,
                },
            }
        )
        self.assertEqual(
            out,
            {
                "budget": 299,
                "diet": "jain",
                "min_spice": 4,
                "allergens": ["dairy", "peanut"],
            },
        )
        self.assertEqual(usage["tokens"], 83)
        self.assertIsNone(usage["cost_usd"])
