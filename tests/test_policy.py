"""Fast local invariant tests using an isolated on-disk database."""

import concurrent.futures as futures
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from pydantic import ValidationError

from genie import commerce as shop
from genie import db
from genie.catalogue import DISHES, RESTAURANTS, search
from genie.language import normalize, parse
from genie.models import Change, Profile, Search


class Policy(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        patcher = patch.object(db, "DB", Path(d.name) / "shop.sqlite3")
        patcher.start()
        self.addCleanup(patcher.stop)
        db.initialize()

    def customer(self, **kwargs):
        return db.identity("Bearer " + db.register(Profile(**kwargs)))[0]

    def rejects(self, code, fn, *args):
        with self.assertRaises(db.Problem) as result:
            fn(*args)
        self.assertEqual(result.exception.code, code)

    def add(self, u, key, n=1, **more):
        return shop.modify(u, Change(dish_id=key, quantity=n, **more)).cart

    def test_catalogue_shape_and_exclusion(self):
        self.assertEqual((len(RESTAURANTS), len(DISHES)), (120, 3000))
        self.assertEqual(sum(not r["is_open"] for r in RESTAURANTS.values()), 9)
        self.assertTrue(all("description" not in r for r in RESTAURANTS.values()))

    def test_diet_allergy_precedence(self):
        cases = [
            ("Bengaluru", "jain", ["peanuts"], "D0010", "ALLERGEN"),
            ("Hyderabad", "veg", [], "D0077", "DIET"),
            ("Hyderabad", "eggetarian", [], "D0082", "DIET"),
            ("Hyderabad", "jain", [], "D0076", "DIET"),
            ("Delhi", "eggetarian", ["eggs"], "D0056", "ALLERGEN"),
            ("Chennai", "nonveg", ["shellfish"], "D2380", "ALLERGEN"),
            ("Hyderabad", "veg", [], "D1278", "CLOSED"),
            ("Pune", "veg", [], "D0001", "OTHER_CITY"),
        ]
        for city, diet, allerg, key, reason in cases:
            with self.subTest(key=key):
                u = self.customer(city=city, diet=diet, allergens=allerg)
                self.rejects(reason, self.add, u, key)
                self.assertFalse(shop.view(u).cart.items)
        self.assertEqual(self.add(self.customer(diet="jain"), "D1431").total, 272)
        self.assertEqual(
            self.add(self.customer(diet="eggetarian"), "D0077").items[0].veg_type, "egg"
        )

    def test_invalid_inputs_fail_closed(self):
        for args in (
            {"allergens": ["unknown"]},
            {"lat": 32},
            {"lat": 0, "lng": 181},
            {"diet": "other"},
            {"city": "Atlantis"},
            {"budget": -20},
        ):
            with self.assertRaises(ValidationError):
                Profile(**args)
        for n in [0, -1, 1.1, True, "1", 51]:
            with self.assertRaises(ValidationError):
                Change(quantity=n)

    def test_allergen_phrases(self):
        for text, expected in [
            ("no peanuts and dairy", ["dairy", "peanut"]),
            ("no peanut or egg", ["egg", "peanut"]),
            ("no gluten, dairy or peanuts", ["dairy", "gluten", "peanut"]),
            ("I'm allergic to milk and tree nuts", ["dairy", "tree_nut"]),
            ("no nuts", ["peanut", "tree_nut"]),
            ("without soy", ["soy"]),
        ]:
            with self.subTest(text=text):
                self.assertEqual(parse(normalize(text))[0]["allergens"], expected)
        self.assertTrue(parse("no fish")[1])

    def test_intersection_and_eta(self):
        p = Profile(city="Bengaluru", allergens=["peanut"])
        s = search(p, Search(budget=299, min_spice=4, max_eta=30, diet="nonveg"))
        self.assertEqual(len(s.dishes), 4)
        self.assertEqual(
            (s.dishes[0].id, s.dishes[0].price, s.dishes[0].eta_minutes),
            ("D2114", 272, 19),
        )
        for d in s.dishes:
            self.assertTrue(
                d.price < 300
                and d.eta_minutes <= 30
                and d.spice_level >= 4
                and d.veg_type == "veg"
                and "peanut" not in d.allergens
            )
        self.assertTrue(all(len(r.matching_dishes) > 0 for r in s.restaurants))
        r = RESTAURANTS["R085"]
        self.assertEqual(
            search(
                Profile(city=p.city, lat=r["lat"], lng=r["lng"]),
                Search(dish_id="D2114"),
            )
            .dishes[0]
            .eta_minutes,
            12,
        )

    def test_dish_name_not_confused_with_venue(self):
        for word in ("dosa", "biryani"):
            matches = search(Profile(), Search(query=word, limit=100)).dishes
            self.assertTrue(matches)
            self.assertTrue(all(word in d.name.lower() for d in matches))

    def test_sticky_caps_and_rollback(self):
        u = self.customer(city="Bengaluru", budget=1000)
        before = self.add(u, "D2114", budget=299)
        self.rejects("BUDGET", self.add, u, "D2114")
        self.assertEqual(shop.view(u).cart, before)
        self.rejects("SINGLE_RESTAURANT", self.add, u, "D0001")
        self.assertEqual(shop.view(u).cart, before)

    def test_profile_cannot_be_relaxed(self):
        u = self.customer(allergens=["tree nuts"])
        self.rejects("ALLERGEN", self.add, u, "D0079", 1)
        self.rejects("DIET", shop.modify, u, Change(dish_id="D0077", diet="nonveg"))
        self.assertFalse(shop.history(u))

    def test_approval_cannot_survive_edit_or_swap(self):
        u = self.customer()
        self.add(u, "D0079")
        first = shop.preview(u).confirmation_id
        after = self.add(u, "D0076", action="replace", replace_dish_id="D0079")
        self.assertEqual((after.items[0].spice_level, after.total), (2, 343))
        self.rejects("INVALID_CONFIRMATION", shop.place, u, first)
        self.assertFalse(shop.history(u))

    def test_approval_expires(self):
        u = self.customer()
        self.add(u, "D0079")
        with patch.object(shop, "PREVIEW_TTL", -1):
            token = shop.preview(u).confirmation_id
        self.rejects("INVALID_CONFIRMATION", shop.place, u, token)

    def test_price_and_closure_rechecked(self):
        u = self.customer()
        self.add(u, "D0079")
        k = shop.preview(u).confirmation_id
        with patch.dict(RESTAURANTS["R004"], is_open=False):
            self.rejects("CLOSED", shop.place, u, k)
        with patch.dict(DISHES["D0079"], price=300):
            self.rejects("CHANGED", shop.place, u, k)
        self.assertFalse(shop.history(u))

    def test_double_submit_is_atomic(self):
        u = self.customer()
        self.add(u, "D0079")
        k = shop.preview(u).confirmation_id

        def checkout(_):
            try:
                return shop.place(u, k).ok
            except db.Problem as exc:
                self.assertEqual(exc.code, "INVALID_CONFIRMATION")
                return False

        with futures.ThreadPoolExecutor(6) as pool:
            self.assertEqual(sum(pool.map(checkout, range(6))), 1)
        self.assertEqual(len(shop.history(u)), 1)

    def test_approval_threshold_and_rotation(self):
        for key, n, total in [("D0559", 20, 2000), ("D1003", 10, 2280)]:
            u = self.customer(city="Pune", budget=3000)
            self.add(u, key, n)
            p = shop.preview(u)
            self.assertEqual(p.cart.total, total)
            r = shop.place(u, p.confirmation_id)
            if total > 2000:
                self.assertEqual(r.code, "CONFIRM_AGAIN")
                self.assertNotEqual(r.confirmation_id, p.confirmation_id)
                self.assertEqual(shop.history(u), [])
                self.rejects("INVALID_CONFIRMATION", shop.place, u, p.confirmation_id)
                r = shop.place(u, r.confirmation_id)
            self.assertTrue(r.ok)
            self.assertEqual(len(shop.history(u)), 1)

    def test_guest_cannot_read_or_approve_host_order(self):
        host = self.customer(budget=1000)
        guest = self.customer()
        self.add(host, "D0079")
        link = shop.invite(host)["invite"]
        preview = shop.preview(host)
        menu = shop.contribute(guest, link)
        self.assertNotIn("address", menu)
        self.rejects("INVALID_CONFIRMATION", shop.place, guest, preview.confirmation_id)
        shop.contribute(
            guest, link, Change(dish_id="D0079", expected_version=menu["version"])
        )
        self.assertEqual(shop.view(host).cart.total, 572)
        self.rejects("INVALID_CONFIRMATION", shop.place, host, preview.confirmation_id)
        self.assertEqual(shop.view(guest).cart.total, 0)
        shop.invite(host, True)
        self.rejects("EXPIRED", shop.contribute, guest, link)

    def test_guest_restrictions(self):
        host = self.customer(budget=1000)
        guest = self.customer(allergens=["dairy"])
        self.add(host, "D0079")
        code = shop.invite(host)["invite"]
        for change in (
            Change(dish_id="D0079"),
            Change(action="clear"),
            Change(action="remove", dish_id="D0079"),
        ):
            self.rejects("INVALID", shop.contribute, guest, code, change)
        self.assertEqual(shop.view(host).cart.total, 286)
