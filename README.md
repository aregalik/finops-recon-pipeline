# finops-recon-pipeline

Deterministic bank-to-processor reconciliation service with idempotent event ingestion, `Decimal`-only arithmetic, and a Human-in-the-Loop (HITL) review queue for exceptions.

**Domain:** Finance Operations · Payment Reconciliation · Auditability  
**Stack:** Python 3.11+ · FastAPI · Pydantic · Pytest · Ruff

---

## Problem

When finance teams reconcile payment processors (e.g., Stripe) against bank statements, simple amount matching breaks down on:
- processor fees netted from payouts;
- settlement delays across month-end boundaries;
- duplicate webhook/import events causing double-counting;
- floating-point rounding errors in financial totals.

This service enforces a deterministic pipeline: raw events are ingested idempotently, matched strictly with `Decimal`, and routed to an explicit human approval queue whenever confidence drops below threshold.

---

## Architecture

```mermaid
flowchart TD
    A[Bank Statement / Processor CSV] --> B[Idempotent Ingestion]
    B --> C[Deterministic Matcher - Decimal Only]
    C -->|Confidence >= 0.90| D[Auto-Matched Ledger]
    C -->|Confidence < 0.90 or Unmatched| E[HITL Exception Queue]
    E -->|Human Approve / Reject| D
    D --> F[Append-Only Audit Log]
```

---

## Project Structure

```text
finops-recon-pipeline/
├── src/finops_recon/
│   ├── __init__.py
│   ├── models.py        # Strict Decimal schemas & HITL status enums
│   ├── reconciler.py    # Idempotent ingestion, matching & audit trail
│   └── main.py          # FastAPI endpoints (/ingest, /reconcile, /exceptions, /approve)
├── tests/
│   └── test_reconciler.py
└── pyproject.toml
```

---

## Quickstart

```bash
pip install -e ".[dev]"
pytest -q
ruff check .
uvicorn finops_recon.main:app --reload
```

Open interactive API docs at `http://127.0.0.1:8000/docs`.

---

## Evidence & Current Scope

| Component | Status | Notes |
| :--- | :--- | :--- |
| Idempotent event ingestion | Implemented & tested | Duplicate `external_id` events are ignored without mutating state |
| `Decimal`-only arithmetic | Implemented & tested | Source-scan test enforces zero `float()` usage in `src/` |
| Tolerance-aware 1:1 matching | Implemented & tested | Handles settlement date window and processor fee slack |
| HITL exception & approval queue | Implemented & tested | Low-confidence / unmatched items require explicit sign-off |
| Append-only audit log | Implemented & tested | Records every match and manual approval transition |
| Live Stripe/Plaid/QBO webhooks | Not included here | Designed as adapter boundary for production deployment |

---

## Limitations

- Single-currency matching only (USD-denominated examples).
- Many-to-many batched payouts are routed to the HITL review queue rather than auto-split.
- Uses in-memory append-only stores for local reproducibility; swap to PostgreSQL for multi-worker production runs.
