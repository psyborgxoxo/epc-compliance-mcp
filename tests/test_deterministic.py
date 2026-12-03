from pathlib import Path
import pytest
from src.database import (
    init_db,
    get_expiring_documents,
    get_iso_surveillance_alerts,
    get_qiwa_gosi_compliance,
    check_and_log_alerts_batch,
    dispatch_alert_notification,
)


@pytest.fixture
def temp_db(tmp_path: Path) -> Path:
    return init_db(tmp_path / "test_manpower.db", seed=True)


def test_expiring_documents_detected(temp_db: Path):
    alerts = get_expiring_documents(days_ahead=30, db_path=temp_db)
    categories = {a["category"] for a in alerts}
    assert "IQAMA_EXPIRY" in categories
    assert "ARAMCO_PASS_EXPIRY" in categories
    assert len(alerts) == 2


def test_iso_surveillance_detected(temp_db: Path):
    alerts = get_iso_surveillance_alerts(days_ahead=30, db_path=temp_db)
    assert len(alerts) == 1
    assert alerts[0]["standard"] == "ISO 9001:2015"


def test_qiwa_gosi_compliance_math(temp_db: Path):
    res = get_qiwa_gosi_compliance(db_path=temp_db)
    # 2 Saudi out of 5 workers = 40.0% (>= 30.0%)
    assert res["total_workers"] == 5
    assert res["saudization_pct"] == 40.0
    assert res["nitaqat_compliant"] is True
    assert len(res["inactive_gosi_workers"]) == 1
    assert res["inactive_gosi_workers"][0]["worker_id"] == "EMP-105"


def test_batch_deduplication_prevents_spam(temp_db: Path):
    alerts = get_expiring_documents(days_ahead=30, db_path=temp_db)

    first_run = check_and_log_alerts_batch(alerts, db_path=temp_db)
    assert first_run["new_count"] == 2
    assert first_run["suppressed_count"] == 0

    second_run = check_and_log_alerts_batch(alerts, db_path=temp_db)
    assert second_run["new_count"] == 0
    assert second_run["suppressed_count"] == 2


def test_dispatch_skips_when_empty(tmp_path: Path):
    outbox = tmp_path / "outbox.json"
    res = dispatch_alert_notification("No alerts", [], outbox_path=outbox)
    assert res["status"] == "skipped"
    assert not outbox.exists()