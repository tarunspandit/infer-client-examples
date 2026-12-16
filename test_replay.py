import json
import unittest
from pathlib import Path
from benchmark.price import quote, rows


class Pricing(unittest.TestCase):
    def test_per_request_ceiling(self):
        self.assertEqual(str(quote([{"input":1,"output":0}]*2, {"input":0.05,"output":1})), "0.000002")

    def test_published_replay(self):
        folder = Path(__file__).parent
        models = json.loads((folder/"opencode-2/opencode.json").read_text())["providers"]["infer"]["models"]
        tasks = json.loads((folder/"benchmark/results.json").read_text())
        prices = list(rows(tasks, models, "gpt-6.3-astra"))
        self.assertEqual(len(prices), 1)
        self.assertEqual(str(prices[0][-1]), "0.029721")
        self.assertEqual(list(rows(tasks, models, "other")), [])
        models["gpt-6.3-astra:low-cost"]["limit"]["context"] = 5
        self.assertEqual(list(rows(tasks, models, "gpt-6.3-astra")), [])
