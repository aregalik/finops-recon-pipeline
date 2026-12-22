from decimal import Decimal
from uuid import uuid4

from .models import AuditEntry, MatchResult, MatchStatus, SourceType, TransactionEvent


class ReconciliationEngine:
    def __init__(
        self,
        date_window_days: int = 3,
        fee_tolerance: Decimal = Decimal("5.00"),
        auto_approve_threshold: Decimal = Decimal("0.90"),
    ) -> None:
        self.date_window_days = date_window_days
        self.fee_tolerance = fee_tolerance
        self.auto_approve_threshold = auto_approve_threshold

        self._events: dict[str, TransactionEvent] = {}
        self._matches: dict[str, MatchResult] = {}
        self._audit_log: list[AuditEntry] = []

    def ingest(self, event: TransactionEvent) -> bool:
        """Idempotent ingestion: returns True if new, False if duplicate."""
        if event.external_id in self._events:
            self._log("INGEST_DUPLICATE_IGNORED", event.external_id, "system", "Idempotency hit")
            return False
        self._events[event.external_id] = event
        self._log("INGEST_ACCEPTED", event.external_id, "system", f"Source={event.source.value}")
        return True

    def reconcile(self) -> list[MatchResult]:
        matched_banks = {
            m.bank_event_id
            for m in self._matches.values()
            if m.bank_event_id is not None and m.status != MatchStatus.REJECTED
        }
        matched_procs = {
            m.processor_event_id
            for m in self._matches.values()
            if m.processor_event_id is not None and m.status != MatchStatus.REJECTED
        }

        banks = [
            e
            for e in self._events.values()
            if e.source == SourceType.BANK and e.external_id not in matched_banks
        ]
        procs = [
            e
            for e in self._events.values()
            if e.source == SourceType.PROCESSOR and e.external_id not in matched_procs
        ]
        used_procs: set[str] = set()
        results: list[MatchResult] = []

        for bank in banks:
            best_proc: TransactionEvent | None = None
            best_conf = Decimal("0.00")
            best_diff = Decimal("0.00")
            best_reason = ""

            for proc in procs:
                if proc.external_id in used_procs:
                    continue
                day_diff = abs((bank.posted_date - proc.posted_date).days)
                if day_diff > self.date_window_days:
                    continue

                net_proc = proc.amount - proc.fee
                diff = abs(bank.amount - net_proc)

                if diff == Decimal("0.00"):
                    conf = Decimal("1.00") if day_diff == 0 else Decimal("0.95")
                    reason = f"Exact net match (date delta: {day_diff}d)"
                elif diff <= self.fee_tolerance:
                    conf = Decimal("0.75")
                    reason = f"Within fee tolerance (diff: {diff})"
                else:
                    continue

                if conf > best_conf:
                    best_conf = conf
                    best_proc = proc
                    best_diff = diff
                    best_reason = reason

            match_id = f"m_{uuid4().hex[:8]}"
            if best_proc is not None:
                used_procs.add(best_proc.external_id)
                status = (
                    MatchStatus.AUTO_MATCHED
                    if best_conf >= self.auto_approve_threshold
                    else MatchStatus.NEEDS_REVIEW
                )
                res = MatchResult(
                    match_id=match_id,
                    bank_event_id=bank.external_id,
                    processor_event_id=best_proc.external_id,
                    amount_diff=best_diff,
                    confidence=best_conf,
                    status=status,
                    reason=best_reason,
                )
            else:
                res = MatchResult(
                    match_id=match_id,
                    bank_event_id=bank.external_id,
                    amount_diff=bank.amount,
                    confidence=Decimal("0.00"),
                    status=MatchStatus.NEEDS_REVIEW,
                    reason="No matching processor payout within date/fee bounds",
                )

            self._matches[match_id] = res
            self._log("RECONCILED", match_id, "engine", f"Status={res.status.value}")
            results.append(res)

        return results

    def review_exception(self, match_id: str, approve: bool, reviewer: str) -> MatchResult:
        if match_id not in self._matches:
            raise KeyError(f"Match {match_id} not found")
        match = self._matches[match_id]
        if match.status != MatchStatus.NEEDS_REVIEW:
            raise ValueError(f"Match {match_id} is not pending review")

        updated = match.model_copy(
            update={"status": MatchStatus.APPROVED if approve else MatchStatus.REJECTED}
        )
        self._matches[match_id] = updated
        self._log("HITL_REVIEW", match_id, reviewer, f"Decision={updated.status.value}")
        return updated

    def get_exceptions(self) -> list[MatchResult]:
        return [m for m in self._matches.values() if m.status == MatchStatus.NEEDS_REVIEW]

    def get_audit_log(self) -> list[AuditEntry]:
        return list(self._audit_log)

    def _log(self, action: str, target_id: str, actor: str, detail: str) -> None:
        self._audit_log.append(
            AuditEntry(action=action, target_id=target_id, actor=actor, detail=detail)
        )
