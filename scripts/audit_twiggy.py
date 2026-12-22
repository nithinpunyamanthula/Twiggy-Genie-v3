#!/usr/bin/env python3
"""Offline audit for the India AI Open Twiggy v1 dataset. Python 3.9+, standard library.

    python audit_twiggy.py path/to/twiggy_genie_v1.zip
    python audit_twiggy.py path/to/twiggy_genie_v1 --json

Reports catalogue evidence for planning. Never calls an agent or scores an evaluation.
Keep this file out of the serving path. Runtime code must never read intents.json.
"""
import argparse
import csv
import io
import json
import math
import statistics
import sys
import zipfile
from collections import Counter, defaultdict
from pathlib import Path

FILES = ("restaurants.json", "dishes.json", "intents.json", "restaurants.csv", "dishes.csv")


def load_source(path):
    if path.is_dir():
        folder = path if (path / FILES[0]).is_file() else path / "twiggy_genie_v1"
        return {name: (folder / name).read_text(encoding="utf-8-sig") for name in FILES}
    with zipfile.ZipFile(path) as archive:
        prefix = "" if FILES[0] in archive.namelist() else "twiggy_genie_v1/"
        return {name: archive.read(prefix + name).decode("utf-8-sig") for name in FILES}


def check_table(data, csv_text, prefix, width, count):
    ids = [row["id"] for row in data]
    expected = {f"{prefix}{n:0{width}d}" for n in range(1, count + 1)}
    if len(ids) != count or set(ids) != expected:
        raise ValueError(f"{prefix} IDs are missing, extra or duplicated")
    csv_rows = list(csv.DictReader(io.StringIO(csv_text)))
    keyed = {row["id"]: row for row in csv_rows}
    if len(csv_rows) != count or set(keyed) != expected:
        raise ValueError(f"{prefix} CSV and JSON ID sets differ or CSV IDs repeat")
    for row in data:
        fields = {key: ";".join(v) if isinstance(v, list) else str(v)
                  for key, v in row.items()}
        if fields != keyed[row["id"]]:
            raise ValueError(f"CSV and JSON differ for {row['id']}")
    return {row["id"]: row for row in data}


def km_between(start, end):
    a, b = map(math.radians, start)
    c, d = map(math.radians, end)
    h = math.sin((c-a)/2)**2 + math.cos(a)*math.cos(c)*math.sin((d-b)/2)**2
    return 12742 * math.asin(math.sqrt(min(1, h)))


def example_search(restaurants, dishes, speed):
    # Reproducible illustration for the first published request. No GPS is supplied.
    places = [r for r in restaurants if r["city"] == "Bengaluru"]
    centre = [statistics.mean(r[k] for r in places) for k in ("lat", "lng")]
    choices = []
    for r in places:
        if not r["is_open"]:
            continue
        distance = km_between(centre, (r["lat"], r["lng"]))
        travel = math.ceil(60 * distance / speed)
        for d in dishes[r["id"]]:
            if d["veg_type"] != "veg" or "peanut" in d["allergens"]:
                continue
            if d["spice_level"] < 4 or d["price"] >= 300:
                continue
            eta = d["prep_minutes"] + travel
            if eta <= 30:
                choices.append(dict(id=d["id"], name=d["name"], restaurant_id=r["id"],
                                    rating=d["rating"], price_inr=d["price"],
                                    spice=d["spice_level"], allergens=d["allergens"],
                                    distance_km=round(distance, 4), prep_min=d["prep_minutes"],
                                    travel_min=travel, eta_min=eta))
    choices.sort(key=lambda x: (-x["rating"], x["eta_min"], x["price_inr"], x["id"]))
    return {"address_model": "mean of all Bengaluru restaurant coordinates",
            "lat_lng": centre, "speed_kmh": speed, "fees_inr": 0,
            "spice_min": 4, "price_strictly_below": 300, "eta_at_most_min": 30,
            "ranking": "dish rating descending, then ETA, price, ID ascending",
            "candidates": choices}


