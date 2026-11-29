import json
import unittest
from unittest.mock import patch

from payments_consulting.adapters import planner_from_env
from payments_consulting.cards import QUESTION, analyze_cards, run_card_case
from payments_consulting.dashboard import DATA, run_events
from payments_consulting.diagnosis import BANKS


class CardDiagnosticsTests(unittest.TestCase):
    def test_all_issuers_have_a_year_and_reconciled_declines(self):
        for market, issuers in BANKS.items():
            for bank in issuers:
                result = analyze_cards(DATA, market, bank=bank)
                self.assertEqual(len(result["monthly"]), 12)
                self.assertEqual(len(result["channels"]), 3)
                self.assertEqual(sum(row["count"] for row in result["year_reasons"]),
                                 sum(row["declined"] for row in result["monthly"]))
                self.assertAlmostEqual(sum(row["contribution_pp"] for row in result["channels"]),
                                       result["change_pp"], places=3)

    def test_baseline_identifies_mobile_declines(self):
        events = [json.loads(line) for line in run_events(
            "UAE", QUESTION, "baseline", bank="UAE-01", scenario="cards",
        )]
        result = events[-1]["value"]
        self.assertEqual(result["reason_scope"], "mobile-app")
        self.assertEqual(result["decline_reasons"][0]["reason"], "Unable to verify income")
        self.assertEqual(result["decline_reasons"][0]["change"], 84)
        self.assertEqual([row["rate_pct"] for row in result["application_monthly"][-2:]], [64.0, 56.2])

    def test_agent_uses_decline_reason_for_focused_retrieval(self):
        events = []

        def complete(system, context, schema):
            options = context["tools_and_arguments"]
            if "finish" in options:
                self.assertTrue(any(row["tool"] == "decline_reasons" and row["result"][0]["change"] == 84
                                    for row in context["observations"]))
                return {"tool": "search_playbooks", "argument": "verify income"}
            tool, argument = next(iter(options.items()))
            return {"tool": tool, "argument": argument}

        with patch("payments_consulting.adapters.completion_from_env", return_value=complete):
            result = run_card_case(QUESTION, "UAE", DATA, bank="UAE-01",
                                   planner=planner_from_env(), on_event=events.append)
        self.assertIn("PB-CARD-002", {source["id"] for source in result["sources"]})
        self.assertEqual([event["tool"] for event in events],
                         ["channel_breakdown", "decline_reasons", "search_playbooks", "search_playbooks"])
