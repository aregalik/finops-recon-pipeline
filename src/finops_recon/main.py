from fastapi import FastAPI, HTTPException

from .models import AuditEntry, MatchResult, TransactionEvent
from .reconciler import ReconciliationEngine

app = FastAPI(title="FinOps Reconciliation Pipeline", version="0.1.0")
engine = ReconciliationEngine()

@app.post("/ingest")
def ingest_event(event: TransactionEvent) -> dict[str, str | bool]:
    accepted = engine.ingest(event)
    return {"external_id": event.external_id, "accepted": accepted}

@app.post("/reconcile", response_model=list[MatchResult])
def run_reconcile() -> list[MatchResult]:
    return engine.reconcile()

@app.get("/exceptions", response_model=list[MatchResult])
def list_exceptions() -> list[MatchResult]:
    return engine.get_exceptions()

@app.post("/approve/{match_id}", response_model=MatchResult)
def approve_exception(match_id: str, approve: bool = True, reviewer: str = "finance_ops") -> MatchResult:
    try:
        return engine.review_exception(match_id, approve=approve, reviewer=reviewer)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

@app.get("/audit", response_model=list[AuditEntry])
def get_audit_log() -> list[AuditEntry]:
    return engine.get_audit_log()
