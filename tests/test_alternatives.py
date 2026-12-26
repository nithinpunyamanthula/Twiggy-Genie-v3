"""Exercise alternatives through chat, including the displayed prices and consent."""

import unittest

from genie import catalogue
from genie.models import Profile, Search
from tests import test_http


class Alternatives(unittest.TestCase):
    setUpClass = classmethod(test_http.System.setUpClass.__func__)
    client = test_http.System.client
    chat = test_http.System.chat

    def test_distinct_related_offers_with_affordable_total(self):
        for city in ("Pune", "Delhi"):
            with self.subTest(city=city):
                profile = dict(city=city, diet="nonveg", budget=500)
                h = self.client(**profile)
                reply = self.chat(h, "chicken biryani for two")
                self.assertEqual(reply["kind"], "unavailable")
                rows = reply["dishes"]
                families = {d["name"].split(" (")[0] for d in rows}
                self.assertEqual(len(families), len(rows))
                self.assertGreaterEqual(len(rows), 2)
                self.assertTrue(all("Chicken" in name for name in families))
                cheapest = catalogue.search(
                    Profile(**profile),
                    Search(query="chicken", quantity=2, sort_by="price"),
                ).dishes[0]
                self.assertEqual(rows[0]["price"], cheapest.price)
                self.assertIn(f"₹{2 * cheapest.price:,}", rows[0]["why"])
                self.assertFalse(h.get("/api/cart").json()["cart"]["items"])

    def test_compare_then_choose_only_from_the_offers(self):
        h = self.client(city="Pune", diet="nonveg", budget=650)
        offer = self.chat(h, "chicken biryani for two no peanuts under 500")
        choices = offer["dishes"]
        cheapest = min(choices, key=lambda d: d["price"])
        fastest = min(choices, key=lambda d: d["eta_minutes"])
        compare = self.chat(h, offer["browse_action"]["prompt"])
        self.assertEqual(compare["kind"], "options")
        self.assertEqual(compare["dishes"], choices)
        self.assertIn(f"₹{2 * cheapest['price']:,}", compare["text"])
        self.assertIn(f"{fastest['eta_minutes']} min", compare["text"])
        self.assertNotIn("review_id", compare)
        self.assertEqual(self.chat(h, "yes")["kind"], "options")
        self.assertFalse(h.get("/api/cart").json()["cart"]["items"])
        preview = self.chat(h, "I’ll take the cheapest one")
        self.assertEqual(preview["kind"], "preview")
        cart = preview["cart"]
        self.assertEqual(cart["total"], 2 * cheapest["price"])
        self.assertEqual(cart["items"][0]["id"], cheapest["id"])
        self.assertIn("peanut", cart["restrictions"]["allergens"])
        self.assertEqual(cart["restrictions"]["budget"], 499)
        self.assertFalse(h.get("/api/orders").json())
        order = self.chat(h, "yes", preview["review_id"])
        self.assertEqual(order["order"]["cart"], cart)

    def test_fastest_means_a_displayed_dish(self):
        h = self.client(city="Delhi", diet="nonveg")
        picks = self.chat(h, "chicken biryani for two")["dishes"]
        fastest = min(picks, key=lambda d: d["eta_minutes"])
        comparison = self.chat(h, "which one arrives first?")
        self.assertIn(fastest["name"], comparison["text"])
        self.assertEqual(comparison["dishes"], picks)
        self.assertFalse(h.get("/api/cart").json()["cart"]["items"])
        item = self.chat(h, "add the fastest one")["cart"]["items"][0]
        self.assertEqual((item["id"], item["quantity"]), (fastest["id"], 2))

    def test_comparison_must_not_start_a_new_order(self):
        h = self.client()
        for text in (
            "add the cheapest one",
            "which one is the fastest?",
            "compare these options",
        ):
            self.assertEqual(self.chat(h, text)["kind"], "clarify")
        self.assertFalse(h.get("/api/cart").json()["cart"]["items"])

    def test_affordable_quantity_keeps_the_original_food(self):
        h = self.client(city="Hyderabad", budget=500)
        reply = self.chat(h, "order four paneer biryanis")
        self.assertEqual(reply["kind"], "unavailable")
        self.assertIn("paneer biryani", reply["text"].lower())
        affordable = self.chat(h, reply["browse_action"]["prompt"])
        self.assertEqual(affordable["kind"], "options")
        self.assertTrue(affordable["dishes"])
        for d in affordable["dishes"]:
            self.assertIn("Paneer Biryani", d["name"])
            self.assertLessEqual(2 * d["price"], 500)
        self.assertFalse(h.get("/api/cart").json()["cart"]["items"])
        selected = self.chat(h, "I'll take the first one please")
        self.assertEqual(selected["cart"]["items"][0]["quantity"], 2)
        self.assertFalse(h.get("/api/orders").json())

    def test_missing_venue_cards_match_the_suggested_menu(self):
        h = self.client(city="Bengaluru", diet="nonveg", allergens=["peanut"])
        reply = self.chat(h, "order from Copper Garden 7")
        suggested = reply["browse_action"]["prompt"].split()[-1]
        self.assertEqual(reply["reason"], "VENUE_UNAVAILABLE")
        self.assertTrue(reply["dishes"])
        for d in reply["dishes"]:
            self.assertEqual(d["restaurant_id"], suggested)
            self.assertNotIn("peanut", d["allergens"])
        self.assertFalse(h.get("/api/cart").json()["cart"]["items"])

    def test_course_change_only_after_opt_in(self):
        h = self.client(city="Mumbai", allergens=["tree_nut"])
        first = self.chat(h, "dessert under 150")
        self.assertFalse(first["dishes"])
        picks = self.chat(h, first["browse_action"]["prompt"])["dishes"]
        self.assertTrue(picks)
        self.assertEqual(
            min(d["price"] for d in picks), first["availability"]["alternative_floor"]
        )
        reply = self.chat(h, "which is the cheapest one?")
        self.assertEqual(reply["dishes"], picks)
        self.assertFalse(h.get("/api/cart").json()["cart"]["items"])
        selected = self.chat(h, "choose the cheapest")
        self.assertEqual(selected["cart"]["total"], min(d["price"] for d in picks))
        self.assertEqual(selected["cart"]["restrictions"]["budget"], 149)

    def test_shortfall_without_raising_the_cap(self):
        for city, text, cap, count in (
            ("Hyderabad", "a dessert under 150", 149, 1),
            ("Pune", "order nine paneer biryanis", 400, 9),
        ):
            h = self.client(city=city, budget=400, allergens=["tree_nut"])
            offer = self.chat(h, text)
            shortfall = count * offer["availability"]["alternative_floor"] - cap
            self.assertGreater(shortfall, 0)
            self.assertIn(f"₹{shortfall:,} over", offer["text"])
            self.assertFalse(offer["dishes"])
            self.assertEqual(h.get("/api/profile").json()["profile"]["budget"], 400)
            self.assertFalse(h.get("/api/cart").json()["cart"]["items"])

    def test_changed_cart_invalidates_comparison(self):
        h = self.client(city="Delhi", diet="nonveg", budget=800)
        picks = self.chat(h, "show chicken for two")["dishes"]
        before = (
            h.post("/api/cart", json={"dish_id": picks[0]["id"]})
            .raise_for_status()
            .json()["cart"]
        )
        reply = self.chat(h, "add the cheapest one")
        self.assertEqual(reply.get("code"), "STALE")
        self.assertEqual(h.get("/api/cart").json()["cart"], before)
        self.assertFalse(h.get("/api/orders").json())

    def test_modified_selection_does_not_buy_an_unrelated_dish(self):
        h = self.client(city="Pune", diet="nonveg")
        picks = self.chat(h, "chicken biryani for two")["dishes"]
        reply = self.chat(h, "add the cheapest one under 100")
        self.assertEqual(reply["kind"], "clarify")
        self.assertFalse(h.get("/api/cart").json()["cart"]["items"])
        self.assertEqual(self.chat(h, "add " + picks[0]["id"])["code"], "BUDGET")
        self.assertFalse(h.get("/api/orders").json())

    def test_quantity_retry_is_bound_to_offer_and_budget(self):
        h = self.client(city="Hyderabad", budget=1200)
        first = self.chat(h, "order 5 paneer biryanis under 400 no peanuts")
        prompt = first["browse_action"]["prompt"]
        self.assertIn("1 serving", prompt)
        wrong = prompt.replace("1 serving", "3 servings")
        self.assertEqual(self.chat(h, wrong)["kind"], "clarify")
        self.assertFalse(h.get("/api/cart").json()["cart"]["items"])
        first = self.chat(h, "order 5 paneer biryanis")
        choices = self.chat(h, first["browse_action"]["prompt"])
        self.assertEqual(choices["kind"], "options")
        preview = self.chat(h, "first")
        self.assertEqual(preview["cart"]["items"][0]["quantity"], 1)
        self.assertEqual(preview["cart"]["restrictions"]["budget"], 399)
        self.assertIn("peanut", preview["cart"]["restrictions"]["allergens"])

    def test_in_stock_dishes_still_go_to_preview(self):
        for city in ("Mumbai", "Hyderabad", "Chennai"):
            with self.subTest(city=city):
                h = self.client(city=city, diet="nonveg", budget=500)
                reply = self.chat(h, "chicken biryani for two")
                self.assertEqual(reply["kind"], "preview")
                line = reply["cart"]["items"][0]
                self.assertIn("Chicken Biryani", line["name"])
                self.assertEqual(line["quantity"], 2)
                self.assertFalse(h.get("/api/orders").json())
