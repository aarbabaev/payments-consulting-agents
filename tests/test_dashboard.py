import json
import unittest
from unittest.mock import patch

from payments_consulting.dashboard import DEFAULT_QUESTION, run_events


class DashboardTests(unittest.TestCase):
    def test_offline_run_produces_verified_brief(self):
        messages = [json.loads(line) for line in run_events("KSA", DEFAULT_QUESTION, "baseline")]
        self.assertEqual([message["kind"] for message in messages], ["result"])
        self.assertEqual(messages[0]["value"]["market"], "KSA")

    def test_model_run_streams_tools_before_brief(self):
        choices = iter([
            {"tool": "segment_breakdown", "argument": ""},
            {"tool": "search_playbooks", "argument": ""},
            {"tool": "finish", "argument": ""},
        ])
        with (
            patch("payments_consulting.adapters.planner_from_env", return_value=lambda _: next(choices)),
            patch("payments_consulting.adapters.completion_from_env", return_value=lambda *args, **kwargs: {
                "text": "Investigate the decline in cross-border approvals.",
                "citations": ["CALC-SEGMENT"],
            }),
        ):
            messages = [json.loads(line) for line in run_events("UAE", DEFAULT_QUESTION, "agent")]
        self.assertEqual([message["kind"] for message in messages], ["trace", "trace", "status", "result"])
        self.assertEqual(messages[0]["value"]["tool"], "segment_breakdown")
        self.assertEqual(messages[1]["value"]["tool"], "search_playbooks")
        self.assertEqual(messages[-1]["value"]["market"], "UAE")
        self.assertEqual(messages[-1]["value"]["answer"][0]["citations"], ["CALC-SEGMENT"])
