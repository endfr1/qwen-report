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

class VersionTwoTests(unittest.TestCase):
    def test_suites(self):
        self.assertEqual(set(app.SUITES), {"General","Math","Programming"})
        self.assertTrue(all(len(tasks)==6 for tasks in app.SUITES.values()))
        self.assertEqual(len(set(sum(app.SUITES.values(), []))), 18)

    def test_lm_studio(self):
        data = {"choices":[{"message":{"content":"15"}, "finish_reason":"stop"}],
                "usage":{"completion_tokens":2}, "stats":{"tokens_per_second":12.3}}
        with patch.object(app, "studio", return_value=data) as call:
            row = app.measure(app.LM+"test", "Equation", 4096, 128, 1)
            self.assertTrue(row["passed"])
            self.assertEqual(row["tokens_per_second"], 12.3)
            self.assertEqual(call.call_args.args[1]["model"],"test")

    def test_missing_ollama(self):
        with patch.object(app,"ollama",side_effect=ConnectionError()), patch.object(
                app,"studio",return_value={"data":[{"id":"chat","type":"llm"},{"id":"emb","type":"embeddings"}]}):
            self.assertEqual(app.models(),[app.LM+"chat"])

    def test_no_gpu(self):
        with patch.object(app.monitor.subprocess,"check_output",side_effect=FileNotFoundError()):
            self.assertIsNone(app.monitor.sample()["gpu"])

