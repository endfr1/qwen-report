"""Summarize Qwen Draft evaluation logs without exposing prompt responses."""
import argparse
import json
from collections import defaultdict
from pathlib import Path
from statistics import median
from math import isfinite


def summarize(records):
    groups = defaultdict(list)
    for run in records:
        key = (run["case"], run["context"], run["think"], run["model"])
        groups[key].append(run)
    for (task, context, think, model), runs in sorted(groups.items()):
        rates = [r.get("tokens_per_second") for r in runs]
        valid = [v for v in rates if type(v) in (float, int) and isfinite(v) and v > 0]
        yield {
            "case": task, "context": context, "think": think, "model": model,
            "runs": len(runs), "timed_runs": len(valid),
            "median_tok_s": median(valid) if valid else None,
            "truncated": sum(r.get("done_reason") == "length" for r in runs),
            "empty": sum(not (r.get("answer") or "").strip() for r in runs),
        }


def load(folder):
    files = sorted(folder.glob("*.json"))
    if not files:
        raise ValueError("Expected JSON files in " + str(folder))
    for path in files:
        run = json.loads(path.read_text(encoding="utf-8-sig"))
        required = {"model", "case", "context", "think", "answer", "done_reason"}
        if not isinstance(run, dict) or not required.issubset(run):
            raise ValueError(f"{path} is not a Qwen Draft report")
        yield run


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path, help="Qwen Draft results directory")
    try:
        print(json.dumps(list(summarize(load(parser.parse_args().folder))), indent=2))
    except (ValueError, OSError) as error:
        parser.error(str(error))
