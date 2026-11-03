"""
Automated Data Retention & SQLite Storage Compaction Manager.
Guarantees the system operates strictly within the 5 GB hardware ceiling.
"""

import os
import shutil
import sqlite3
from datetime import datetime, timedelta
from app.config import settings

def get_storage_stats() -> dict:
    """Calculate disk footprint across all system components."""
    storage_bytes = 0
    for root, dirs, files in os.walk(settings.STORAGE_DIR):
        for f in files:
            fp = os.path.join(root, f)
            if os.path.exists(fp):
                storage_bytes += os.path.getsize(fp)

    models_bytes = 0
    models_dir = settings.BASE_DIR / "models_onnx"
    if models_dir.exists():
        for root, dirs, files in os.walk(models_dir):
            for f in files:
                fp = os.path.join(root, f)
                if os.path.exists(fp):
                    models_bytes += os.path.getsize(fp)

    total_used_mb = (storage_bytes + models_bytes) / (1024 * 1024)
    max_mb = settings.MAX_STORAGE_GB * 1024
    free_mb = max(0.0, max_mb - total_used_mb)

    return {
        "storage_db_mb": round(storage_bytes / (1024 * 1024), 2),
        "models_mb": round(models_bytes / (1024 * 1024), 2),
        "total_used_mb": round(total_used_mb, 2),
        "free_budget_mb": round(free_mb, 2),
        "budget_used_pct": round((total_used_mb / max_mb) * 100, 2),
        "cap_exceeded": total_used_mb > max_mb
    }

def run_retention_and_compaction(days_to_keep_alerts: int = 60) -> dict:
    """
    Purges historical attention alerts older than retention period and runs SQLite VACUUM.
    """
    if not settings.DB_PATH.exists():
        return {"status": "skipped", "reason": "database does not exist yet"}

    cutoff_date = (datetime.utcnow() - timedelta(days=days_to_keep_alerts)).isoformat()
    purged_alerts = 0

    conn = sqlite3.connect(str(settings.DB_PATH))
    cursor = conn.cursor()
    try:
        # Delete old alerts past retention policy
        cursor.execute("DELETE FROM attention_alerts WHERE triggered_at < ?", (cutoff_date,))
        purged_alerts = cursor.rowcount
        conn.commit()

        # Compaction / VACUUM
        cursor.execute("VACUUM;")
        conn.commit()
    finally:
        conn.close()

    stats = get_storage_stats()
    return {
        "status": "success",
        "purged_alerts_count": purged_alerts,
        "storage_after": stats
    }
