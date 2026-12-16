"""Check Astra routes with identical coding tasks. Default mode only reads public prices."""
import argparse
import json
import os
import re
import secrets
import sys
import time
from datetime import datetime, timezone
from decimal import Decimal, ROUND_CEILING
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

ORIGIN = "https://infer.flow7.org"
SLUG = "gpt-6.3-astra"
ROUTES = ("low-cost", "balanced", "stable", "official")
MAX_OUTPUT = 512
BUDGET = Decimal("0.25")
PROMPT = """Find a failing test for each buggy Python function below. Reply only with one
JSON object with three keys. Give small integers, no code or explanation.
1. "pages": [n,size,expected] with 1<=n<=100, 2<=size<=20.
Bug: pages(n,size) returns n//size+1. Expect the fewest pages holding n items.
2. "unique": [items,expected] with items an array of 3-8 digits (0..9),
including a duplicate. Bug: unique(items) returns sorted(set(items)).
Expect distinct values in first appearance order as an array.
3. "overlap": [a,b,c,d,expected] for nonempty half-open [a,b) and [c,d),
0<=a<b<=20, 0<=c<d<=20. Bug: overlap returns a<=d and c<=b.
Expect a JSON boolean for whether the intervals intersect.
Each expected result must be correct AND different from the buggy result."""
# Grade only data. No generated expression, command or program is executed.


def integer(x, low, high):
    return type(x) is int and low <= x <= high


