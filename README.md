# Qwen Report 2.1

Which local model handles your tasks best? Run 18 tests in Ollama or LM Studio. Check each answer against its expected result, then compare generation speed and total waiting time. Qwen Report stores run history locally in SQLite.

![Preview of Qwen Report · Local benchmarks](preview.png)

## Quick start

Use Python 3.10+ and a local chat model in [Ollama](https://ollama.com/) or [LM Studio](https://lmstudio.ai/). Start Ollama on port 11434 or enable the LM Studio server on 127.0.0.1 port 1234. The latter must support /api/v0/models and /api/v0/chat/completions without an API key. Load a model first if just-in-time loading is off. No pip packages or frontend build step are required.

```sh
git clone https://github.com/endfr1/qwen-report.git
cd qwen-report
python app.py
```

On Windows you can also double-click **Start.cmd**. Open http://127.0.0.1:8765 if the browser does not open automatically. Use `python app.py --no-browser --port 8766` for an alternate port. Run one server per database.

1. On the first run, click **General**, **Math** or **Programming** to start with that suite. You can also select **New benchmark**, choose up to four installed models, then set repetitions, context size and output limit.
2. Start the benchmark. Each repeat runs six tasks. General covers structured output, logic and extraction. Math covers arithmetic, fractions, counting and equations. Programming covers Python and SQL reasoning without executing generated code. Stop after any task to keep a partial session.
3. Hover over a bar for its median throughput. Filter the results table by model and use **Inspect** to compare a response with the reference answer.
4. Reopen a session from **Run history** or export a JSON snapshot including prompts and responses. The dashboard shows the latest 100 sessions. Select **Share report** for a standalone summary with charts, model names, settings and sampled system peaks. It omits raw answers and prompts. Use the browser print dialog for PDF.

## Comparing model sizes

Use **Select 4B + 9B + 27B** to match installed model identifiers by size. Check the model list before starting. Missing sizes are reported rather than downloaded. For a mixed run, Ollama models are released before the LM Studio stage. LM Studio controls its own context, model retention and GPU offload. Set these in LM Studio before running and use a single repeat on memory-constrained machines.

The live panel samples system CPU and RAM on Windows and Linux and NVIDIA GPU 0 utilization and VRAM through nvidia-smi. Missing sensors show N/A. Peaks are sampled about once per second and may miss short bursts. They include other processes. The theme toggle saves the preference in local browser storage.

## What the numbers mean

| Metric | Calculation |
| --- | --- |
| Throughput | Median of individual generation rates, derived from Ollama token counts and evaluation durations. Missing timings are excluded. |
| Response time | Median elapsed time for a complete HTTP request, including loading and prompt processing. |
| Pass rate | Fraction of responses matching the expected JSON after parsing and sorting object keys. Array order matters. Extra prose and truncated responses fail. |
| Generated tokens | Sum of output token counts reported by Ollama. |

The runner requests seed 42, temperature 0 and disabled reasoning. Backend support varies. LM Studio supplies its own token rate when available. The short prompts measure a narrow combination of task correctness and formatting. Repeats help assess timing variation but do not expand the test set. Model loading, caching, background workloads and run order affect results. Compare on one machine under similar conditions.

## Implementation

- `app.py` serves a loopback-only dashboard, calls the local inference APIs, checks responses without executing generated code and saves progress after each task.
- `app.js`, `v2.js`, `style.css` and `index.html` provide the responsive interface and SVG charts. No third-party scripts or external assets.
- `python -m unittest` runs the offline test suite. No models required.
- `python report.py demo` runs the separate CLI for legacy [Qwen Draft](https://github.com/endfr1/qwen) JSON logs. Replace demo with the path to the results directory. This CLI groups logs by model, task, context and thinking mode. Its sample is synthetic.

## Local data

The server writes `runs.sqlite` next to the source files. Raw answers appear in history and exports, so inspect exports before sharing. The app does not download models. Use local models and keep both inference servers bound to loopback. It expects trusted local use and should not be exposed to the internet.
