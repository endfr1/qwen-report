import unittest
from report import summarize


class TestReport(unittest.TestCase):
    def test_comparable_runs(self):
        run = dict(case="draft", context=4096, think=False, model="demo",
                   answer="private content", tokens_per_second=10, done_reason="stop")
        rows = list(summarize([run, dict(run, tokens_per_second=20),
                               dict(run, answer="", tokens_per_second=None, done_reason="length"),
                               dict(run, context=8192), dict(run, think=True)]))
        self.assertEqual(len(rows), 3)
        self.assertEqual(rows[0]["median_tok_s"], 15)
        self.assertEqual(rows[0]["truncated"], 1)
        self.assertEqual(rows[0]["empty"], 1)
        self.assertNotIn("private content", str(rows))

    def test_no_timing(self):
        run = dict(case="game", context=4096, think=False, model="demo", answer="ok")
        self.assertIsNone(next(summarize([run]))["median_tok_s"])
