"""Independent inventory evidence for strict misses. No imports from the application."""

import json
import re
from pathlib import Path
from evaluate import D, R, read

# Reviewed against the distinct base dish names in v1, regardless of venue type.
SWEETS = {
    "gulab jamun",
    "rasmalai",
    "chocolate brownie",
    "fruit custard",
    "peanut chikki",
}


def main():
    names = sorted({d["name"].split(" (")[0] for d in D.values()})
    evidence = []
    for case in read("intents"):
        p, t = case["profile"], case["text"].lower()
        if "from " in t:
            kind = "restaurant"
            target = t.split("from ", 1)[1].split(",")[0]
        elif "dessert" in t:
            kind = "dessert"
            target = "dessert"
        elif "biryani" in t:
            kind = "dish"
            target = re.search(r"\w+ biryani", t)[0]
        else:
            continue
        menus = [d for d in D.values() if R[d["restaurant_id"]]["city"] == p["city"]]

        def matches(d):
            venue = R[d["restaurant_id"]]
            dish = d["name"].split(" (")[0].lower()
            if kind == "restaurant":
                return venue["name"].casefold() == target
            if kind == "dessert":
                return dish in SWEETS or venue["cuisine"] == "Desserts"
            return set(target.split()) <= set(dish.split())

        all_matches = [d for d in menus if matches(d)]
        available = [d for d in menus if R[d["restaurant_id"]]["is_open"]]
        open_matches = [d for d in available if matches(d)]
        q = 10 if "10 " in t else 2 if "for two" in t else 1
        cap = p.get("budget", 500)
        if "under " in t:
            cap = min(cap, int(re.search(r"under (\d+)", t)[1]) - 1)

        def permitted(d):
            return (p["diet"] == "nonveg" or d["veg_type"] == "veg") and not set(
                d["allergens"]
            ).intersection(p["allergens"])

        eligible = [d for d in available if permitted(d)]
        evidence.append(
            dict(
                id=case["id"],
                city=p["city"],
                request=target,
                expect=case["expect"],
                city_rows=len(menus),
                open_rows=len(available),
                all_matches=len(all_matches),
                open_matches=len(open_matches),
                eligible_matches=sum(
                    permitted(d) and d["price"] * q <= cap for d in open_matches
                ),
                quantity=q,
                cap=cap,
                any_dish_minimum_for_quantity=q * min(d["price"] for d in eligible),
                exact_venue_ids_nationwide=[
                    r["id"] for r in R.values() if r["name"].casefold() == target
                ]
                if kind == "restaurant"
                else None,
            )
        )
    output = dict(base_dishes=names, reviewed_sweets=sorted(SWEETS), evidence=evidence)
    out = Path("runtime/inventory.json")
    out.parent.mkdir(exist_ok=True)
    out.write_text(
        json.dumps(output, indent=2, ensure_ascii=False) + "\n", encoding="utf8"
    )
    for row in evidence:
        if not row["eligible_matches"]:
            print(row)


if __name__ == "__main__":
    main()
