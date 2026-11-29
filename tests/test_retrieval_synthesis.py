import unittest
from unittest.mock import patch

from payments_consulting.adapters import planner_from_env
from payments_consulting.agent import run_agent
from payments_consulting.brief import build_brief, synthesize_answer
from payments_consulting.dashboard import DATA
from payments_consulting.diagnosis import BANKS, diagnose


class YearlyDataTests(unittest.TestCase):
    def test_all_six_issuers_have_twelve_months_and_reconcile_to_market(self):
        for market, banks in BANKS.items():
            aggregate = diagnose(DATA / "payments.csv", market=market)
            self.assertEqual(len(aggregate["monthly"]), 12)
            issuer_results = [diagnose(DATA / "payments.csv", market=market, bank=bank) for bank in banks]
            for result in issuer_results:
                self.assertEqual([row["period"] for row in result["monthly"]],
                                 [f"2026-{month:02d}" for month in range(1, 13)])
            for month, aggregate_row in enumerate(aggregate["monthly"]):
                for measure in ("attempts", "approvals"):
                    self.assertEqual(aggregate_row[measure], sum(
                        result["monthly"][month][measure] for result in issuer_results
                    ))

    def test_historical_comparison_uses_selected_issuer_and_month(self):
        result = diagnose(DATA / "payments.csv", market="UAE", bank="UAE-02", end_period="2026-07")
        self.assertEqual((result["bank"], result["prior_period"], result["current_period"]),
                         ("UAE-02", "2026-06", "2026-07"))
        self.assertIn("Abu Dhabi Pearl Bank", result["summary"])
        self.assertEqual(len(result["monthly"]), 7)


class RetrievalSynthesisTests(unittest.TestCase):
    def test_planner_reads_excerpts_revises_search_and_synthesizes_from_both_results(self):
        calls = []

        def complete(system, context, schema, **kwargs):
            calls.append(context)
            options = context["tools_and_arguments"]
            if options.get("search_playbooks", False) is None:
                return {"tool": "search_playbooks", "argument": "authentication response codes"}
            tool, argument = next(iter(options.items()))
            return {"tool": tool, "argument": argument}

        with patch("payments_consulting.adapters.completion_from_env", return_value=complete):
            result = run_agent("Why did approval decline?", "UAE", DATA, planner_from_env())
        self.assertTrue(any(
            item["result"][0].get("excerpt")
            for context in calls for item in context["observations"]
            if item["tool"] == "search_playbooks" and item["result"]
        ))
        self.assertIn("PB-GLOBAL-003", {item["id"] for item in result["playbook"]["sources"]})
        brief = build_brief(result["diagnosis"], result["playbook"])

        def draft(system, context, schema, **kwargs):
            self.assertTrue(any(source["id"] == "PB-GLOBAL-003" and source["excerpt"]
                                for source in context["sources"]))
            return {"text": "Request response codes for the affected traffic.",
                    "citations": ["CALC-SEGMENT", "PB-GLOBAL-003"]}

        self.assertEqual(synthesize_answer("What next?", brief, draft)["citations"],
                         ["CALC-SEGMENT", "PB-GLOBAL-003"])
        for invalid in (
            {"text": "Approval fell by 99 percent.", "citations": ["CALC-SEGMENT"]},
            {"text": "Review payment traffic.", "citations": ["UNKNOWN"]},
        ):
            with self.assertRaises(ValueError):
                synthesize_answer("What next?", brief, lambda *args, **kwargs: invalid)
