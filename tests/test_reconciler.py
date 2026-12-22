from datetime import date
from decimal import Decimal
from pathlib import Path

from finops_recon.models import MatchStatus, SourceType, TransactionEvent
from finops_recon.reconciler import ReconciliationEngine


def test_no_float_in_source_code() -> None:
    src_dir = Path(__file__).resolve().parent.parent / "src"
    for py_file in src_dir.rglob("*.py"):
        content = py_file.read_text(encoding="utf-8")
        assert "float(" not in content, f"Forbidden float() found in {py_file}"


def test_idempotent_ingestion_and_hitl_flow() -> None:
    engine = ReconciliationEngine()
    bank = TransactionEvent(
        external_id="bnk_001",
        source=SourceType.BANK,
        posted_date=date(2026, 3, 10),
        amount=Decimal("97.10"),
    )
    proc_exact = TransactionEvent(
        external_id="str_001",
        source=SourceType.PROCESSOR,
        posted_date=date(2026, 3, 9),
        amount=Decimal("100.00"),
        fee=Decimal("2.90"),
    )
    bank_orphan = TransactionEvent(
        external_id="bnk_002",
        source=SourceType.BANK,
        posted_date=date(2026, 3, 11),
        amount=Decimal("250.00"),
    )

    assert engine.ingest(bank) is True
    assert engine.ingest(bank) is False  # duplicate rejected
    assert engine.ingest(proc_exact) is True
    assert engine.ingest(bank_orphan) is True

    results = engine.reconcile()
    assert len(results) == 2

    auto = next(r for r in results if r.bank_event_id == "bnk_001")
    assert auto.status == MatchStatus.AUTO_MATCHED

    review = next(r for r in results if r.bank_event_id == "bnk_002")
    assert review.status == MatchStatus.NEEDS_REVIEW

    approved = engine.review_exception(review.match_id, approve=True, reviewer="cfo_lead")
    assert approved.status == MatchStatus.APPROVED
    assert len(engine.get_exceptions()) == 0

    # Re-running should not create duplicate matches
    assert engine.reconcile() == []
