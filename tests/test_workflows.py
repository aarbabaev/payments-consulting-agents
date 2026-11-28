import tempfile
import unittest
from pathlib import Path

from payments_consulting.diagnosis import diagnose
from payments_consulting.playbook import retrieve


DATA = Path(__file__).resolve().parents[1] / "data"


class DiagnosisTests(unittest.TestCase):
    def test_uae_decline_matches_the_synthetic_reference(self):
        result = diagnose(DATA / "payments.csv", market="UAE")

        self.assertAlmostEqual(result["prior_rate_pct"], 90.9)
        self.assertAlmostEqual(result["current_rate_pct"], 89.4)
        self.assertAlmostEqual(result["change_pp"], -1.5)
        self.assertAlmostEqual(result["findings"][0]["contribution_pp"], -1.5)
        self.assertAlmostEqual(
            sum(row["contribution_pp"] for row in result["findings"]),
            result["change_pp"],
        )


    def test_unknown_market_has_no_diagnosis(self):
        with self.assertRaises(ValueError):
            diagnose(DATA / "payments.csv", market="MISSING_MARKET")

    def test_new_segment_reports_unavailable_prior_rate(self):
        with tempfile.TemporaryDirectory() as directory:
            fixture = Path(directory) / "payments.csv"
            fixture.write_text(
                "market,period,segment,attempts,approvals\n"
                "UAE,2026-09,existing,100,90\n"
                "UAE,2026-10,existing,100,90\n"
                "UAE,2026-10,new,100,70\n",
                encoding="utf-8",
            )
            result = diagnose(fixture, market="UAE")

        segments = {row["segment"]: row for row in result["findings"]}
        self.assertIsNone(segments["new"]["prior_rate_pct"])
        self.assertAlmostEqual(result["change_pp"], -10)
        self.assertAlmostEqual(
            sum(row["contribution_pp"] for row in result["findings"]),
            result["change_pp"],
        )


class PlaybookTests(unittest.TestCase):
    def test_uae_approval_actions_cite_the_retrieved_documents(self):
        result = retrieve("How can we improve approval rate?", "UAE", DATA / "playbooks")

        self.assertEqual(result["status"], "market_evidence")
        self.assertEqual(result["sources"][0]["id"], "PB-UAE-001")
        sources = {source["id"] for source in result["sources"]}
        self.assertTrue(result["actions"])
        self.assertTrue(all(action["source_id"] in sources for action in result["actions"]))

    def test_ksa_approval_search_surfaces_a_local_coverage_gap(self):
        result = retrieve(
            "How can we improve approval rate?", "Saudi Arabia", DATA / "playbooks"
        )

        self.assertEqual(result["status"], "global_only")
        self.assertEqual([source["id"] for source in result["sources"]], ["PB-GLOBAL-001"])
        self.assertTrue(result["gaps"])

    def test_unrelated_query_returns_no_evidence(self):
        result = retrieve("astrophysics", "UAE", DATA / "playbooks")

        self.assertEqual(result["status"], "no_evidence")
        self.assertFalse(result["sources"])
        self.assertFalse(result["actions"])
        self.assertTrue(result["gaps"])
