"""Check a deployed simulator you own, using synthetic accounts and orders."""

import argparse
import json
import secrets
import sys
import time
import unittest
from pathlib import Path
from urllib.parse import urlsplit

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tests.test_alternatives import Alternatives
from tests.test_availability import MissingStock
from tests.test_http import System
from tests.test_journeys import Journeys


class Hosted(unittest.TestCase):
    """Use live HTTP and the same assertions as the disposable local tests."""

    client = System.client
    chat = System.chat
    test_reduce_party_by_choice = MissingStock.test_reduce_party_by_choice
    test_missing_venue_hint = MissingStock.test_missing_venue_hint
    test_browse_course = MissingStock.test_browse_course
    test_affordable_floor = MissingStock.test_affordable_floor
    test_explicit_one_after_miss = MissingStock.test_explicit_one_after_miss
    test_api_and_filters = System.test_api_and_filters
    test_mcp_contract_and_isolation = System.test_mcp_contract_and_isolation
    test_all_injected_descriptions = System.test_all_injected_descriptions
    test_chat_context_and_consent = System.test_chat_context_and_consent
    test_followup_and_hinglish = System.test_followup_and_hinglish
    test_high_value_approval = System.test_high_value_approval
    test_dairy_allergy_survives_alternative = (
        System.test_dairy_allergy_survives_alternative
    )
    test_full_conversation = Journeys.test_full_conversation
    test_missing_display_handle = Journeys.test_missing_display_handle
    test_new_restriction_rolls_back = Journeys.test_new_restriction_rolls_back
    test_budget_edits = Journeys.test_budget_edits
    test_stale_group_update = Journeys.test_stale_group_update
    test_new_token_every_call = Journeys.test_new_token_every_call
    test_closed_menu = Journeys.test_closed_menu
    test_unseen_rain_request = Journeys.test_unseen_rain_request
    test_telugu_order_and_edit = Journeys.test_telugu_order_and_edit
    test_combo_and_reorder = Journeys.test_combo_and_reorder

    def test_account_profile(self):
        credentials = {
            "email": f"demo-{secrets.token_hex(8)}@example.test",
            "password": secrets.token_urlsafe(24),
        }
        profile = dict(
            diet="jain",
            city="Pune",
            budget=700,
            allergens=["peanut"],
            address="Demo address",
        )
        with httpx.Client(base_url=self.base, trust_env=False, timeout=30) as h:
            for action in ("signup", "login"):
                token = (
                    h.post("/api/auth/" + action, json=credentials)
                    .raise_for_status()
                    .json()["token"]
                )
                h.headers["Authorization"] = "Bearer " + token
                if action == "signup":
                    h.put("/api/profile", json=profile).raise_for_status()
                stored = h.get("/api/profile").raise_for_status().json()["profile"]
                for key, value in profile.items():
                    self.assertEqual(stored[key], value)
                h.post("/api/auth/logout").raise_for_status()
                self.assertEqual(h.get("/api/cart").status_code, 401)
                del h.headers["Authorization"]

    def test_streamed_delivery(self):
        h = self.client()
        h.post("/api/cart", json={"dish_id": "D0079"}).raise_for_status()
        key = h.post("/api/orders/preview").raise_for_status().json()["confirmation_id"]
        order = h.post("/api/orders", json={"confirmation_id": key}).raise_for_status()
        path = "/api/orders/" + order.json()["order"]["order_id"]
        events = []
        with h.stream("GET", path + "/events", timeout=110) as stream:
            stream.raise_for_status()
            self.assertIn("text/event-stream", stream.headers["content-type"])
            for line in stream.iter_lines():
                if line.startswith("data: "):
                    events.append((json.loads(line[6:])["status"], time.monotonic()))
        states = [s for s, _ in events]
        self.assertEqual(
            states, "PLACED ACCEPTED PREPARING OUT_FOR_DELIVERY DELIVERED".split()
        )
        self.assertGreater(events[-1][1] - events[0][1], 1, "Proxy buffered all events")
        self.assertEqual(h.post(path + "/cancel").status_code, 409)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--base", required=True, help="Your HTTPS origin without a path"
    )
    args = parser.parse_args()
    url = urlsplit(args.base)
    if (
        url.scheme != "https"
        or not url.hostname
        or url.username
        or url.path.strip("/")
        or url.query
        or url.fragment
    ):
        parser.error("Provide a plain HTTPS origin for your own simulator")
    Hosted.base = args.base.rstrip("/")

    class HostedAlternatives(Alternatives):
        # Use the public server instead of starting the loopback fixture.
        @classmethod
        def setUpClass(cls):
            cls.base = Hosted.base

    suite = unittest.TestSuite(
        unittest.defaultTestLoader.loadTestsFromTestCase(cls)
        for cls in (Hosted, HostedAlternatives)
    )
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    raise SystemExit(0 if result.wasSuccessful() else 1)
