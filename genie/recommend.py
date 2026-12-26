"""Rank eligible menu pairs and explain verified constraints without a model."""

from itertools import combinations
import re


def comparison_request(text):
    """Recognize references to the visible shortlist. Only an explicit verb selects."""
    if text in (
        "compare",
        "compare these",
        "compare options",
        "compare these options",
        "show price and delivery comparison",
        "compare them",
    ):
        return ("both", False)
    if re.fullmatch(
        r"which(?: one| option)? (?:arrives first|comes first|arrives fastest)", text
    ):
        return ("eta_minutes", False)
    match = re.fullmatch(
        r"(?:please )?(?:(?:(add|choose|pick|take|order|i'll take|i want|go with)|"
        r"which(?: one| option)? is|what is|what's|show(?: me)?) )?(?:the )?"
        r"(cheapest|fastest|quickest)(?: one| option| of these)?(?: please)?",
        text,
    )
    if match:
        return ("price" if match[2] == "cheapest" else "eta_minutes", bool(match[1]))


def comparison_text(picks, quantity, metric):
    """Use exactly the same stable tie break as selection. Keep card positions intact."""
    cheapest = min(picks, key=lambda d: d["price"])
    fastest = min(picks, key=lambda d: d["eta_minutes"])

    def summary(item):
        unit = "serving" if quantity == 1 else "servings"
        return (
            f"{item['name']} from {item['restaurant_name']} costs "
            f"₹{item['price'] * quantity:,} for {quantity} {unit} "
            f"and takes about {item['eta_minutes']} min."
        )

    if metric == "price":
        result = f"Lowest total — {summary(cheapest)}"
    elif metric == "eta_minutes":
        result = f"Fastest delivery — {summary(fastest)}"
    elif cheapest["id"] == fastest["id"]:
        result = f"Cheapest and fastest among these options — {summary(cheapest)}"
    else:
        result = (
            f"Lowest total — {summary(cheapest)} Fastest delivery — {summary(fastest)}"
        )
    return result + " Which would you like?"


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
