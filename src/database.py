import json
import sqlite3
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from src.config import DEFAULT_DB_PATH, DEFAULT_OUTBOX_PATH, SAUDIZATION_MIN_PCT


def init_db(db_path: str | Path = DEFAULT_DB_PATH, seed: bool = True) -> Path:
    path = Path(db_path)
    with sqlite3.connect(path) as conn:
        conn.executescript("""
            CREATE TABLE IF NOT EXISTS workers (
                worker_id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                nationality TEXT NOT NULL,
                iqama_expiry TEXT NOT NULL,
                aramco_pass_expiry TEXT NOT NULL,
                gosi_active INTEGER NOT NULL
            );
            CREATE TABLE IF NOT EXISTS iso_audits (
                standard TEXT PRIMARY KEY,
                next_surveillance_date TEXT NOT NULL,
                status TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS alert_history (
                alert_key TEXT PRIMARY KEY,
                category TEXT NOT NULL,
                details TEXT NOT NULL,
                logged_at TEXT NOT NULL
            );
        """)
        if seed:
            today = date.today()
            sample_workers = [
                ("EMP-101", "Faisal Al-Qahtani", "Saudi", (today + timedelta(days=200)).isoformat(), (today + timedelta(days=150)).isoformat(), 1),
                ("EMP-102", "Nasser Al-Harbi", "Saudi", (today + timedelta(days=180)).isoformat(), (today + timedelta(days=120)).isoformat(), 1),
                ("EMP-103", "Ramesh Kumar", "Indian", (today + timedelta(days=12)).isoformat(), (today + timedelta(days=90)).isoformat(), 1),
                ("EMP-104", "Tariq Mahmood", "Pakistani", (today + timedelta(days=110)).isoformat(), (today + timedelta(days=7)).isoformat(), 1),
                ("EMP-105", "Arjun Nair", "Indian", (today + timedelta(days=240)).isoformat(), (today + timedelta(days=180)).isoformat(), 0),
            ]
            conn.executemany(
                "INSERT OR REPLACE INTO workers VALUES (?, ?, ?, ?, ?, ?)",
                sample_workers,
            )
            sample_iso = [
                ("ISO 9001:2015", (today + timedelta(days=18)).isoformat(), "Active"),
                ("ISO 45001:2018", (today + timedelta(days=140)).isoformat(), "Active"),
                ("ISO 14001:2015", (today + timedelta(days=210)).isoformat(), "Active"),
            ]
            conn.executemany(
                "INSERT OR REPLACE INTO iso_audits VALUES (?, ?, ?)",
                sample_iso,
            )
    return path


def get_expiring_documents(days_ahead: int = 30, db_path: str | Path = DEFAULT_DB_PATH) -> list[dict[str, Any]]:
    cutoff = (date.today() + timedelta(days=days_ahead)).isoformat()
    alerts = []
    with sqlite3.connect(db_path) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute("SELECT * FROM workers").fetchall()
        for r in rows:
            if r["iqama_expiry"] <= cutoff:
                alerts.append({
                    "alert_key": f"IQAMA:{r['worker_id']}:{r['iqama_expiry']}",
                    "category": "IQAMA_EXPIRY",
                    "worker_id": r["worker_id"],
                    "name": r["name"],
                    "expiry_date": r["iqama_expiry"],
                })
            if r["aramco_pass_expiry"] <= cutoff:
                alerts.append({
                    "alert_key": f"ARAMCO_PASS:{r['worker_id']}:{r['aramco_pass_expiry']}",
                    "category": "ARAMCO_PASS_EXPIRY",
                    "worker_id": r["worker_id"],
                    "name": r["name"],
                    "expiry_date": r["aramco_pass_expiry"],
                })
    return alerts


def get_iso_surveillance_alerts(days_ahead: int = 30, db_path: str | Path = DEFAULT_DB_PATH) -> list[dict[str, Any]]:
    cutoff = (date.today() + timedelta(days=days_ahead)).isoformat()
    alerts = []
    with sqlite3.connect(db_path) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute("SELECT * FROM iso_audits WHERE next_surveillance_date <= ?", (cutoff,)).fetchall()
        for r in rows:
            alerts.append({
                "alert_key": f"ISO:{r['standard']}:{r['next_surveillance_date']}",
                "category": "ISO_SURVEILLANCE",
                "standard": r["standard"],
                "due_date": r["next_surveillance_date"],
            })
    return alerts


def get_qiwa_gosi_compliance(db_path: str | Path = DEFAULT_DB_PATH) -> dict[str, Any]:
    with sqlite3.connect(db_path) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute("SELECT nationality, gosi_active, worker_id, name FROM workers").fetchall()

    total = len(rows)
    saudi_count = sum(1 for r in rows if r["nationality"].lower() == "saudi")
    saudization_pct = round((saudi_count / total) * 100, 2) if total > 0 else 0.0
    inactive_gosi = [{"worker_id": r["worker_id"], "name": r["name"]} for r in rows if r["gosi_active"] == 0]

    return {
        "total_workers": total,
        "saudi_workers": saudi_count,
        "saudization_pct": saudization_pct,
        "nitaqat_compliant": saudization_pct >= SAUDIZATION_MIN_PCT,
        "inactive_gosi_workers": inactive_gosi,
    }


def check_and_log_alerts_batch(alerts: list[dict[str, Any]], db_path: str | Path = DEFAULT_DB_PATH) -> dict[str, Any]:
    new_alerts = []
    suppressed_duplicates = []
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")

    with sqlite3.connect(db_path) as conn:
        for alert in alerts:
            key = alert["alert_key"]
            cur = conn.execute(
                "INSERT OR IGNORE INTO alert_history (alert_key, category, details, logged_at) VALUES (?, ?, ?, ?)",
                (key, alert.get("category", "GENERAL"), json.dumps(alert), now),
            )
            if cur.rowcount == 1:
                new_alerts.append(alert)
            else:
                suppressed_duplicates.append(key)

    return {
        "new_count": len(new_alerts),
        "suppressed_count": len(suppressed_duplicates),
        "new_alerts": new_alerts,
        "suppressed_duplicates": suppressed_duplicates,
    }


def dispatch_alert_notification(
    summary: str,
    new_alerts: list[dict[str, Any]],
    outbox_path: str | Path = DEFAULT_OUTBOX_PATH,
) -> dict[str, Any]:
    if not new_alerts:
        return {"status": "skipped", "reason": "No new alerts to dispatch."}

    path = Path(outbox_path)
    existing = json.loads(path.read_text(encoding="utf-8")) if path.exists() else []
    payload = {
        "dispatched_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "alert_count": len(new_alerts),
        "summary": summary,
        "alerts": new_alerts,
    }
    existing.append(payload)
    path.write_text(json.dumps(existing, indent=2), encoding="utf-8")
    return {"status": "dispatched", "alert_count": len(new_alerts), "outbox": str(path)}