def pages(row):
    n, size, expected = row
    return (integer(n, 1, 100) and integer(size, 2, 20) and integer(expected, 1, 100)
            and expected == (n + size - 1) // size and expected != n // size + 1)


def unique(row):
    items, expected = row
    return (type(items) is list and type(expected) is list and 3 <= len(items) <= 8
            and all(integer(i, 0, 9) for i in items + expected)
            and len(set(items)) < len(items) and expected == list(dict.fromkeys(items))
            and expected != sorted(set(items)))


def overlap(row):
    a, b, c, d, expected = row
    return (all(integer(i, 0, 20) for i in [a, b, c, d]) and a < b and c < d
            and expected is (max(a, c) < min(b, d)) and expected != (a <= d and c <= b))


def score(text):
    checks = {"pages": pages, "unique": unique, "overlap": overlap}
    result = dict.fromkeys(checks, False)
    try:
        answers = json.loads(text)
    except (ValueError, TypeError, RecursionError):
        return result
    if not isinstance(answers, dict) or set(answers) != set(checks):
        return result
    for name, check in checks.items():
        try:
            row = answers[name]
            result[name] = type(row) is list and check(row)
        except (ValueError, TypeError):
            pass
    return result


def body(route):
    return {"model": f"infer/{SLUG}:{route}", "input": PROMPT, "stream": False,
            "max_output_tokens": MAX_OUTPUT}


def encoded(data):
    return json.dumps(data, separators=(",", ":")).encode()


def require(condition):
    if not condition:
        raise ValueError("Check failed")


def money(value):
    require(type(value) in (int, float, Decimal))
    number = Decimal(str(value))
    require(number.is_finite() and 0 <= number <= 10000)
    return number


def preflight(catalog):
    stamp = datetime.fromisoformat(catalog["updated_at"].replace("Z", "+00:00"))
    require(-60 <= (datetime.now(timezone.utc) - stamp).total_seconds() <= 3600)
    require(catalog["environment"] == "live" and catalog["live_available"] is True
            and catalog["simulated"] is False and catalog["currency"] == "USD"
            and catalog["unit"] == "per_million_tokens")
    model, = [m for m in catalog["models"] if m["slug"] == SLUG]
    require(model["kind"] == "exact")
    checks = {}
    for route in ROUTES:
        payload = body(route)
        offer = model["tiers"][route]
        runtime = offer["runtime"]
        require(offer["available"] is True and offer["selector"] == payload["model"]
                and offer["tier"] == route and not offer["generation"]
                and runtime["responses_api"] is True and runtime["status"] == "operational"
                and money(offer["request_usd"]) == 0
                and re.fullmatch(r"pv_[0-9a-f]{24}", offer["price_version"]))
        # Plan for the serialized text body plus a generous wrapper allowance.
        # Only the key's server-side limits enforce a hard spending cap.
        tokens = len(encoded(payload)) + 9_000
        context = runtime.get("max_context_tokens")
        output = runtime.get("max_output_tokens")
        if context is None:
            context = model["runtime"]["max_context_tokens"]
        if output is None:
            output = model["runtime"]["max_output_tokens"]
        require(tokens + MAX_OUTPUT <= context and MAX_OUTPUT <= output)
        rates = [money(offer[k + "_per_million_usd"]) for k in
                 ("input", "cached_input", "cache_write", "output")]
        require(rates[0] > 0 and rates[-1] > 0)
        cost = (tokens * max(rates[:3]) + MAX_OUTPUT * rates[-1]) / 1_000_000
        checks[route] = (offer["price_version"], cost.quantize(Decimal(".000001"), rounding=ROUND_CEILING))
    require(sum(c for _, c in checks.values()) <= BUDGET)
    return checks


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def request(path, key=None, payload=None):
    headers = {"Accept": "application/json", "User-Agent": "Infer-Coding-Comparison/1"}
    if key:
        headers["Authorization"] = "Bearer " + key
    if payload:
        headers.update({"Content-Type": "application/json", "Idempotency-Key": secrets.token_hex(20)})
    req = Request(ORIGIN + path, data=encoded(payload) if payload else None, headers=headers)
    with build_opener(ProxyHandler({}), NoRedirect()).open(req, timeout=90) as response:
        require(response.status == 200 and response.url == ORIGIN + path)
        return json.loads(response.read(5_000_000), parse_float=Decimal)


def compare(checks, key):
    spent = Decimal(0)
    seen = set()
    for route in ROUTES:
        version, allowance = checks[route]
        require(spent + allowance <= BUDGET)
        payload = body(route)
        start = time.monotonic()
        answer = request("/v1/responses", key, payload)
        elapsed = round(1000 * (time.monotonic() - start))
        relay = answer["relay"]
        rid = relay["receipt_id"]
        require(re.fullmatch(r"rcpt_[0-9a-f]{24}", rid) and rid not in seen)
        seen.add(rid)
        require(answer["model"] == payload["model"] and relay["environment"] == "live"
                and relay["tier"] == route and relay["price_version"] == version)
        receipt = request("/v1/usage/receipts/" + rid, key)
        charge = money(receipt["customer_cost_usd"])
        require(receipt["object"] == "usage.receipt" and receipt["id"] == rid
                and receipt["request_id"] == answer["id"]
                and receipt["tier"] == route and receipt["price_version"] == version
                and receipt["requested_model"] == payload["model"]
                and charge == money(relay["customer_cost_usd"]) and 0 < charge <= allowance)
        counts = {k: receipt["usage"][k] for k in ("input_tokens", "output_tokens")}
        require(all(integer(n, 0, 1_000_000) and answer["usage"][k] == n for k, n in counts.items()))
        require(counts["output_tokens"] <= MAX_OUTPUT and answer["status"] in ("completed", "incomplete"))
        spent += charge
        grades = score(answer.get("output_text") if answer["status"] == "completed" else "")
        yield {"route": route, "completed": answer["status"] == "completed", "correct": grades,
               "passed": sum(grades.values()), "round_trip_ms": elapsed, **counts,
               "usd": str(charge), "total_usd": str(spent), "receipt_checked": True}


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--paid", action="store_true", help="Spend wallet credit on four requests")
    parser.add_argument("--confirm-key-cap", action="store_true", help="Confirm a dedicated key capped at $0.25 or less")
    args = parser.parse_args()
    if args.paid != args.confirm_key_cap:
        print("Paid mode requires both flags and a dedicated capped key.", file=sys.stderr)
        return 2
    try:
        plans = preflight(request("/api/public/catalog"))
    except Exception:
        print("Price, availability or budget check failed. No paid requests sent.", file=sys.stderr)
        return 1
    if not args.paid:
        print(json.dumps({"mode": "preview", "model": SLUG, "routes": list(plans),
                          "planned_usd": str(sum(c for _, c in plans.values())), "paid_calls": 0}))
        return 0
    key = os.getenv("INFER_API_KEY", "").strip()
    if not key:
        print("Missing INFER_API_KEY. No paid requests sent.", file=sys.stderr)
        return 2
    try:
        for row in compare(plans, key):
            print(json.dumps(row), flush=True)
    except Exception:
        print("Stopped. Check wallet receipts before another run. No automatic retry.", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
