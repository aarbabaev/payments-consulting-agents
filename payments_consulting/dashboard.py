"""Local, dependency-free dashboard for the synthetic payments demo."""

from html import escape
from pathlib import Path
from urllib.parse import parse_qs
from wsgiref.simple_server import make_server

from .diagnosis import diagnose
from .playbook import retrieve


DATA = Path(__file__).resolve().parents[1] / "data"
DEFAULT_QUESTION = "How should we investigate the e-commerce approval rate decline?"
MARKETS = {"UAE": "United Arab Emirates", "KSA": "Saudi Arabia"}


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
.table {{ overflow-x: auto }} table {{ border-collapse: collapse; width: 100% }}
td, th {{ text-align: left; border-bottom: 1px solid #dce4ed; padding: 9px }}
li, details {{ margin-bottom: 10px }} a {{ color: #134f8f }} .gap {{ color: #824205 }}
</style>
<main><h1>Payments Consulting Agents</h1><p>Synthetic issuer data and training playbooks</p>
<form method="get"><label>Market<select name="market">{options}</select></label>
<label class="question">Consulting question<input name="question" maxlength="300" value="{escape(question)}" required></label>
<button>Run analysis</button></form>
<section><h2>Approval rate diagnosis</h2><p>{escape(diagnosis['summary'])}</p>
<div class="table"><table><thead><tr><th scope="col">Segment</th><th scope="col">Rate effect (pp)</th>
<th scope="col">Mix effect (pp)</th><th scope="col">Contribution (pp)</th></tr></thead>
<tbody>{rows}</tbody></table></div><p>Data source · {escape(diagnosis['source'])}</p></section>
<section><h2>Recommended investigation</h2>{gaps}
{('<ul>' + actions + '</ul>') if actions else '<p>No playbook actions available.</p>'}
{sources}</section></main></html>"""


def application(environ, start_response):
    if environ["PATH_INFO"] != "/":
        start_response("404 Not Found", [("Content-Type", "text/plain; charset=utf-8")])
        return [b"Not found"]
    params = parse_qs(environ["QUERY_STRING"])
    market = params.get("market", ["UAE"])[0]
    question = params.get("question", [DEFAULT_QUESTION])[0][:300].strip() or DEFAULT_QUESTION
    page = render(market if market in MARKETS else "UAE", question)
    start_response("200 OK", [("Content-Type", "text/html; charset=utf-8")])
    return [page.encode("utf-8")]


if __name__ == "__main__":
    with make_server("127.0.0.1", 8080, application) as server:
        print("Open http://127.0.0.1:8080", flush=True)
        server.serve_forever()
