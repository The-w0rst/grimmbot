"""Local, read-only storage report. Never displays or exports save contents."""
from contextlib import closing
from pathlib import Path
import sqlite3


def storage_report(root):
    root = Path(root)
    config = root / "config"
    logs = root / "logs"
    summaries = []
    healthy = True
    for folder in (config, logs):
        try:
            files = [p for p in folder.rglob("*") if p.is_file() and not p.is_symlink()]
            size = sum(p.stat().st_size for p in files)
            summaries.append(f"{folder.name}: {len(files)} files, {size / (1024**2):.2f} MiB")
        except OSError:
            summaries.append(f"{folder.name}: size unavailable")
            healthy = False
    database = config / "campaigns.sqlite3"
    if not database.exists():
        summaries.append("Campaign database: not created yet.")
        return healthy, summaries
    try:
        with closing(sqlite3.connect(database.resolve().as_uri() + "?mode=ro", uri=True, timeout=2)) as db:
            checks = db.execute("PRAGMA quick_check").fetchall()
            good = checks == [("ok",)]
            summaries.append("Campaign integrity: " + ("OK" if good else "FAILED"))
            healthy = healthy and good
            existing = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            if "campaigns" in existing:
                count = db.execute("SELECT COUNT(*) FROM campaigns").fetchone()[0]
                summaries.append(f"Active campaign saves: {count}")
            full = 0
            if "campaign_checkpoints" in existing:
                full += db.execute("SELECT COUNT(*) FROM campaign_checkpoints").fetchone()[0]
            for table in ("campaign_completed_archive", "campaign_reset_archive"):
                if table in existing:
                    full += db.execute(f"SELECT COUNT(*) FROM {table} WHERE data LIKE '%\"version\"%'").fetchone()[0]
            summaries.append(f"Full recovery snapshots: {full}")
            free = db.execute("PRAGMA freelist_count").fetchone()[0] * db.execute("PRAGMA page_size").fetchone()[0]
            summaries.append(f"Reusable space inside campaign database: {free / (1024**2):.2f} MiB")
    except (sqlite3.Error, OSError):
        summaries.append("Campaign database: unable to verify (locked, inaccessible or invalid).")
        healthy = False
    return healthy, summaries
