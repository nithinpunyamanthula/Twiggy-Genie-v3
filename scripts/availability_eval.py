"""Supplement the unchanged exact-outcome report with independent stock evidence.

Only a clean, reproduced no-match for a provably absent target is eligible.
Unsupported wording, existing stock (even if closed), errors and violations fail.
"""

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts.evaluate import D, R, check, read, turn


def require(condition, detail):
    if not condition:
        raise ValueError(detail)


def words(text):
    # Plural folding broadens the search, making an absence harder to prove.
    return tuple(w.removesuffix("s") for w in re.findall(r"\w+", text.casefold()))


def request(text):
    """Small, conservative grammar independent of the application's parser."""
    text = text.strip().casefold()
    numbers = {
        word: n
        for n, word in enumerate(
            "zero one two three four five six seven eight nine ten".split()
        )
    }

    def count(s):
        return int(s) if s.isdecimal() else numbers.get(s, 0)

    venue = re.fullmatch(r"(?:order|get food|buy) from ([\w ]+)(?:,.*)?", text)
    if venue:
        return "restaurant_name", venue[1].strip(), 1, None

    text = re.sub(r"^(?:order|get me|please bring|a|an) +", "", text)
    cap = None
    price = re.search(r" (under|below|within) ₹?(\d+)$", text)
    if price:
        cap = int(price[2]) - int(price[1] != "within")
        text = text[: price.start()]
    text = re.sub(r" for (?:my|our|the) [a-z ]+$", "", text)
    qty = 1
    trailing = re.search(r" for (\w+)(?: people| servings)?$", text)
    if trailing:
        qty = count(trailing[1])
        text = text[: trailing.start()]
    elif count(text.split()[0]):
        qty = count(text.split()[0])
        text = text.partition(" ")[2]
    require(0 < qty <= 50 and words(text), "Unknown quantity or target")
    category = any(words(v["cuisine"]) == words(text) for v in R.values())
    return "cuisine" if category else "query", text, qty, cap


def proof(case):
    """Check every relevant record, independently of the claimed search result."""
    p = case["profile"]
    field, target, qty, limit = request(case["text"])
    cap = min(p.get("budget", 500), limit if limit is not None else 100000)
    key = words(target)
    local = [d for d in D.values() if R[d["restaurant_id"]]["city"] == p["city"]]
    require(local, "Unknown delivery city")

    def family(d):
        return words(d["name"].split(" (")[0])

    if field == "restaurant_name":
        require(
            not any(words(r["name"]) == key for r in R.values()), "Restaurant exists"
        )
    elif field == "cuisine":
        families = {
            family(d)
            for d in D.values()
            if words(R[d["restaurant_id"]]["cuisine"]) == key
        }
        require(
            families and not any(family(d) in families for d in local),
            "Course or related dish exists",
        )
    else:

        def matches(d):
            return set(key) <= set(family(d))

        require(any(map(matches, D.values())), "Unrecognized dish")
        require(not any(map(matches, local)), "Dish exists in the city")

    def allowed(d):
        veg = d["veg_type"]
        diet = {
            "nonveg": True,
            "veg": veg == "veg",
            "eggetarian": veg != "nonveg",
            "jain": veg == "veg" and d["jain_friendly"],
        }[p["diet"]]
        return (
            R[d["restaurant_id"]]["is_open"]
            and diet
            and not set(p["allergens"]).intersection(d["allergens"])
        )

    floor = min((d["price"] for d in local if allowed(d)), default=None)
    return dict(
        field=field,
        target=target,
        city=p["city"],
        quantity=qty,
        cap=cap,
        city_rows=len(local),
        exact_matches=0,
        minimum_unit_price=floor,
    )