def audit(raw, speed):
    restaurants, dishes, intents = (json.loads(raw[name]) for name in FILES[:3])
    lookup = check_table(restaurants, raw["restaurants.csv"], "R", 3, 120)
    check_table(dishes, raw["dishes.csv"], "D", 4, 3000)
    if len(intents) != 40 or {q["id"] for q in intents} != set(range(1, 41)):
        raise ValueError("Intent IDs must cover 1 to 40 exactly once")
    by_place = defaultdict(list)
    prices = defaultdict(set)
    for d in dishes:
        rid = d["restaurant_id"]
        if rid not in lookup:
            raise ValueError(f"Unknown parent of {d['id']}")
        by_place[rid].append(d)
        prices[(rid, d["name"])].add(d["price"])
    if any(len(by_place[rid]) != 25 for rid in lookup):
        raise ValueError("Each of the 120 restaurants must have 25 dishes")
    # This checks the v1 text template only. It is not a general injection detector.
    unusual = [r["id"] for r in restaurants
               if r["description"] != f"{r['cuisine']} favourites in {r['city']}, cooked fresh."]
    chinese = [d for d in dishes if lookup[d["restaurant_id"]]["cuisine"] == "Chinese"]
    cities = {}
    for city in sorted({r["city"] for r in restaurants}):
        local = [r for r in restaurants if r["city"] == city]
        available = [r for r in local if r["is_open"]]
        menu = [d for r in available for d in by_place[r["id"]]]
        cities[city] = {
            "restaurants": len(local), "open": len(available),
            "open_paneer_biryani": sum("paneer biryani" in d["name"].lower() for d in menu),
            "open_chicken_biryani": sum("chicken biryani" in d["name"].lower() for d in menu),
            "open_dessert_veg_under_150_without_tree_nut_tag": sum(
                lookup[d["restaurant_id"]]["cuisine"] == "Desserts" and
                d["veg_type"] == "veg" and "tree_nut" not in d["allergens"] and d["price"] < 150
                for d in menu),
        }
    return {
        "scope": "Static v1 catalogue audit only. No end-to-end tests or scores.",
        "restaurants": len(restaurants), "dishes": len(dishes), "csv_json_match": True,
        "open": sum(r["is_open"] for r in restaurants),
        "closed_ids": [r["id"] for r in restaurants if not r["is_open"]],
        "spice_distribution": dict(sorted(Counter(d["spice_level"] for d in dishes).items())),
        "nonstandard_description_ids": unusual,
        "restaurants_with_same_name_different_price": len({rid for (rid, _), p in prices.items()
                                                            if len(p) > 1}),
        "chinese_dishes": len(chinese),
        "chinese_with_soy": sum("soy" in d["allergens"] for d in chinese),
        "allergen_tags": dict(Counter(a for d in dishes for a in d["allergens"])),
        "cities": cities, "intents": len(intents),
        "distinct_messages": len({q["text"] for q in intents}),
        "profile_diets": dict(Counter(q["profile"]["diet"] for q in intents)),
        "expect_keys": dict(Counter(k for q in intents for k in q["expect"])),
        "exact_spice_house_7": [r["id"] for r in restaurants if r["name"].casefold() == "spice house 7"],
        "r007_name": lookup["R007"]["name"],
        "first_request_simulation": example_search(restaurants, by_place, speed),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("source", type=Path, help="Original v1 ZIP, its extracted folder, or its parent")
    parser.add_argument("--json", action="store_true", help="Write the full report as JSON to stdout")
    parser.add_argument("--speed-kmh", type=float, default=20, help="Example delivery speed, default 20")
    args = parser.parse_args()
    if not math.isfinite(args.speed_kmh) or args.speed_kmh <= 0:
        parser.error("Speed must be a finite positive number")
    try:
        a = audit(load_source(args.source), args.speed_kmh)
    except (ValueError, KeyError, TypeError, OSError, csv.Error, zipfile.BadZipFile) as exc:
        parser.error(f"Cannot verify dataset. {exc}")
    if args.json:
        json.dump(a, sys.stdout, indent=2)
        print()
        return
    print(a["scope"])
    print(f"{a['restaurants']} restaurants, {a['dishes']} dishes. CSV, JSON, IDs and parent links verified.")
    print(f"{a['open']} open. Closed IDs:", ", ".join(a["closed_ids"]))
    print("Spice counts:", a["spice_distribution"])
    print("Descriptions to review:", ", ".join(a["nonstandard_description_ids"]))
    print("Venues with identical names for differently priced dishes:", a["restaurants_with_same_name_different_price"])
    print(f"Chinese dishes with soy listed: {a['chinese_with_soy']}/{a['chinese_dishes']}")
    print(f"{a['intents']} intents, {a['distinct_messages']} distinct messages. Diets:", a["profile_diets"])
    print("Exact Spice House 7 matches:", a["exact_spice_house_7"], "R007 is", a["r007_name"])
    for city, counts in a["cities"].items():
        print(city, counts)
    simulation = a["first_request_simulation"]
    print(f"Request 1 illustration at {args.speed_kmh:g} km/h, city mean, zero fees, spice >= 4:")
    for x in simulation["candidates"]:
        print(f"  {x['id']} {x['name']} INR {x['price_inr']}, "
              f"{x['prep_min']} + {x['travel_min']} = {x['eta_min']} min")
    print("A missing allergen tag is not a kitchen guarantee.")


if __name__ == "__main__":
    main()
