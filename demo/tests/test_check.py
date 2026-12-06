from datetime import date, timedelta

from data_sync import seed
from data_sync.store import ensure_user, upsert_metrics
from DB.engine import IN_MEMORY, get_engine, init_db, session_scope
from demo import check, seed_pacts

ANCHOR = date(2026, 12, 5)


def test_check_reports_names_pacts_and_who_won(monkeypatch):
    monkeypatch.setattr(check.configs, "DEMO_MODE", True)
    eng = get_engine(IN_MEMORY)
    init_db(eng)
    assert "NOT READY" in check.report(eng)[-1]
    seed.seed(eng, days=42, end=ANCHOR - timedelta(days=1))
    with session_scope(eng) as s:
        for n in range(4):
            uid = ensure_user(s, f"sb-{n}", f"Participant {n + 1}")
            for i in range(1, 21):
                upsert_metrics(s, uid, ANCHOR - timedelta(days=i),
                               {"steps": 6000.0 + 1500 * n + 300 * (i % 4), "sleep_duration_min": 430.0})
    seed_pacts.seed_pacts(eng, ANCHOR)
    out = "\n".join(check.report(eng))
    assert "shown as 'Participant N'" in out and "Demo people: 6 of 6" in out
    assert "log in as maya@demo.biopact" in out and out.endswith("READY")
