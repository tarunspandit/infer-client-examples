"""Offline catalog and client configuration checks."""

import io
import json
import unittest
from contextlib import redirect_stdout
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

import discover

ROOT = Path(__file__).parent
SLUG = "gpt-6.3-astra"
SELECTOR = "infer/gpt-6.3-astra:low-cost"


class DiscoveryTest(unittest.TestCase):
    def setUp(self):
        header = {
            "environment": "live",
            "simulated": False,
            "updated_at": datetime.now(timezone.utc).isoformat(),
        }
        self.tier = {
            "selector": SELECTOR,
            "available": True,
            "input_per_million_usd": 0.95,
            "cached_input_per_million_usd": 0.05,
            "cache_write_per_million_usd": 1.18,
            "output_per_million_usd": 3.54,
            "request_usd": 0,
            "generation": None,
            "runtime": {
                "status": "operational",
                "streaming": True,
                "tools": True,
                "responses_api": True,
                "max_context_tokens": None,
            },
        }
        self.model = {
            "slug": SLUG,
            "kind": "exact",
            "tiers": {"low-cost": self.tier},
            "runtime": {"max_context_tokens": 271999, "max_output_tokens": 128000},
        }
        self.catalog = dict(
            **header, currency="USD", unit="per_million_tokens", live_available=True, models=[self.model]
        )
        self.status = dict(**header, services=[{"service": SLUG, "status": "operational"}])

    def routes(self):
        return discover.discover(self.catalog, self.status)

    def test_public_reads_only(self):
        fixtures = [io.BytesIO(json.dumps(obj).encode()) for obj in (self.catalog, self.status)]
        with (
            patch.dict("os.environ", {"INFER_API_KEY": "unused"}),
            patch("sys.argv", ["discover.py", "--format", "json"]),
            patch("discover.urlopen", side_effect=fixtures) as send,
            redirect_stdout(io.StringIO()) as output,
        ):
            discover.main()
        self.assertEqual(json.loads(output.getvalue())["models"][SLUG]["selector"], SELECTOR)
        self.assertNotIn("unused", output.getvalue())
        self.assertEqual(send.call_count, 2)
        for call, endpoint in zip(send.call_args_list, ("catalog", "status")):
            request = call.args[0]
            self.assertEqual(request.full_url, "https://infer.flow7.org/api/public/" + endpoint)
            self.assertEqual(request.get_method(), "GET")
            self.assertFalse(request.has_header("Authorization"))
            self.assertIn("InferClientExamples/", request.get_header("User-agent"))

    def test_unavailable_route_has_no_substitute(self):
        self.model["tiers"]["official"] = self.tier.copy()
        self.tier["available"] = False
        with self.assertRaises(ValueError):
            self.routes()

    def test_invalid_feed(self):
        for field, invalid in (
            ("currency", "EUR"),
            ("unit", "tokens"),
            ("simulated", True),
            ("live_available", False),
            ("updated_at", "2001-01-01T00:00:00Z"),
        ):
            with (
                self.subTest(field=field),
                patch.dict(self.catalog, {field: invalid}),
                self.assertRaises(ValueError),
            ):
                self.routes()
        self.status["services"][0]["status"] = "down"
        with self.assertRaises(ValueError):
            self.routes()

    def test_invalid_route(self):
        for field, invalid in (
            ("selector", "infer/x:official"),
            ("input_per_million_usd", True),
            ("output_per_million_usd", float("nan")),
            ("request_usd", 2),
            ("generation", {"unit": "image"}),
        ):
            with (
                self.subTest(field=field),
                patch.dict(self.tier, {field: invalid}),
                self.assertRaises(ValueError),
            ):
                self.routes()
        for flag in ("tools", "streaming", "responses_api"):
            with patch.dict(self.tier["runtime"], {flag: False}), self.assertRaises(ValueError):
                self.routes()
        self.catalog["models"].append(self.model)
        with self.assertRaises(ValueError):
            self.routes()

    def test_new_slug_is_discovered_without_editing_the_script(self):
        self.model["slug"] = "future-text"
        self.tier["selector"] = "infer/future-text:low-cost"
        self.status["services"][0]["service"] = "future-text"
        routes = self.routes()
        for client in ("opencode", "opencode1", "llm", "zed"):
            result = discover.config("future-text", routes["future-text"], client)
            self.assertIn("infer/future-text:low-cost", str(result))

    def test_price_guard(self):
        for field, value in (("cached_input_per_million_usd", None), ("cache_write_per_million_usd", -1)):
            with patch.dict(self.tier, {field: value}), self.assertRaises(ValueError):
                self.routes()
        self.tier["cache_write_per_million_usd"] = 0
        self.assertEqual(self.routes()[SLUG]["cost"]["cache"]["write"], 0.95)

    def test_known_context_required_for_zed(self):
        self.tier["runtime"]["max_context_tokens"] = 8192
        self.assertEqual(self.routes()[SLUG]["max_context_tokens"], 8192)
        self.tier["runtime"]["max_context_tokens"] = None
        self.model["runtime"]["max_context_tokens"] = None
        with self.assertRaises(ValueError):
            discover.config(SLUG, self.routes()[SLUG], "zed")

    def test_examples_match_generator(self):
        route = self.routes()[SLUG]
        for client, path in (("opencode", "opencode-2/opencode.json"), ("zed", "zed/settings.json")):
            self.assertEqual(discover.config(SLUG, route, client), json.loads((ROOT / path).read_text()))
        self.assertEqual(
            discover.config(SLUG, route, "llm") + "\n",
            (ROOT / "llm/extra-openai-models.yaml").read_text(),
        )
        legacy = discover.config(SLUG, route, "opencode1")
        self.assertEqual(legacy["provider"]["infer"]["models"]["gpt-6.3-astra:low-cost"]["id"], SELECTOR)


if __name__ == "__main__":
    unittest.main()
