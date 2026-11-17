"""Append-only retraining decision and outcome evidence."""
from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from typing import Any

from .monitor import Decision


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass(frozen=True)
class TicketEvent:
    ticket_id: str
    event: str
    actor: str
    at: str
    details: dict[str, Any]


class DecisionLedger:
    """Small append-only ledger; production storage and identity are out of scope."""

    def __init__(self, minimum_outcome_samples: int = 30) -> None:
        if minimum_outcome_samples < 1:
            raise ValueError("minimum_outcome_samples must be positive")
        self.minimum_outcome_samples = minimum_outcome_samples
        self.events: list[TicketEvent] = []

    def open(self, decision: Decision, actor: str = "monitor") -> str:
        if decision.action != "OPEN_RETRAIN_TICKET":
            raise ValueError("only retraining decisions can open tickets")
        ticket_id = f"retrain-{decision.month}"
        if self._events(ticket_id):
            raise ValueError("ticket already exists")
        self._append(ticket_id, "opened", actor, {
            "month": decision.month,
            "mature_labels": decision.mature_labels,
            "performance_drop": decision.performance_drop,
            "estimated_cost": decision.estimated_cost,
            "finding_count": len(decision.findings),
            "issue_body": decision.issue_body(),
        })
        return ticket_id

    def disposition(self, ticket_id: str, outcome: str, actor: str, rationale: str) -> None:
        if outcome not in {"accepted", "deferred", "rejected"}:
            raise ValueError("outcome must be accepted, deferred, or rejected")
        if not actor.strip() or not rationale.strip():
            raise ValueError("actor and rationale are required")
        state = self.state(ticket_id)
        if state["status"] != "open":
            raise ValueError("ticket already has a disposition")
        self._append(ticket_id, "dispositioned", actor, {"outcome": outcome, "rationale": rationale})

    def record_result(
        self,
        ticket_id: str,
        *,
        before_mae: float,
        after_mae: float,
        samples: int,
        actor: str,
        measured_at: str,
    ) -> None:
        if min(before_mae, after_mae) < 0:
            raise ValueError("MAE values must be non-negative")
        if samples < self.minimum_outcome_samples:
            raise ValueError("post-retrain outcome lacks the required sample denominator")
        if not actor.strip() or not measured_at.strip():
            raise ValueError("actor and measured_at are required")
        state = self.state(ticket_id)
        if state["status"] != "accepted":
            raise ValueError("only accepted tickets can record retraining results")
        if state["result"] is not None:
            raise ValueError("ticket already has a measured result")
        self._append(ticket_id, "result_measured", actor, {
            "before_mae": before_mae,
            "after_mae": after_mae,
            "mae_improvement": round(before_mae - after_mae, 6),
            "improved": after_mae < before_mae,
            "samples": samples,
            "measured_at": measured_at,
        })

    def state(self, ticket_id: str) -> dict[str, Any]:
        events = self._events(ticket_id)
        if not events:
            raise KeyError(ticket_id)
        opened = events[0]
        disposition = next((event.details for event in events if event.event == "dispositioned"), None)
        result = next((event.details for event in events if event.event == "result_measured"), None)
        return {
            "ticket_id": ticket_id,
            "status": disposition["outcome"] if disposition else "open",
            "opened": opened.details,
            "disposition": disposition,
            "result": result,
            "events": [asdict(event) for event in events],
        }

    def summary(self) -> dict[str, Any]:
        ticket_ids = list(dict.fromkeys(event.ticket_id for event in self.events))
        states = [self.state(ticket_id) for ticket_id in ticket_ids]
        measured = [state for state in states if state["result"] is not None]
        return {
            "tickets": len(states),
            "dispositioned": sum(state["disposition"] is not None for state in states),
            "open": sum(state["status"] == "open" for state in states),
            "accepted": sum(state["status"] == "accepted" for state in states),
            "deferred": sum(state["status"] == "deferred" for state in states),
            "rejected": sum(state["status"] == "rejected" for state in states),
            "measured_results": len(measured),
            "improved_results": sum(state["result"]["improved"] for state in measured),
            "states": states,
        }

    def _events(self, ticket_id: str) -> list[TicketEvent]:
        return [event for event in self.events if event.ticket_id == ticket_id]

    def _append(self, ticket_id: str, event: str, actor: str, details: dict[str, Any]) -> None:
        self.events.append(TicketEvent(ticket_id, event, actor, _now(), details))


def follow_through_experiment(decisions: list[Decision]) -> dict[str, Any]:
    if len(decisions) < 2:
        raise ValueError("experiment requires two retraining decisions")
    ledger = DecisionLedger()
    accepted = ledger.open(decisions[0])
    deferred = ledger.open(decisions[1])
    ledger.disposition(accepted, "accepted", "model-owner", "Expected loss exceeds retraining cost.")
    ledger.record_result(
        accepted,
        before_mae=0.24,
        after_mae=0.09,
        samples=120,
        actor="evaluation-job",
        measured_at="2026-11-17T12:00:00+00:00",
    )
    ledger.disposition(deferred, "deferred", "model-owner", "Wait for the next mature outcome window.")
    summary = ledger.summary()
    return {
        **summary,
        "acceptance": {
            "required_disposition_rate": 1.0,
            "minimum_outcome_samples": ledger.minimum_outcome_samples,
        },
        "disposition_rate": summary["dispositioned"] / summary["tickets"],
        "acceptance_passed": (
            summary["tickets"] == 2
            and summary["dispositioned"] == 2
            and summary["measured_results"] == 1
            and summary["improved_results"] == 1
        ),
    }
