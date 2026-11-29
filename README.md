# Payments Consulting Agents

A Python portfolio demo for diagnosing payment approval declines and building an evidence-backed consulting brief. The issuer aggregates and training playbooks are synthetic.

## Start locally

From the repository root, use Python 3.11 or later to create a virtual environment and start the dashboard. On PowerShell:

```powershell
python -m venv .venv
& .\.venv\Scripts\python.exe -m pip install -r requirements.txt
& .\.venv\Scripts\python.exe -m payments_consulting.dashboard
```

On macOS or Linux, use `.venv/bin/python` for the last two commands. Open the loopback URL printed in the terminal. Pass `--port 8765` to request a fixed port.

**Run baseline** works without an LLM or external services. **Run with model** uses an Ollama server and the locally available `qwen3:14b` by default. Set `OLLAMA_MODEL` to use another installed model. The first local model call may take longer while the weights load.

## What the demo shows

- The synthetic dataset covers January through December 2026. It contains four payment segments for each of six fictional issuers across the UAE and Saudi Arabia. Select an issuer or aggregate the market, and optionally select the comparison month. The service compares that month with the preceding available month and shows the monthly history through the selected month.
- LangGraph gives the planner a limited set of tools for parameterized SQLite slice analysis and market-aware playbook retrieval. The model reads retrieved excerpts and can make one follow-up search with a revised query. Tool calls and results appear live in the dashboard.
- The model synthesizes a qualitative answer from calculation records and source excerpts. Python checks its format and citation IDs. The factual brief independently preserves the exact figures, hypotheses, and evidence gaps.
- Both markets show a 1.5 percentage-point drop. UAE shows a within-segment decline. Saudi Arabia shows a shift in traffic mix and a gap in local playbook coverage.

To try the full flow, run the default UAE case with the model, expand the SQL and retrieval events, then open a citation in the brief. Switch to Saudi Arabia to see how the diagnosis and source coverage change.

See the [evaluation](docs/evaluation.md) and [Azure interfaces](docs/azure.md).

## Checks

```sh
python -m unittest discover -s tests -v
python -m payments_consulting.evaluation
python -m payments_consulting.evaluation --live
```

The last command requires the configured model. The other checks use local data and a scripted planner.
