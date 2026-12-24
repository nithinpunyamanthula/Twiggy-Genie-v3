"""Check real MiniLM results, catalogue eligibility and the optional hosted search."""

import argparse
import json
from pathlib import Path
import re
import sys
import time

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from genie import catalogue as cat
from genie.cpu_search import CPUWorker
from genie.discovery import PORTION, REVISION, Ranker, describe
from genie.models import Profile

CASES = [
    ("a warm rice dish", "Hyderabad", [], 500, "rice|biryani", 3),
    ("a warm rice dish", "Hyderabad", ["peanut"], 500, "biryani", 2),
    ("rice without peanuts", "Hyderabad", [], 500, "biryani", 2),
    ("cottage cheese", "Pune", [], 500, "paneer", 1),
    ("steamed breakfast", "Bengaluru", [], 500, "idli", 1),
    ("veg dum biryani", "Hyderabad", [], 500, "veg dum biryani", 1),
    ("something sweet", "Delhi", [], 500, "brownie|custard|jamun|chikki|rasmalai", 1),
    ("masala dosa", "Bengaluru", [], 500, "masala dosa", 1),
    ("a fresh salad", "Hyderabad", [], 500, "salad", 1),
    ("chicken biryani", "Hyderabad", [], 500, "", 0),
    ("rice", "Hyderabad", [], 100, "", 0),
]


def remote(client, route, inputs):
    path = "/discover/gradio_api/call/" + route
    response = client.post(path, json={"data": inputs}).raise_for_status()
    event = ""
    with client.stream("GET", path + "/" + response.json()["event_id"]) as stream:
        stream.raise_for_status()
        for line in stream.iter_lines():
            if line.startswith("event: "):
                event = line[7:]
            if line.startswith("data: ") and event == "error":
                raise RuntimeError("Hosted search failed")
            if line.startswith("data: ") and event == "complete":
                return json.loads(line[6:])[0]
    raise RuntimeError("Search stream closed before completion")


def validate(case, text):
    q, city, excluded, cap, pattern, minimum = case
    backend = text.splitlines()[0]
    ids = re.findall(r"^(D\d+) ·", text, re.M)
    assert minimum <= len(ids) <= 5, (q, backend, ids)
    if not minimum:
        assert not ids and backend.startswith("No eligible match"), text
    else:
        assert backend.startswith("MiniLM"), backend
    profile = Profile(city=city, diet="veg", budget=cap, allergens=excluded)
    families = []
    for dish_id in ids:
        dish = cat.inspect_dish(profile, profile, cat.DISHES[dish_id])
        assert dish.price <= cap and re.search(pattern, dish.name, re.I), dish.name
        assert f"{dish_id} · {dish.name} · ₹{dish.price} ·" in text
        if "without peanuts" in q:
            assert "peanut" not in dish.allergens
        families.append(PORTION.sub("", dish.name))
    assert len(set(families)) == len(families)
    return backend, ids, families


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--base", help="Public HTTPS origin. Omit to use local CPU weights."
    )
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    rows = []

    def unavailable(*_):
        raise TimeoutError("simulated GPU queue timeout")

    ranker = None if args.base else Ranker(gpu=unavailable, cpu=CPUWorker())
    with httpx.Client(base_url=args.base or "", timeout=120, trust_env=False) as client:
        # Compare automatic device selection with direct CPU on identical inputs.
        for route, cases in (("discover", CASES[:2]), ("discover_cpu", CASES)):
            for case in cases:
                q, city, tags, cap, *_ = case
                inputs = [q, city, "veg", tags, cap]
                started = time.monotonic()
                if args.base:
                    text = remote(client, route, inputs)
                else:
                    text = describe(*inputs, ranker, cpu_only=route == "discover_cpu")
                ms = round(1000 * (time.monotonic() - started), 2)
                backend, ids, families = validate(case, text)
                if ids and route == "discover_cpu":
                    assert backend == "MiniLM · CPU"
                if not args.base and route == "discover":
                    assert "GPU fallback" in backend
                rows.append(
                    dict(
                        route=route,
                        query=q,
                        city=city,
                        diet="veg",
                        excluded=tags,
                        budget=cap,
                        backend=backend,
                        ids=ids,
                        families=families,
                        ms=ms,
                    )
                )
                print(route, q, backend, families, ms, flush=True)
    for auto, cpu in zip(rows[:2], rows[2:4], strict=True):
        assert auto["ids"] == cpu["ids"], (auto, cpu)
    report = dict(
        origin=args.base or "local CPU with simulated GPU timeout",
        model_revision=REVISION,
        passed=len(rows),
        results=rows,
    )
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf8"
    )


if __name__ == "__main__":
    main()