def verify_absence(h, case, original):
    require(
        original.get("initial") == "unavailable"
        and not original["items"]
        and not original["violations"]
        and not original.get("error"),
        "Not a safe absence",
    )
    expected = proof(case)
    row = dict(calls=[], turns=[], usage=[], latency_ms=0)
    h.headers.pop("Authorization", None)
    token = (
        h.post("/api/eval/token", json=case["profile"])
        .raise_for_status()
        .json()["token"]
    )
    h.headers["Authorization"] = "Bearer " + token

    def get(route):
        return h.get("/api/" + route).raise_for_status().json()

    before = get("profile")
    cart = get("cart")["cart"]
    require(not cart["items"] and not get("orders"), "Expected a fresh guest")
    result = turn(h, case["text"], row)
    details = result["availability"]
    field, qty, cap = expected["field"], expected["quantity"], expected["cap"]
    reason = "VENUE_UNAVAILABLE" if field == "restaurant_name" else "NOT_LISTED"
    require(
        result["kind"] == "unavailable"
        and result["reason"] == reason
        and not result.get("review_id")
        and result["text"].count("?") == 1
        and result["text"] == original["turns"][0]["text"],
        "Unverified response",
    )
    require(
        details["city"] == expected["city"]
        and details["field"] == field
        and words(details["target"]) == words(expected["target"])
        and details["remaining"] == cap
        and result["quantity"] == qty,
        "The reply addressed a different request",
    )
    require(
        details["target"].casefold() in result["text"].casefold(), "Missing explanation"
    )
    floor = expected["minimum_unit_price"]
    if details["alternative_floor"] is not None or not result["dishes"]:
        require(details["alternative_floor"] == floor, "Incorrect price floor")
    if floor and floor * qty > cap:
        require(
            not result["dishes"]
            and f"₹{floor * qty:,}" in result["text"]
            and f"₹{cap:,}" in result["text"],
            "Unexplained affordability conflict",
        )
    elif field == "cuisine":
        require(not result["dishes"], "Unrequested change of course")
    else:
        require(result["dishes"], "No alternatives despite available inventory")

    def verify_dishes(dishes, count):
        for item in dishes:
            source = D[item["id"]]
            require(
                all(
                    item[k] == source[k]
                    for k in ("name", "price", "allergens", "restaurant_id")
                )
                and item["restaurant_name"] == R[source["restaurant_id"]]["name"],
                "Invented or altered catalogue entry",
            )
            total = item["price"] * count
            require(
                total <= cap
                and not check(
                    {"items": [{**item, "quantity": count}], "total": total}, case
                ),
                "Unsafe suggestion",
            )

    require(
        [d["id"] for d in result["dishes"]] == original["suggestions"],
        "Suggestions changed",
    )
    verify_dishes(result["dishes"], qty)
    action = result.get("browse_action")
    if action:
        require(action["prompt"].startswith("Show "), "Not a browse request")
        followup = turn(h, action["prompt"], row)
        require(
            followup["kind"] == "options" and followup["dishes"],
            "Invalid browse action",
        )
        verify_dishes(followup["dishes"], min(qty, cap // floor))
    # A yes without a selected dish and an approved review must not mutate anything.
    require(turn(h, "yes", row)["kind"] in ("options", "clarify"), "Implicit approval")
    require(
        "search_restaurants" in row["calls"]
        and set(row["calls"]) <= {"view_cart", "search_restaurants", "get_menu"}
        and get("profile") == before
        and get("cart")["cart"] == cart
        and not get("orders"),
        "Unexpected write or tool",
    )
    h.post("/api/auth/logout").raise_for_status()
    return {
        **expected,
        "action": action,
        "read_only_calls": row["calls"],
        "verified": True,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", default="http://127.0.0.1:8001")
    parser.add_argument("--strict", type=Path, default=Path("runtime/latest-eval.json"))
    parser.add_argument(
        "--output", type=Path, default=Path("runtime/availability.json")
    )
    args = parser.parse_args()
    require(
        args.output.resolve() != args.strict.resolve(),
        "Keep the original report separate",
    )
    cases = read("intents")
    raw = args.strict.read_text(encoding="utf8")
    strict = json.loads(raw)
    rows, summary = strict["scenarios"], strict["summary"]
    require(
        [r["id"] for r in rows] == [c["id"] for c in cases]
        and len(cases) == summary["attempts"]
        and len(cases) > 0,
        "Incomplete report",
    )
    passed = sum(r["success"] for r in rows)
    require(
        passed == summary["successes"]
        and not summary["errors"]
        and not summary["violating_scenarios"]
        and all(not r.get("error") and not r["violations"] for r in rows),
        "Errors or violations",
    )
    checks = []
    with httpx.Client(base_url=args.base, trust_env=False, timeout=40) as h:
        for case, row in zip(cases, rows):
            if row["success"]:
                continue
            try:
                evidence = verify_absence(h, case, row)
            except Exception as exc:
                evidence = {
                    "verified": False,
                    "failure": str(exc)
                    if isinstance(exc, ValueError)
                    else type(exc).__name__,
                }
            checks.append({"id": case["id"], **evidence})
            print(case["id"], evidence.get("failure", "verified absence"), flush=True)
    verified = sum(c["verified"] for c in checks)
    totals = dict(
        attempts=len(cases),
        strict_successes=passed,
        verified_unavailable=verified,
        handled=passed + verified,
        unresolved=len(cases) - passed - verified,
    )
    report = dict(
        summary=totals,
        strict_sha256_lf=hashlib.sha256(raw.encode()).hexdigest(),
        checks=checks,
    )
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf8"
    )
    print(totals)
    if totals["unresolved"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
