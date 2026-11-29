"""Compare the local baseline and the agent on the same synthetic fixtures."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from time import perf_counter

from .agent import AgentContext, Planner, ToolDecision, run_agent
from .brief import build_brief, verify_brief
from .diagnosis import diagnose
from .playbook import retrieve


DATA = Path(__file__).resolve().parents[1] / "data"
QUESTION = "How should we investigate the e-commerce approval rate decline?"
EXPECTED_SOURCES = {
    "UAE": {"PB-UAE-001", "PB-GLOBAL-001"},
    "KSA": {"PB-GLOBAL-001"},
}


def scripted_planner(context: AgentContext) -> ToolDecision:
    """Exercise state-dependent tool execution without a model server."""
    events = context["events"]
    breakdowns = [event for event in events if event["tool"] == "segment_breakdown"]
    if not breakdowns:
        return {"tool": "segment_breakdown", "argument": ""}
    if len(breakdowns) == 1:
        rows = breakdowns[0]["result"]["rows"]
        if rows and rows[0]["rate_effect_pp"] < -0.5:
            prefix = rows[0]["segment"].rsplit("-", 1)[0]
            return {"tool": "segment_breakdown", "argument": prefix}
    if not context["playbook"]:
        return {"tool": "search_playbooks", "argument": context["question"]}
    return {"tool": "finish", "argument": ""}


def evaluate_market(market: str, planner: Planner | None = None) -> dict:
    """Run a fixture, returning reproducible checks and elapsed time."""
    started = perf_counter()
    if planner is None:
        diagnosis = diagnose(DATA / "payments.csv", market=market)
        playbook = retrieve(QUESTION, market, DATA / "playbooks")
        events = []
    else:
        result = run_agent(QUESTION, market, DATA, planner)
        diagnosis, playbook, events = result["diagnosis"], result["playbook"], result["events"]

    brief = build_brief(diagnosis, playbook)
    findings = diagnosis["findings"]
    rate_effect = sum(item["rate_effect_pp"] for item in findings)
    mix_effect = sum(item["mix_effect_pp"] for item in findings)
    tools = [event["tool"] for event in events]
    checks = {
        "weighted_rates": (
            (diagnosis["prior_rate_pct"], diagnosis["current_rate_pct"], diagnosis["change_pp"])
            == (90.9, 89.4, -1.5)
        ),
        "contributions_reconcile": abs(rate_effect + mix_effect + 1.5) <= 0.001,
        "correct_driver": (
            abs(rate_effect + 1.5) <= 0.001 and abs(mix_effect) <= 0.001
            if market == "UAE"
            else abs(mix_effect + 1.5) <= 0.001 and abs(rate_effect) <= 0.001
        ),
        "applicable_sources": (
            EXPECTED_SOURCES[market] <= {source["id"] for source in playbook["sources"]}
            and all(source["market"] in {market, "GLOBAL"} for source in playbook["sources"])
        ),
        "local_coverage": (
            playbook["status"] == "market_evidence"
            if market == "UAE"
            else playbook["status"] == "global_only" and bool(playbook["gaps"])
        ),
        "brief_verified": not verify_brief(brief, diagnosis, playbook),
    }
    if planner is not None:
        checks["tools_executed"] = {"segment_breakdown", "search_playbooks"} <= set(tools)
        checks["sql_rows_match_aggregate_fixture"] = all(
            event["result"]["rows"] == [
                row for row in findings if row["segment"].startswith(event["argument"].casefold())
            ]
            for event in events
            if event["tool"] == "segment_breakdown"
        )
    if planner is not None and market == "UAE":
        checks["refined_segment"] = any(
            event["tool"] == "segment_breakdown"
            and event["argument"].casefold().startswith("cross-border")
            and any(row["segment"] == "cross-border-standard" for row in event["result"]["rows"])
            for event in events
        )
    return {
        "market": market,
        "elapsed_ms": round((perf_counter() - started) * 1000),
        "checks": checks,
        "tools": tools,
        "passed": all(checks.values()),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true", help="Also evaluate the configured model.")
    args = parser.parse_args()
    modes = {"baseline": None, "scripted_agent": scripted_planner}
    if args.live:
        from .adapters import planner_from_env

        modes["live_agent"] = planner_from_env()

    report = {}
    for name, planner in modes.items():
        report[name] = []
        for market in EXPECTED_SOURCES:
            try:
                report[name].append(evaluate_market(market, planner))
            except (RuntimeError, ValueError, OSError) as error:
                report[name].append({"market": market, "passed": False, "error": str(error)})
    print(json.dumps(report, indent=2))
    return 0 if all(case["passed"] for cases in report.values() for case in cases) else 1


if __name__ == "__main__":
    raise SystemExit(main())
