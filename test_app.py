import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import app


class BenchmarkTests(unittest.TestCase):
    def test_all_reference_answers(self):
        for name, (_, answer) in app.TASKS.items():
            self.assertTrue(app.check(name, json.dumps(answer)))
            self.assertFalse(app.check(name, "invalid"))
            self.assertFalse(app.check(name, "true"))

    def test_object_order_and_array_order(self):
        self.assertTrue(app.check("Extraction", '{"year":2027,"city":"Hong Kong"}'))
        self.assertFalse(app.check("Sorting", '[2,3,8,14,21]'))

    def test_measurement(self):
        result = dict(message={"content":"442"}, eval_count=8,
                      eval_duration=500000000, done_reason="stop")
        with patch.object(app, "ollama", return_value=result):
            row = app.measure("local", "Arithmetic", 4096, 128, 1)
            self.assertEqual(row["tokens_per_second"], 16)
            self.assertTrue(row["passed"])
            result.update(done_reason="length", eval_duration=0)
            row = app.measure("local", "Arithmetic", 4096, 128, 1)
            self.assertFalse(row["passed"])
            self.assertIsNone(row["tokens_per_second"])

    def test_persistence(self):
        with tempfile.TemporaryDirectory() as temp, patch.object(app, "DB", Path(temp)/"test.db"):
            app.history(dict(id="a", status="Running"))
            app.history(dict(id="a", status="Complete"))
            self.assertEqual(app.history(), [dict(id="a", status="Complete")])

    def test_reject_uninstalled_and_invalid_models(self):
        with patch.object(app, "models", return_value=["local"]):
            for models in ([], ["missing"], ["local","local"]):
                with self.assertRaises(ValueError):
                    app.start(dict(models=models, context=4096, limit=128, repeats=1))

    def test_failure_preserves_partial_run(self):
        config = dict(models=["local"], context=4096, limit=128, repeats=1)
        with tempfile.TemporaryDirectory() as temp, patch.object(app, "DB", Path(temp)/"test.db"), \
                patch.object(app, "measure", side_effect=[{"passed":True}, ValueError("offline")]):
            app.lock.acquire()
            app.run(config)
            run = app.history()[0]
            self.assertEqual(len(run["rows"]), 1)
            self.assertEqual(run["status"], "Failed")
            self.assertFalse(app.lock.locked())
