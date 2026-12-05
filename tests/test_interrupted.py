import unittest
from types import SimpleNamespace
from unittest.mock import patch
from agents.fact_checker import run
from agents.report_generator import run as conclude


class Limited(Exception):
    status_code = 429
    response = SimpleNamespace(headers={"retry-after":"45"})


class InterruptedTests(unittest.TestCase):
    def test_partial_retains_completed_claims(self):
        src=dict(id="S1",title="Planning", abstract="The plan included ten editors.")
        state=dict(mode="live",topic="editing",sources=[src],warnings=["One source unavailable."])
        evidence=dict(source="S1",quote=src["abstract"],stance="supports")
        with patch("agents.fact_checker.ask",side_effect=[{"claims":["Ten editors participated.","Editing improved."]},{"evidence":[evidence]},Limited()]):
            result=run(state)
        self.assertEqual(result["kind"], "partial")
        self.assertEqual(len(result["findings"]), 1)
        self.assertIn("45 seconds",result["warnings"][-1])
        self.assertEqual(result["warnings"][0],state["warnings"][0])
        self.assertIn("interrupted",conclude(result)["conclusion"])

    def test_first_assessment_call_limited(self):
        state=dict(mode="live",topic="editing",sources=[dict(id="S1",title="Study",abstract="The study involved editors.")])
        with patch("agents.fact_checker.ask",side_effect=Limited()):
            result=run(state)
        self.assertEqual(result["findings"],[])
        self.assertEqual(result["kind"],"partial")
