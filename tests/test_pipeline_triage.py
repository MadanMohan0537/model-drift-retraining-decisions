import unittest

from driftdocket.fixtures import month
from driftdocket.monitor import DriftMonitor, InputHealth, TicketPolicy


class PipelineTriageTests(unittest.TestCase):
    def setUp(self):
        self.monitor = DriftMonitor(month(1, "reference"))
        self.decayed = month(2, "current", shift=6, error=.3)

    def test_pipeline_fault_recommends_repair_not_retrain(self):
        health=InputHealth(30,{"temperature":.12},{"promotion":.08},("temperature type changed",),120)
        decision=self.monitor.analyze(self.decayed,health)
        self.assertEqual("REPAIR_DATA_PIPELINE",decision.action)
        self.assertNotEqual("OPEN_RETRAIN_TICKET",decision.action)
        self.assertGreater(decision.performance_drop,self.monitor.policy.mae_drop)

    def test_clean_health_preserves_retrain_decision(self):
        health=InputHealth(2,{"temperature":.01},{"promotion":0},(),120)
        self.assertEqual("OPEN_RETRAIN_TICKET",self.monitor.analyze(self.decayed,health).action)

    def test_findings_are_ranked_and_keep_denominator(self):
        health=InputHealth(30,{"temperature":.12},{"promotion":.08},("schema mismatch",),120)
        decision=self.monitor.analyze(self.decayed,health)
        self.assertEqual("contract_breach",decision.pipeline_findings[0].signal)
        self.assertEqual(120,decision.rows_checked)
        self.assertEqual(4,len(decision.pipeline_findings))

    def test_issue_body_contains_pipeline_evidence(self):
        decision=self.monitor.analyze(self.decayed,InputHealth(2,{"temperature":.2},rows_checked=120))
        body=decision.issue_body()
        self.assertIn("REPAIR_DATA_PIPELINE",body)
        self.assertIn("rows checked: 120",body)
        self.assertIn("missing_rate:temperature",body)

    def test_health_values_are_validated(self):
        with self.assertRaises(ValueError): InputHealth(-1)
        with self.assertRaises(ValueError): InputHealth(1,{"x":1.1})
        with self.assertRaises(ValueError): InputHealth(1,contract_breaches=("",))

    def test_health_policy_is_validated(self):
        with self.assertRaises(ValueError): TicketPolicy(max_missing_rate=1.1)
        with self.assertRaises(ValueError): TicketPolicy(max_freshness_hours=-1)


if __name__ == "__main__":
    unittest.main()
