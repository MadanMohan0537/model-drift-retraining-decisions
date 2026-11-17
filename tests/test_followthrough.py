import unittest

from driftdocket.fixtures import month
from driftdocket.followthrough import DecisionLedger, follow_through_experiment
from driftdocket.monitor import DriftMonitor


class DecisionFollowThroughTests(unittest.TestCase):
    def setUp(self):
        monitor = DriftMonitor(month(1, "reference"))
        self.decisions = [
            monitor.analyze(month(900 + i, f"case-{i}", shift=6, error=.3))
            for i in range(2)
        ]

    def test_only_retrain_decision_opens_ticket(self):
        ledger = DecisionLedger()
        stable = DriftMonitor(month(1, "reference")).analyze(month(2, "stable"))
        with self.assertRaises(ValueError):
            ledger.open(stable)

    def test_duplicate_ticket_rejected(self):
        ledger = DecisionLedger()
        ledger.open(self.decisions[0])
        with self.assertRaises(ValueError):
            ledger.open(self.decisions[0])

    def test_disposition_requires_rationale(self):
        ledger = DecisionLedger()
        ticket = ledger.open(self.decisions[0])
        with self.assertRaises(ValueError):
            ledger.disposition(ticket, "accepted", "owner", "")

    def test_disposition_is_immutable(self):
        ledger = DecisionLedger()
        ticket = ledger.open(self.decisions[0])
        ledger.disposition(ticket, "deferred", "owner", "Need mature labels.")
        with self.assertRaises(ValueError):
            ledger.disposition(ticket, "accepted", "owner", "Changed mind.")

    def test_only_accepted_ticket_records_result(self):
        ledger = DecisionLedger()
        ticket = ledger.open(self.decisions[0])
        ledger.disposition(ticket, "rejected", "owner", "Shift is not material.")
        with self.assertRaises(ValueError):
            ledger.record_result(ticket, before_mae=.2, after_mae=.1, samples=50, actor="job", measured_at="now")

    def test_result_requires_denominator(self):
        ledger = DecisionLedger(minimum_outcome_samples=30)
        ticket = ledger.open(self.decisions[0])
        ledger.disposition(ticket, "accepted", "owner", "Retrain.")
        with self.assertRaises(ValueError):
            ledger.record_result(ticket, before_mae=.2, after_mae=.1, samples=29, actor="job", measured_at="now")

    def test_measured_result_preserves_impact(self):
        ledger = DecisionLedger()
        ticket = ledger.open(self.decisions[0])
        ledger.disposition(ticket, "accepted", "owner", "Retrain.")
        ledger.record_result(ticket, before_mae=.25, after_mae=.10, samples=80, actor="job", measured_at="now")
        result = ledger.state(ticket)["result"]
        self.assertEqual(.15, result["mae_improvement"])
        self.assertTrue(result["improved"])
        self.assertEqual(80, result["samples"])

    def test_experiment_dispositions_every_ticket(self):
        result = follow_through_experiment(self.decisions)
        self.assertTrue(result["acceptance_passed"])
        self.assertEqual(1.0, result["disposition_rate"])
        self.assertEqual(1, result["measured_results"])
        self.assertEqual(1, result["improved_results"])


if __name__ == "__main__":
    unittest.main()
