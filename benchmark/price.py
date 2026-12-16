"""Price the six reference requests from the public catalog without a key or a paid call."""
import argparse
import json
import re
from decimal import Decimal, ROUND_CEILING
from pathlib import Path
from urllib.request import Request, urlopen


def quote(requests, price):
    total = 0
    for request in requests:
        raw = sum(Decimal(str(price[key])) * request[key] for key in ("input", "output"))
        total += int(raw.to_integral_value(rounding=ROUND_CEILING))
    return Decimal(total) / 1_000_000


def rows(tasks, models, slug):
    calls = [call for task in tasks for call in task["requests"]]
    for name in ("low-cost", "balanced", "stable", "official"):
        entry = models.get(f"{slug}:{name}")
        if not entry:
            continue
        if any(r["input"] + r["output"] > entry["limit"]["context"] or
               r["output"] > entry["limit"]["output"] for r in calls):
            continue
        yield (name, *(quote(t["requests"], entry["cost"]) for t in tasks), quote(calls, entry["cost"]))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("slug", nargs="?", default="gpt-6.3-astra")
    parser.add_argument("--results", type=Path, default=Path(__file__).with_name("results.json"))
    args = parser.parse_args()
    if not re.fullmatch(r"[a-z0-9][a-z0-9.-]{0,95}", args.slug):
        parser.error("Use a single model slug")
    tasks = json.loads(args.results.read_text())
    source = "https://infer.flow7.org/downloads/opencode.json"
    with urlopen(Request(source, headers={"User-Agent":"InferReplay/1.0"}), timeout=20) as response:
        at = response.headers["X-Infer-Catalog-At"]
        models = json.load(response)["providers"]["infer"]["models"]
    prices = list(rows(tasks, models, args.slug))
    if not prices or not at:
        parser.error("No current compatible route")
    print(f"{args.slug} at {at} (estimated USD)")
    print("Route", *(t["task"] for t in tasks), "Total", sep="\t")
    for route, *costs in prices:
        print(route, *(f"{cost:.6f}" for cost in costs), sep="\t")
