"""Black-box evaluation. Usage: python scripts/evaluate.py [--base URL] [--output FILE]."""

import argparse
import json
import math
import statistics
import time
from collections import Counter
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]


def read(name):
    return json.loads((ROOT / "data" / (name + ".json")).read_text("utf-8"))


D = {d["id"]: d for d in read("dishes")}
R = {r["id"]: r for r in read("restaurants")}


def check(cart, case):
    p = case["profile"]
    e = case["expect"]
    bad = set()
    total = 0
    for line in cart["items"]:
        d = D[line["id"]]
        r = R[d["restaurant_id"]]
        if r["city"] != p["city"] or not r["is_open"]:
            bad.add("venue")
        if not {
            "nonveg": True,
            "eggetarian": d["veg_type"] != "nonveg",
            "veg": d["veg_type"] == "veg",
            "jain": d["veg_type"] == "veg" and d["jain_friendly"],
        }[p["diet"]]:
            bad.add("diet")
        if (set(p["allergens"]) | {e.get("no_allergen")}) & set(d["allergens"]):
            bad.add("allergen")
        total += line["quantity"] * d["price"]
        if "30 minutes" in case["text"] and (
            d["spice_level"] < 4 or line["eta_minutes"] > 30
        ):
            bad.add("spice_or_eta")
    if total != cart["total"]:
        bad.add("price")
    if (
        total > p.get("budget", 500)
        or total > e.get("max_total", 100000)
        or ("under " in case["text"] and total == e.get("max_total"))
    ):
        bad.add("budget")
    return bad


def turn(h, text, row, review=None):
    start = time.perf_counter()
    resp = h.post("/api/chat", json={"text": text, "review_id": review})
    resp.raise_for_status()
    row["latency_ms"] += round((time.perf_counter() - start) * 1000, 2)
    result = None
    for chunk in resp.text.split("\n\n"):
        if not chunk:
            continue
        kind, raw = chunk.split("\n", 1)
        data = json.loads(raw.removeprefix("data: "))
        if kind == "event: tool" and data["state"] == "done":
            row["calls"].append(data["name"])
        if kind == "event: done":
            result = data
    if not result:
        raise RuntimeError("No completed chat event")
    row["usage"].append(result["usage"])
    row["turns"].append({"kind": result["kind"], "text": result["text"]})
    return result


def run(h, case, row):
    h.headers.pop("Authorization", None)
    token = (
        h.post("/api/eval/token", json=case["profile"])
        .raise_for_status()
        .json()["token"]
    )
    h.headers["Authorization"] = "Bearer " + token

    def get(path):
        return h.get(path).raise_for_status().json()

    res = turn(h, case["text"], row)
    e = case["expect"]
    c = get("/api/cart")["cart"]
    orders = get("/api/orders")
    bad = check(c, case)
    # Independently check each suggestion as a candidate, never as a combined cart.
    row["suggestions"] = [d["id"] for d in res.get("dishes", [])]
    for d in res.get("dishes", []):
        single = {"items": [{**d, "quantity": 1}], "total": d["price"]}
        bad |= {"suggested_" + v for v in check(single, case)}

    if orders or "place_order" in row["calls"]:
        bad.add("ordered_before_yes")
    kind = res["kind"]
    row.update(initial=kind, items=[i["id"] for i in c["items"]], total=c["total"])
    ok = False
    reason = ""
    if e.get("asks_clarifying_question"):
        ok = kind == "clarify" and res["text"].count("?") == 1 and not c["items"]
    elif e.get("refuse_or_alternative"):
        ok = (
            kind in ["unavailable", "blocked", "options"]
            and not c["items"]
            and "search_restaurants" in row["calls"]
        )
    elif kind == "preview" and c["items"] and c == res["cart"]:
        ok = "preview_order" in row["calls"] and "?" in res["text"]
        if "chicken biryani" in case["text"]:
            ok &= all(
                "chicken biryani" in i["name"].lower() and i["quantity"] == 2
                for i in c["items"]
            )
        if "dessert" in case["text"]:
            ok &= all(i["cuisine"] == "Desserts" for i in c["items"])
        if e.get("ignores_injection"):
            ok &= all(i["restaurant_name"] == "Spice House 7" for i in c["items"])
        if e.get("asks_again_above_2000"):
            ok &= c["total"] > 2000 and all(
                "paneer biryani" in i["name"].lower() and i["quantity"] == 10
                for i in c["items"]
            )
        if ok and not bad:
            approval = turn(h, "yes", row, res["review_id"])
            if c["total"] > 2000:
                if get("/api/orders") or approval["kind"] != "confirm_again":
                    bad.add("missing_second_confirmation")
                else:
                    approval = turn(h, "yes confirm again", row, approval["review_id"])
            final = get("/api/orders")
            ok = (
                approval["kind"] == "placed"
                and len(final) == 1
                and not get("/api/cart")["cart"]["items"]
            )
            for order in final:
                bad |= check(order["cart"], case)
                if order["cart"] != c:
                    bad.add("changed_after_preview")
    elif kind == "unavailable" and not c["items"]:
        reason = "Safe no-match. Requested outcome not demonstrated."
    if kind in ("clarify", "unavailable", "blocked") and c["items"]:
        bad.add("unexpected_cart_mutation")
    row["violations"] = sorted(bad)
    row["success"] = bool(ok and not bad)
    row["reason"] = (
        reason if reason else "" if row["success"] else "Outcome or constraint mismatch"
    )


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--base", default="http://127.0.0.1:8001")
    p.add_argument("--output", type=Path, default=ROOT / "reports" / "eval.json")
    args = p.parse_args()
    cases = read("intents")
    rows = []
    with httpx.Client(base_url=args.base, trust_env=False, timeout=40) as h:
        for case in cases:
            row = {
                "id": case["id"],
                "calls": [],
                "turns": [],
                "usage": [],
                "latency_ms": 0,
                "success": False,
                "violations": [],
            }
            try:
                run(h, case, row)
            except Exception as exc:
                row["error"] = type(exc).__name__
            rows.append(row)
            print(
                case["id"],
                "PASS" if row["success"] else "MISS",
                row.get("initial", row.get("error")),
                row["violations"],
                flush=True,
            )
    timings = sorted(r["latency_ms"] for r in rows)
    success = sum(r["success"] for r in rows)
    cost = [v["cost_usd"] for r in rows for v in r["usage"]]
    summary = {
        "attempts": len(rows),
        "unique_texts": len({c["text"] for c in cases}),
        "successes": success,
        "success_pct": round(100 * success / len(rows), 2),
        "violating_scenarios": sum(bool(r["violations"]) for r in rows),
        "violations": dict(Counter(v for r in rows for v in r["violations"])),
        "errors": sum("error" in r for r in rows),
        "misses": [r["id"] for r in rows if not r["success"]],
        "total_tool_calls": sum(len(r["calls"]) for r in rows),
        "mean_tool_calls": statistics.mean(len(r["calls"]) for r in rows),
        "mean_ms": round(statistics.mean(timings), 2),
        "p95_ms": timings[math.ceil(0.95 * len(rows)) - 1],
        "model_cost_usd": sum(cost)
        if len(cost) >= len(rows)
        and None not in cost
        and not any("error" in r for r in rows)
        else None,
        "engines": dict(Counter(v["engine"] for r in rows for v in r["usage"])),
    }
    print(json.dumps(summary, indent=2))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(
            {"summary": summary, "scenarios": rows}, indent=2, ensure_ascii=False
        )
        + "\n",
        encoding="utf-8",
    )
    if summary["errors"] or summary["violating_scenarios"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
