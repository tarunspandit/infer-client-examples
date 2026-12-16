"""Exercise the comparison offline. Tests never contact a model or read a real key."""
import io
import json
import os
import unittest
from contextlib import redirect_stdout, redirect_stderr
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

from benchmark import compare as c

ANSWER = {"pages": [4, 2, 2], "unique": [[2, 1, 2], [2, 1]], "overlap": [0, 1, 1, 2, False]}
VERSION = "pv_" + "e" * 24


def catalog():
    prices = {r: {"available": True, "selector": c.body(r)["model"], "tier": r, "generation": None,
                  "runtime": {"responses_api": True, "status": "operational",
                              "max_context_tokens": None, "max_output_tokens": None},
                  "price_version": VERSION, "request_usd": 0, "input_per_million_usd": 1,
                  "cached_input_per_million_usd": 0.1, "cache_write_per_million_usd": 1.2,
                  "output_per_million_usd": 4} for r in c.ROUTES}
    return {"models": [{"slug": c.SLUG, "kind": "exact", "tiers": prices,
                        "runtime": {"max_context_tokens": 100000, "max_output_tokens": 10000}}],
            "updated_at": datetime.now(timezone.utc).isoformat(), "unit": "per_million_tokens",
            "currency": "USD", "environment": "live", "live_available": True, "simulated": False}


def stub(change=None):
    state = {}

    def handle(path, key=None, payload=None):
        if path == "/api/public/catalog":
            return catalog()
        if path == "/v1/responses":
            model = payload["model"]
            route = model.split(":")[-1]
            i = c.ROUTES.index(route)
            state.update(object="usage.receipt", id="rcpt_" + str(i) * 24, request_id="resp_" + str(i) * 24,
                         price_version=VERSION, requested_model=model, tier=route,
                         usage={"input_tokens": 230, "output_tokens": 48}, customer_cost_usd=0.000422)
            answer = {"id": state["request_id"], "usage": dict(state["usage"]), "model": model,
                      "status": "completed", "output_text": json.dumps(ANSWER),
                      "relay": {"receipt_id": state["id"], "environment": "live", "tier": route,
                                "price_version": VERSION, "customer_cost_usd": 0.000422}}
            if change:
                change(answer, state)
            return answer
        if path != "/v1/usage/receipts/" + state["id"]:
            raise ValueError("Unexpected path")
        return dict(state)

    return handle


class Comparison(unittest.TestCase):
    def run_cli(self, args, handler, key=""):
        out, err = io.StringIO(), io.StringIO()
        with patch.object(c, "request", side_effect=handler) as calls, \
             patch.dict(os.environ, {"INFER_API_KEY": key}, clear=True), \
             patch("sys.argv", ["compare.py"] + args), redirect_stdout(out), redirect_stderr(err):
            code = c.main()
        return code, calls, out.getvalue(), err.getvalue()

    def test_no_paid_default_even_with_key(self):
        code, calls, out, _ = self.run_cli([], stub(), "offline-fixture")
        calls.assert_called_once_with("/api/public/catalog")
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out)["paid_calls"], 0)

    def test_incomplete_authorization(self):
        for flags in [["--paid"], ["--confirm-key-cap"], ["--paid", "--confirm-key-cap"]]:
            code, calls, _, _ = self.run_cli(flags, stub())
            self.assertNotEqual(code, 0)
            self.assertLessEqual(calls.call_count, 1)

    def test_paid_mode_matches_all_receipts(self):
        code, calls, out, err = self.run_cli(["--paid", "--confirm-key-cap"], stub(), "offline-fixture")
        rows = [json.loads(line) for line in out.splitlines()]
        self.assertEqual(code, 0)
        self.assertEqual(calls.call_count, 9)
        self.assertEqual([r["route"] for r in rows], list(c.ROUTES))
        self.assertTrue(all(r["passed"] == 3 and r["receipt_checked"] for r in rows))
        self.assertEqual(rows[-1]["total_usd"], "0.001688")
        for private in ["offline-fixture", "rcpt_", "resp_", c.PROMPT, json.dumps(ANSWER)]:
            self.assertNotIn(private, out + err)

    def test_incomplete_is_charged_and_scores_zero(self):
        def incomplete(a, _):
            a["status"] = "incomplete"
        code, calls, out, _ = self.run_cli(["--paid", "--confirm-key-cap"], stub(incomplete), "offline-fixture")
        self.assertEqual(code, 0)
        self.assertEqual(calls.call_count, 9)
        rows = [json.loads(line) for line in out.splitlines()]
        self.assertTrue(all(r["passed"] == 0 and not r["completed"] for r in rows))
        self.assertEqual(rows[-1]["total_usd"], "0.001688")

    def test_unverified_stops(self):
        for change in [lambda a, r: a["relay"].pop("receipt_id"),
                       lambda a, r: a["relay"].update(receipt_id="../unexpected"),
                       lambda a, r: a["relay"].update(price_version="other"),
                       lambda a, r: a["relay"].update(environment="test"),
                       lambda a, r: r.update(usage={"input_tokens": 16, "output_tokens": 10}),
                       lambda a, r: r.update(request_id="wrong-request"),
                       lambda a, r: r.update(tier="other"),
                       lambda a, r: r.update(customer_cost_usd=0.2),
                       lambda a, r: r.update(customer_cost_usd=0.0001)]:
            code, calls, out, err = self.run_cli(["--paid", "--confirm-key-cap"], stub(change), "offline-fixture")
            self.assertEqual(code, 1)
            self.assertLessEqual(calls.call_count, 3)
            self.assertEqual(out, "")
            self.assertNotIn("offline-fixture", err)

    def test_preflight_rejects_price_spike_missing_route_bad_limit_and_stale_data(self):
        for update in [lambda j: j["models"][0]["tiers"]["official"].update(input_per_million_usd=1000),
                       lambda j: j["models"][0]["tiers"].pop("balanced"),
                       lambda j: j["models"][0]["tiers"]["low-cost"]["runtime"].update(max_context_tokens=12),
                       lambda j: j.update(simulated=True),
                       lambda j: j.update(updated_at=(datetime.now(timezone.utc) - timedelta(days=2)).isoformat())]:
            data = catalog()
            update(data)
            code, calls, _, _ = self.run_cli(["--paid", "--confirm-key-cap"], lambda _: data, "offline-fixture")
            self.assertEqual(code, 1)
            calls.assert_called_once_with("/api/public/catalog")

    def test_no_guess_or_execution(self):
        self.assertTrue(all(c.score(json.dumps(ANSWER)).values()))
        for x in ["__import__('os')", "{}", "[1]", "null", "too much text", "",
                  json.dumps({"pages": [True, 4, 1], "unique": [[], []], "overlap": [0, 1, 1, 2, 0]}),
                  json.dumps({"pages": [1, 2, 1], "unique": [[1, 2, 1], [1, 2]], "overlap": [0, 2, 1, 2, True]})]:
            self.assertFalse(any(c.score(x).values()))

    def test_timeout_no_retry(self):
        code, calls, out, err = self.run_cli(["--paid", "--confirm-key-cap"],
                                             [catalog(), TimeoutError("offline-fixture")], "offline-fixture")
        self.assertEqual(code, 1)
        self.assertEqual(calls.call_count, 2)
        self.assertEqual(out, "")
        self.assertNotIn("offline-fixture", err)

    def test_redirects_are_blocked(self):
        self.assertIsNone(c.NoRedirect().redirect_request(None, None, 307, "", {}, "https://example.org"))
