# Qwen Report

Compare local Ollama models on the same six tasks. Inspect the exact response behind every pass or failure, then compare generation speed and end-to-end latency. Runs stay in a local SQLite database.

## Quick start

Use Python 3.10+ and a running [Ollama](https://ollama.com/) installation with at least one local chat model that supports disabling thinking. No pip packages or frontend build step are required.

```sh
git clone https://github.com/endfr1/qwen-report.git
cd qwen-report
ollama list
python app.py
```

On Windows you can also double-click **Start.cmd**. Open http://127.0.0.1:8765 if the browser does not open automatically. Use `python app.py --no-browser --port 8766` for an alternate port. Run one server per database.

1. Select **New benchmark**, choose up to four installed models, then set repetitions, context size and output limit.
2. Start the benchmark. Each repeat runs arithmetic, extraction, sorting, logic, code tracing and aggregation in sequence for each model. Stop after any task to keep a partial session.
3. Hover over a bar for its median throughput. Filter the results table by model and use **Inspect** to compare a response with the reference answer.
4. Reopen a session from **Run history** or export a JSON snapshot including prompts and responses. The dashboard shows the latest 100 sessions.

## What the numbers mean

| Metric | Calculation |
| --- | --- |
| Throughput | Median of individual generation rates, derived from Ollama token counts and evaluation durations. Missing timings are excluded. |
| Response time | Median elapsed time for a complete HTTP request, including loading and prompt processing. |
| Pass rate | Fraction of responses matching the expected JSON after parsing and sorting object keys. Array order matters. Extra prose and truncated responses fail. |
| Generated tokens | Sum of output token counts reported by Ollama. |

The runner requests seed 42, temperature 0 and thinking off. The six short prompts measure a narrow combination of task correctness and formatting. Repeats help assess timing variation but do not expand the test set. Model loading, caching, background workloads and run order affect results. Compare on one machine under similar conditions.

## Implementation

- `app.py` serves a loopback-only dashboard, calls the local Ollama API on port 11434, checks responses without executing generated code and saves progress after each task.
- `app.js`, `style.css` and `index.html` provide the responsive interface and SVG charts. No third-party scripts or external assets.
- `python -m unittest` runs the offline test suite. No models required.
- `python report.py demo` runs the separate CLI for legacy [Qwen Draft](https://github.com/endfr1/qwen) JSON logs. Replace demo with the path to the results directory. This CLI groups logs by model, task, context and thinking mode. Its sample is synthetic.

## Local data

The server writes `runs.sqlite` next to the source files. Raw answers appear in history and exports, so inspect exports before sharing. The app does not download models. It expects trusted local use and should not be exposed to the internet.
