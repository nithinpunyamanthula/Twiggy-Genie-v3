"""Counterexamples for the stock audit and end-to-end no-match behavior."""

import unittest
from unittest.mock import patch

from genie.agent import venue_hint
from genie.catalogue import search
from genie.models import Profile, Search
from scripts.availability_eval import D, R, proof
from tests import test_http


class Evidence(unittest.TestCase):
    def case(self, text, city="Pune"):
        return dict(text=text, profile=dict(city=city, diet="veg", allergens=[]))

    def test_present_dish_cannot_qualify_even_above_cap(self):
        with self.assertRaisesRegex(ValueError, "Dish exists"):
            proof(self.case("order 12 kadai paneer under 50"))

    def test_unknown_phrase_is_not_a_proof(self):
        with self.assertRaisesRegex(ValueError, "Unrecognized"):
            proof(self.case("surprise me with something new"))

    def test_new_inventory_invalidates_evidence(self):
        case = self.case("chicken biryani for three")
        self.assertEqual(proof(case)["quantity"], 3)
        venue = next(r["id"] for r in R.values() if r["city"] == "Pune")
        added = dict(name="Special Chicken Biryani", restaurant_id=venue)
        with patch.dict(D, {"temporary": added}):
            with self.assertRaisesRegex(ValueError, "Dish exists"):
                proof(case)

    def test_known_venue_cannot_be_excused(self):
        with self.assertRaisesRegex(ValueError, "Restaurant exists"):
            proof(self.case("order from " + next(iter(R.values()))["name"]))

    def test_known_course_cannot_be_excused(self):
        with self.assertRaisesRegex(ValueError, "Course or related"):
            proof(self.case("a dessert under 25", "Delhi"))

    def test_floor_respects_allergy_and_diet(self):
        p = Profile(city="Mumbai", diet="jain", allergens=["dairy", "peanut"])
        broad = search(p, Search(sort_by="price", limit=1))
        self.assertTrue(broad.dishes)
        result = search(p, Search(budget=1, quantity=7))
        self.assertEqual(result.minimum_unit_price, broad.dishes[0].price)
        self.assertFalse(result.dishes or result.restaurants)

    def test_venue_hint_uses_only_eligible_names(self):
        opts = [
            dict(id="R201", name="Blue Kitchen 45", rating=4.8),
            dict(id="R202", name="Red Kitchen 32", rating=4.0),
        ]
        self.assertEqual(venue_hint("Red Kitchen 45", opts), opts[1])
        self.assertEqual(venue_hint("Different 45", opts), opts[0])
        self.assertIsNone(venue_hint("No match", opts))


class MissingStock(unittest.TestCase):
    setUpClass = classmethod(test_http.System.setUpClass.__func__)
    client = test_http.System.client
    chat = test_http.System.chat

    def test_reduce_party_by_choice(self):
        h = self.client(city="Pune", budget=320)
        a = self.chat(h, "order 8 paneer biryanis")
        price = a["availability"]["alternative_floor"]
        self.assertLess(320, price * 8)
        self.assertFalse(a["dishes"])
        self.assertIn(f"₹{price * 8:,}", a["text"])
        self.assertFalse(h.get("/api/cart").json()["cart"]["items"])
        b = self.chat(h, a["browse_action"]["prompt"])
        self.assertEqual(b["kind"], "options")
        self.assertTrue(all(d["price"] * (320 // price) <= 320 for d in b["dishes"]))
        self.assertFalse(h.get("/api/cart").json()["cart"]["items"])
        self.assertEqual(self.chat(h, "yes")["kind"], "options")
        c = self.chat(h, "the first one")
        self.assertEqual(c["kind"], "preview")
        self.assertEqual(c["cart"]["items"][0]["quantity"], 320 // price)
        self.assertFalse(h.get("/api/orders").json())

    def test_missing_venue_hint(self):
        h = self.client(city="Bengaluru", allergens=["peanut"])
        initial = self.chat(h, "order from Purple Cafe 7")
        self.assertEqual(initial["reason"], "VENUE_UNAVAILABLE")
        self.assertIn("different restaurant", initial["text"])
        self.assertIn("R007", initial["browse_action"]["prompt"])
        results = self.chat(h, initial["browse_action"]["prompt"])
        self.assertTrue(results["dishes"])
        self.assertTrue(
            all(
                d["restaurant_id"] == "R007" and "peanut" not in d["allergens"]
                for d in results["dishes"]
            )
        )
        self.assertFalse(h.get("/api/cart").json()["cart"]["items"])
        self.assertFalse(h.get("/api/orders").json())

    def test_browse_course(self):
        h = self.client(city="Mumbai", allergens=["tree_nut"])
        a = self.chat(h, "a dessert under 180")
        self.assertFalse(a["dishes"])
        b = self.chat(h, a["browse_action"]["prompt"])
        self.assertTrue(b["dishes"])
        self.assertTrue(
            all(
                d["price"] < 180 and "tree_nut" not in d["allergens"]
                for d in b["dishes"]
            )
        )
        self.assertFalse(h.get("/api/cart").json()["cart"]["items"])
        self.assertEqual(
            self.chat(h, "the first one")["cart"]["restrictions"]["budget"], 179
        )

    def test_affordable_floor(self):
        h = self.client(city="Hyderabad", allergens=["tree_nut"])
        a = self.chat(h, "a dessert under 120")
        self.assertGreater(a["availability"]["alternative_floor"], 119)
        self.assertFalse(a["dishes"] or a["browse_action"])
        self.assertEqual(self.chat(h, "yes")["kind"], "clarify")
        self.assertFalse(h.get("/api/orders").json())

    def test_explicit_one_after_miss(self):
        h = self.client(city="Delhi", diet="nonveg", budget=600)
        offer = self.chat(h, "chicken biryani for two")
        self.assertEqual(offer["quantity"], 2)
        item = offer["dishes"][0]
        self.assertIn(f"₹{item['price'] * 2:,}", item["why"])
        preview = self.chat(h, "add one " + item["id"])
        self.assertEqual(preview["cart"]["items"][0]["quantity"], 1)
