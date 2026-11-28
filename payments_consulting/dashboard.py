"""Local dashboard for the synthetic payments demo."""

import argparse
import json
import logging
from html import escape
from pathlib import Path
from queue import Queue
from socketserver import ThreadingMixIn
from threading import Thread
from urllib.parse import parse_qs
from wsgiref.simple_server import WSGIServer, make_server

from .diagnosis import diagnose
from .playbook import retrieve


DATA = Path(__file__).resolve().parents[1] / "data"
DEFAULT_QUESTION = "How should we investigate the e-commerce approval rate decline?"
MARKETS = {"UAE": "United Arab Emirates", "KSA": "Saudi Arabia"}
SCRIPT = Path(__file__).with_name("dashboard.js")


class DashboardServer(ThreadingMixIn, WSGIServer):
    daemon_threads = True


def render(market: str, question: str) -> str:
    diagnosis = diagnose(DATA / "payments.csv", market=market)
    playbook = retrieve(question, market, DATA / "playbooks")
    options = "".join(
        f'<option value="{code}"{" selected" if code == market else ""}>{name}</option>'
        for code, name in MARKETS.items()
    )
    rows = "".join(
        f"<tr><th scope='row'>{escape(item['segment'])}</th>"
        f"<td>{item['rate_effect_pp']:+.2f}</td><td>{item['mix_effect_pp']:+.2f}</td>"
        f"<td>{item['contribution_pp']:+.2f}</td></tr>"
        for item in diagnosis["findings"]
    )
    actions = "".join(
        f"<li>{escape(item['action'])} <a href='#{escape(item['source_id'])}'>"
        f"{escape(item['source_id'])}</a></li>"
        for item in playbook["actions"]
    )
    sources = "".join(
        f"<details id='{escape(item['id'])}' open><summary>{escape(item['title'])}"
        f" · {escape(item['market'])}</summary><p>{escape(item['excerpt'])}</p></details>"
        for item in playbook["sources"]
    )
    gaps = "".join(f"<p class='gap'>{escape(gap)}</p>" for gap in playbook["gaps"])
    return f"""<!doctype html>
<html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Payments Consulting Agents</title>
<style>
:root {{ color-scheme: light; font: 16px/1.5 system-ui; color: #172843; background: #f1f5fa }}
body {{ margin: 0 }} main {{ max-width: 1000px; margin: auto; padding: 36px 20px }}
h1 {{ font-size: clamp(2rem,5vw,3rem); margin: 0 }} h2 {{ margin-top: 0 }}
section, form {{ background: white; border: 1px solid #d2ddea; border-radius: 14px; padding: 20px; margin: 18px 0 }}
form {{ display: flex; flex-wrap: wrap; align-items: end; gap: 12px }} label {{ display: grid; gap: 4px }}
.question {{ flex: 1 1 280px }} input, select, button {{ font: inherit; padding: 8px; border-radius: 6px; border: 1px solid #879ab3 }}
button {{ background: #174a88; color: white; padding-inline: 18px; cursor: pointer }}
button[data-mode="agent"] {{ background: #246553 }}
pre {{ white-space: pre-wrap; overflow-wrap: anywhere; background: #f1f5fa; padding: 12px }}
[hidden] {{ display: none }}
.table {{ overflow-x: auto }} table {{ border-collapse: collapse; width: 100% }}
td, th {{ text-align: left; border-bottom: 1px solid #dce4ed; padding: 9px }}
li, details {{ margin-bottom: 10px }} a {{ color: #134f8f }} .gap {{ color: #824205 }}
</style>
<main><h1>Payments Consulting Agents</h1><p>Synthetic issuer data and training playbooks</p>
<form method="get"><label>Market<select name="market">{options}</select></label>
<label class="question">Consulting question<input name="question" maxlength="300" value="{escape(question)}" required></label>
<button data-mode="baseline">Run baseline</button><button data-mode="agent">Run with model</button></form>
<section id="run" hidden><h2>Execution</h2><p id="status" role="status"></p><div id="trace"></div></section>
<section id="brief" hidden><h2>Client brief</h2><div id="claims"></div></section>
<div id="baseline">
<section><h2>Approval rate diagnosis</h2><p>{escape(diagnosis['summary'])}</p>
<div class="table"><table><thead><tr><th scope="col">Segment</th><th scope="col">Rate effect (pp)</th>
<th scope="col">Mix effect (pp)</th><th scope="col">Contribution (pp)</th></tr></thead>
<tbody>{rows}</tbody></table></div><p>Data source · {escape(diagnosis['source'])}</p></section>
<section><h2>Recommended investigation</h2>{gaps}
{('<ul>' + actions + '</ul>') if actions else '<p>No playbook actions available.</p>'}
{sources}</section></div></main><script src="/dashboard.js" defer></script></html>"""


def run_events(market: str, question: str, mode: str, *, retriever=None):
    from .brief import build_brief, verify_brief

    messages: Queue = Queue()

    def work():
        try:
            if mode == "agent":
                from .adapters import planner_from_env
                from .agent import run_agent

                result = run_agent(
                    question, market, DATA, planner_from_env(),
                    retriever=retriever,
                    on_event=lambda event: messages.put({"kind": "trace", "value": event}),
                )
                diagnosis, playbook = result["diagnosis"], result["playbook"]
            else:
                diagnosis = diagnose(DATA / "payments.csv", market=market)
                playbook = retrieve(question, market, DATA / "playbooks")
            brief = build_brief(diagnosis, playbook)
            if verify_brief(brief, diagnosis, playbook):
                raise ValueError("Brief evidence verification failed.")
            messages.put({"kind": "result", "value": brief})
        except Exception:
            logging.exception("Dashboard run failed")
            messages.put({"kind": "error", "value": "The run could not finish. Check the model configuration or try the baseline."})
        finally:
            messages.put(None)

    Thread(target=work, daemon=True).start()
    for message in iter(messages.get, None):
        yield (json.dumps(message, ensure_ascii=False) + "\n").encode("utf-8")


def application(environ, start_response, *, retriever=None):
    path = environ["PATH_INFO"]
    if path == "/dashboard.js":
        start_response("200 OK", [("Content-Type", "text/javascript; charset=utf-8")])
        return [SCRIPT.read_bytes()]
    if path not in {"/", "/run"}:
        start_response("404 Not Found", [("Content-Type", "text/plain; charset=utf-8")])
        return [b"Not found"]
    params = parse_qs(environ["QUERY_STRING"])
    market = params.get("market", ["UAE"])[0]
    question = params.get("question", [DEFAULT_QUESTION])[0][:300].strip() or DEFAULT_QUESTION
    market = market if market in MARKETS else "UAE"
    if path == "/run":
        mode = params.get("mode", ["baseline"])[0]
        start_response("200 OK", [("Content-Type", "application/x-ndjson"), ("Cache-Control", "no-store")])
        return run_events(market, question, mode, retriever=retriever)
    page = render(market, question)
    start_response("200 OK", [("Content-Type", "text/html; charset=utf-8")])
    return [page.encode("utf-8")]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=0)
    args = parser.parse_args()
    with make_server("127.0.0.1", args.port, application, server_class=DashboardServer) as server:
        print(f"Open http://127.0.0.1:{server.server_port}", flush=True)
        server.serve_forever()
