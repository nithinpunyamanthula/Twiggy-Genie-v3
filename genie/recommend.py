"""Rank eligible menu pairs and explain verified constraints without a model."""

from itertools import combinations


def pair(rows, budget):
    matches = [
        (a, b)
        for a, b in combinations(rows, 2)
        if a["restaurant_id"] == b["restaurant_id"]
        and a["name"].split(" (")[0] != b["name"].split(" (")[0]
        and a["price"] + b["price"] <= budget
    ]
    if not matches:
        return []
    return list(
        min(
            matches,
            key=lambda x: (
                -sum(d["rating"] for d in x),
                max(d["eta_minutes"] for d in x),
                sum(d["price"] for d in x),
                x[0]["id"],
                x[1]["id"],
            ),
        )
    )


def explain(rows, filters, balance):
    qty = filters.get("quantity", 1)
    for d in rows:
        cost = qty * d["price"]
        notes = (
            [f"{qty} × ₹{d['price']} = ₹{cost:,} · ₹{balance - cost:,} left"]
            if qty > 1
            else [f"₹{balance - cost:,} left after one"]
        )
        if filters.get("max_eta"):
            notes.append(f"within {filters['max_eta']} min")
        if filters.get("allergens"):
            notes.append(
                "no listed " + ", ".join(filters["allergens"]).replace("_", " ")
            )
        if "min_spice" in filters or "max_spice" in filters:
            notes.append(f"spice {d['spice_level']}/5")
        if filters.get("min_rating"):
            notes.append(f"venue rated ≥ {filters['min_rating']:g}")
        d["why"] = " · ".join(notes)
    return rows
