import copy
import unittest

from payments_consulting.agent import run_agent
from payments_consulting.brief import build_brief, verify_brief
from payments_consulting.diagnosis import diagnose
from payments_consulting.evaluation import DATA, QUESTION, evaluate_market, scripted_planner
from payments_consulting.playbook import retrieve


class AgentEvaluationTests(unittest.TestCase):
    def test_agent_and_baseline_match_gold_cases(self):
        for market in ("UAE", "KSA"):
            for planner in (None, scripted_planner):
                with self.subTest(market=market, planner=planner):
                    result = evaluate_market(market, planner)
                    self.assertTrue(result["passed"], result["checks"])

    def test_missing_market_stops_before_calling_planner(self):
        def unexpected_planner(context):
            self.fail(f"Planner was called without market data: {context['market']}")

        with self.assertRaises(ValueError):
            run_agent(QUESTION, "MISSING_MARKET", DATA, unexpected_planner)

    def test_missing_question_stops_before_calling_planner(self):
        def unexpected_planner(context):
            self.fail("Planner was called without a consulting question.")

        with self.assertRaisesRegex(ValueError, "consulting question"):
            run_agent(" ", "UAE", DATA, unexpected_planner)


class BriefEvidenceTests(unittest.TestCase):
    def test_incorrect_metric_is_flagged_even_with_original_citation(self):
        diagnosis = diagnose(DATA / "payments.csv", market="UAE")
        playbook = retrieve(QUESTION, "UAE", DATA / "playbooks")
        brief = build_brief(diagnosis, playbook)
        self.assertEqual(verify_brief(brief, diagnosis, playbook), [])

        changed_brief = copy.deepcopy(brief)
        changed_brief["observations"][0]["text"] += " Approval rate was 99.99%."
        self.assertTrue(verify_brief(changed_brief, diagnosis, playbook))

    def test_citation_from_another_market_is_flagged(self):
        diagnosis = diagnose(DATA / "payments.csv", market="KSA")
        playbook = retrieve(QUESTION, "KSA", DATA / "playbooks")
        brief = build_brief(diagnosis, playbook)
        self.assertEqual(verify_brief(brief, diagnosis, playbook), [])
        self.assertTrue(brief["recommendations"])

        uae_playbook = retrieve(QUESTION, "UAE", DATA / "playbooks")
        poisoned_playbook = copy.deepcopy(playbook)
        poisoned_playbook["sources"].append(uae_playbook["sources"][0])
        poisoned_brief = copy.deepcopy(brief)
        poisoned_brief["recommendations"][0]["citations"].append("PB-UAE-001")

        self.assertTrue(verify_brief(poisoned_brief, diagnosis, poisoned_playbook))

    def test_missing_decline_codes_are_a_data_request(self):
        diagnosis = diagnose(DATA / "payments.csv", market="UAE")
        playbook = retrieve(QUESTION, "UAE", DATA / "playbooks")
        brief = build_brief(diagnosis, playbook)

        self.assertTrue(brief["hypotheses"])
        self.assertTrue(
            any("decline" in item["text"].lower() for item in brief["data_requests"]),
            brief["data_requests"],
        )

    def test_no_matching_documents_leaves_no_playbook_recommendations(self):
        diagnosis = diagnose(DATA / "payments.csv", market="UAE")
        playbook = retrieve("astrophysics", "UAE", DATA / "playbooks")
        brief = build_brief(diagnosis, playbook)

        self.assertFalse(brief["recommendations"])
        self.assertTrue(brief["gaps"])
        self.assertEqual(verify_brief(brief, diagnosis, playbook), [])
