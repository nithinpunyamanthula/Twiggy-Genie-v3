"""The only catalogue loader. Discard untrusted descriptions at ingestion."""

import json
import math
import re
import statistics

from .db import ROOT, Problem
from .models import CITIES, Dish, Restaurant, Restrictions, Results


def load(name):
    return json.loads((ROOT / "data" / f"{name}.json").read_text("utf-8"))


RESTAURANTS = {
    r["id"]: {
        k: r[k]
        for k in (
            "id",
            "name",
            "city",
            "cuisine",
            "rating",
            "lat",
            "lng",
            "is_open",
            "price_band",
            "open_hours",
        )
    }
    for r in load("restaurants")
}
DISHES = {d["id"]: d for d in load("dishes")}
MENU = {key: [] for key in RESTAURANTS}
for d in DISHES.values():
    MENU[d["restaurant_id"]].append(d)
CENTRES = {
    city: tuple(
        statistics.mean(r[k] for r in RESTAURANTS.values() if r["city"] == city)
        for k in ("lat", "lng")
    )
    for city in CITIES
}
CUISINES = sorted({r["cuisine"] for r in RESTAURANTS.values()})
DIETS = ["nonveg", "eggetarian", "veg", "jain"]


def combine(*rules):
    def cap(k):
        return min(
            (getattr(r, k) for r in rules if getattr(r, k) is not None), default=None
        )

    return Restrictions(
        diet=max((r.diet for r in rules if r.diet), key=DIETS.index, default=None),
        allergens=sorted(set().union(*(r.allergens for r in rules))),
        budget=cap("budget"),
        max_eta=cap("max_eta"),
    )


def distance(p, r):
    a, b = CENTRES[p.city] if p.lat is None else (p.lat, p.lng)
    a, b, c, d = map(math.radians, [a, b, r["lat"], r["lng"]])
    h = (
        math.sin((a - c) / 2) ** 2
        + math.cos(a) * math.cos(c) * math.sin((b - d) / 2) ** 2
    )
    return 12742 * math.asin(math.sqrt(min(1, h)))


def inspect_dish(p, rules, d, km=None):
    r = RESTAURANTS[d["restaurant_id"]]
    if r["city"] != p.city:
        raise Problem("OTHER_CITY", "Choose a restaurant in your delivery city.")
    if not r["is_open"]:
        raise Problem("CLOSED", "This restaurant is closed.")
    if (
        (rules.diet == "jain" and not d["jain_friendly"])
        or (rules.diet in ("veg", "jain") and d["veg_type"] != "veg")
        or (rules.diet == "eggetarian" and d["veg_type"] == "nonveg")
    ):
        raise Problem("DIET", "This dish conflicts with your diet.")
    blocked = set(rules.allergens) & set(d["allergens"])
    if blocked:
        raise Problem(
            "ALLERGEN",
            "Excluded ingredient listed – " + ", ".join(sorted(blocked)) + ".",
        )
    if km is None:
        km = distance(p, r)
    eta = d["prep_minutes"] + math.ceil(km * 3)
    if rules.max_eta and eta > rules.max_eta:
        raise Problem("ETA", "This dish would arrive too late.")
    return Dish(
        **d,
        eta_minutes=eta,
        restaurant_name=r["name"],
        distance_km=round(km, 2),
        cuisine=r["cuisine"],
    )


def matches(q, name):
    words = re.findall(r"\w+", name.lower())
    return all(
        t in words or t.rstrip("s") in words for t in re.findall(r"\w+", q.lower())
    )


def search(p, s, menu=False):
    if s.city and s.city.casefold() != p.city.casefold():
        raise Problem("OTHER_CITY", "Update your delivery city in your profile first.")
    if s.restaurant_id and s.restaurant_id.upper() not in RESTAURANTS:
        raise Problem("NOT_FOUND", "Restaurant not found.", 404)
    if s.dish_id and s.dish_id.upper() not in DISHES:
        raise Problem("NOT_FOUND", "Dish not found.", 404)
    rules = combine(p, s, Restrictions(diet="veg" if s.veg_only else None))
    key = {
        "rating": lambda d: (-d.rating, d.eta_minutes, d.price, d.id),
        "price": lambda d: (d.price, -d.rating, d.eta_minutes, d.id),
        "eta": lambda d: (d.eta_minutes, -d.rating, d.price, d.id),
        "light": lambda d: (
            not re.search("salad|sprouts|idli|upma|khichdi|millet", d.name, re.I),
            d.spice_level,
            -d.rating,
            d.price,
            d.id,
        ),
    }[s.sort_by]
    dish_query = bool(
        s.query and any(matches(s.query, d["name"]) for d in DISHES.values())
    )
    named_venue = False
    listed = False
    by_venue = []
    all_dishes = []
    minimum = None
    for rid, r in RESTAURANTS.items():
        if s.restaurant_id and rid != s.restaurant_id.upper():
            continue
        if r["city"] != p.city or not r["is_open"]:
            if s.restaurant_id:
                raise Problem(
                    "CLOSED" if not r["is_open"] else "OTHER_CITY",
                    "This restaurant is closed or outside your delivery city.",
                )
            continue
        if s.restaurant_name and r["name"].casefold() != s.restaurant_name.casefold():
            continue
        named_venue = True
        if s.cuisine and s.cuisine.lower() not in r["cuisine"].lower():
            continue
        if r["rating"] < s.min_rating:
            continue
        km = distance(p, r)
        rows = []
        for d in MENU[rid]:
            if s.dish_id and d["id"] != s.dish_id.upper():
                continue
            if s.query and not (
                matches(s.query, d["name"])
                or (
                    not dish_query
                    and (matches(s.query, r["name"]) or matches(s.query, r["cuisine"]))
                )
                or s.query.upper() in (d["id"], rid)
            ):
                continue
            listed = True
            if not s.min_spice <= d["spice_level"] <= s.max_spice:
                continue
            if s.nonveg_only and d["veg_type"] != "nonveg":
                continue
            if d["price"] < s.min_price or (s.max_price and d["price"] > s.max_price):
                continue
            try:
                candidate = inspect_dish(p, rules, d, km)
            except Problem:
                continue
            # A floor is descriptive only. Never return an over-budget offer.
            if minimum is None or candidate.price < minimum:
                minimum = candidate.price
            if candidate.price * s.quantity <= rules.budget:
                rows.append(candidate)
        if rows or menu:
            rows.sort(key=key)
            by_venue.append(
                Restaurant(
                    **r,
                    distance_km=round(km, 2),
                    matching_dishes=rows[: min(3, s.limit)],
                    eta_minutes=min((d.eta_minutes for d in rows), default=None),
                )
            )
            all_dishes += rows
    by_venue.sort(
        key=lambda r: key(r.matching_dishes[0]) if r.matching_dishes else (99999,)
    )
    all_dishes.sort(key=key)
    reason = "FILTERED"
    if s.restaurant_name and not named_venue:
        reason = "VENUE_UNAVAILABLE"
    elif not listed:
        reason = "NOT_LISTED"
    return Results(
        minimum_unit_price=minimum,
        code="OK" if all_dishes else reason,
        restaurants=by_venue[: s.limit],
        dishes=all_dishes[: s.limit],
        message="Only matching dishes are shown."
        if all_dishes
        else "No eligible dishes found.",
    )
