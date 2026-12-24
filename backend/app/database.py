import json
import logging
import os
import shutil
import sqlite3
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

logger = logging.getLogger("quarkpilot.db")

DATA_DIR = Path(os.environ.get("DATA_DIR", Path(__file__).resolve().parent.parent.parent / "data"))
DATA_DIR.mkdir(parents=True, exist_ok=True)
DB_PATH = DATA_DIR / "quarkpilot.db"


@contextmanager
def get_conn():
    conn = sqlite3.connect(str(DB_PATH), timeout=30)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_db():
    with get_conn() as conn:
        columns = {row[1] for row in conn.execute("PRAGMA table_info(transfer_logs)")}
        if columns and "quark302_queued" not in columns:
            backup = DB_PATH.with_name(f"{DB_PATH.name}.bak.302-{datetime.now():%Y%m%d-%H%M%S-%f}")
            os.close(os.open(backup, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600))
            dest = sqlite3.connect(backup)
            try:
                conn.backup(dest)
                if dest.execute("PRAGMA quick_check").fetchone()[0] != "ok":
                    raise RuntimeError("升级前数据库备份校验失败")
                logger.info("升级前数据库备份已校验 %s", backup.name)
            finally:
                dest.close()
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS app_settings (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS subscriptions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                original_title TEXT DEFAULT '',
                media_type TEXT NOT NULL DEFAULT 'tv',
                category TEXT NOT NULL DEFAULT 'tv',
                year TEXT DEFAULT '',
                poster_url TEXT DEFAULT '',
                douban_id TEXT DEFAULT '',
                tmdb_id INTEGER DEFAULT NULL,
                season INTEGER DEFAULT 1,
                total_episodes INTEGER DEFAULT 0,
                saved_episodes TEXT DEFAULT '[]',
                quality_prefer TEXT DEFAULT '4K,2160P,1080P',
                save_dir TEXT NOT NULL,
                bound_share_url TEXT DEFAULT '',
                bound_share_pwd TEXT DEFAULT '',
                schedule_cron TEXT DEFAULT '0 */4 * * *',
                next_air_date TEXT DEFAULT '',
                auto_rename INTEGER DEFAULT 0,
                enabled INTEGER DEFAULT 1,
                status TEXT DEFAULT 'active',
                last_checked_at TEXT DEFAULT '',
                last_result TEXT DEFAULT '',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS transfer_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                subscription_id INTEGER DEFAULT NULL,
                title TEXT NOT NULL,
                action TEXT NOT NULL,
                share_url TEXT DEFAULT '',
                save_dir TEXT DEFAULT '',
                files_count INTEGER DEFAULT 0,
                episodes TEXT DEFAULT '',
                smartstrm_triggered INTEGER DEFAULT 0,
                status TEXT NOT NULL,
                message TEXT DEFAULT '',
                created_at TEXT NOT NULL
            );
            """
        )
        if "quark302_queued" not in {row[1] for row in conn.execute("PRAGMA table_info(transfer_logs)")}:
            conn.execute("ALTER TABLE transfer_logs ADD COLUMN quark302_queued INTEGER DEFAULT 0")
    ensure_subscription_unique_indexes(allow_backup=True)


def find_subscription_conflicts(conn: sqlite3.Connection) -> Dict[str, List[Dict[str, Any]]]:
    conflicts: Dict[str, List[Dict[str, Any]]] = {
        "tmdb": [],
        "douban": [],
        "savedir": [],
    }
    queries = {
        "tmdb": """
            SELECT media_type, tmdb_id AS key_val, season, GROUP_CONCAT(id) AS ids, GROUP_CONCAT(title, ' / ') AS titles
            FROM subscriptions
            WHERE tmdb_id IS NOT NULL
            GROUP BY media_type, tmdb_id, season
            HAVING COUNT(*) > 1
        """,
        "douban": """
            SELECT media_type, douban_id AS key_val, season, GROUP_CONCAT(id) AS ids, GROUP_CONCAT(title, ' / ') AS titles
            FROM subscriptions
            WHERE douban_id != ''
            GROUP BY media_type, douban_id, season
            HAVING COUNT(*) > 1
        """,
        "savedir": """
            SELECT media_type, save_dir AS key_val, season, GROUP_CONCAT(id) AS ids, GROUP_CONCAT(title, ' / ') AS titles
            FROM subscriptions
            GROUP BY media_type, save_dir, season
            HAVING COUNT(*) > 1
        """,
    }
    for kind, sql in queries.items():
        for row in conn.execute(sql).fetchall():
            conflicts[kind].append(
                {
                    "media_type": row["media_type"],
                    "key": row["key_val"],
                    "season": row["season"],
                    "ids": [int(x) for x in str(row["ids"]).split(",") if x.isdigit()],
                    "titles": row["titles"],
                }
            )
    return conflicts


def _backup_db_once() -> str:
    if not DB_PATH.exists():
        return ""
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    backup_path = DB_PATH.with_name(f"{DB_PATH.name}.bak.{stamp}")
    shutil.copy2(str(DB_PATH), str(backup_path))
    return str(backup_path)


def get_subscription_conflicts_readonly() -> Dict[str, Any]:
    """Pure read-only inspection of subscription conflicts and active unique indexes (no writes, no backups)."""
    index_names = {
        "tmdb": "uq_sub_tmdb",
        "douban": "uq_sub_douban",
        "savedir": "uq_sub_savedir",
    }
    with get_conn() as conn:
        conflicts = find_subscription_conflicts(conn)
        has_any = any(conflicts[k] for k in conflicts)
        existing_idx = {
            r["name"]
            for r in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='index' AND tbl_name='subscriptions'"
            ).fetchall()
        }
        enforced = {k: (idx in existing_idx) for k, idx in index_names.items()}
        row = conn.execute(
            "SELECT value FROM app_settings WHERE key = 'subscription_index_status'"
        ).fetchone()
        backup_file = ""
        if row:
            try:
                backup_file = json.loads(row["value"]).get("backup_file", "")
            except Exception:
                pass
        return {
            "has_conflicts": has_any,
            "conflicts": conflicts,
            "enforced": enforced,
            "backup_file": backup_file,
        }


def ensure_subscription_unique_indexes(allow_backup: bool = False) -> Dict[str, Any]:
    """Safely create unique indexes on subscriptions without crashing legacy DBs that have historical duplicates."""
    index_sql = {
        "tmdb": """
            CREATE UNIQUE INDEX IF NOT EXISTS uq_sub_tmdb
                ON subscriptions(media_type, tmdb_id, season)
                WHERE tmdb_id IS NOT NULL
        """,
        "douban": """
            CREATE UNIQUE INDEX IF NOT EXISTS uq_sub_douban
                ON subscriptions(media_type, douban_id, season)
                WHERE douban_id != ''
        """,
        "savedir": """
            CREATE UNIQUE INDEX IF NOT EXISTS uq_sub_savedir
                ON subscriptions(media_type, save_dir, season)
        """,
    }
    backup_file = ""
    with get_conn() as conn:
        conflicts = find_subscription_conflicts(conn)
        has_any = any(conflicts[k] for k in conflicts)
        conflict_sig = json.dumps(conflicts, sort_keys=True, ensure_ascii=False)

        prev_status = {}
        row = conn.execute(
            "SELECT value FROM app_settings WHERE key = 'subscription_index_status'"
        ).fetchone()
        if row:
            try:
                prev_status = json.loads(row["value"])
            except Exception:
                prev_status = {}

        if has_any:
            prev_backup = prev_status.get("backup_file", "")
            prev_sig = prev_status.get("conflict_sig", "")
            if allow_backup and (not prev_backup or prev_sig != conflict_sig or not Path(prev_backup).exists()):
                backup_file = _backup_db_once()
                logger.warning(
                    "Detected legacy duplicate subscriptions (backup=%s): %s",
                    backup_file,
                    conflict_sig,
                )
            else:
                backup_file = prev_backup

        enforced = {}
        for kind, sql in index_sql.items():
            if not conflicts[kind]:
                conn.execute(sql)
                enforced[kind] = True
            else:
                enforced[kind] = False

        status_payload = {
            "has_conflicts": has_any,
            "conflicts": conflicts,
            "enforced": enforced,
            "backup_file": backup_file,
            "conflict_sig": conflict_sig,
        }
        conn.execute(
            """
            INSERT INTO app_settings (key, value, updated_at)
            VALUES ('subscription_index_status', ?, ?)
            ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at
            """,
            (json.dumps(status_payload, ensure_ascii=False), now_str()),
        )
        return status_payload


def now_str() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def add_log(
    title: str,
    action: str,
    status: str,
    message: str = "",
    subscription_id: Optional[int] = None,
    share_url: str = "",
    save_dir: str = "",
    files_count: int = 0,
    episodes: str = "",
    smartstrm_triggered: bool = False,
    quark302_queued: bool = False,
) -> int:
    with get_conn() as conn:
        cur = conn.execute(
            """
            INSERT INTO transfer_logs (
                subscription_id, title, action, share_url, save_dir,
                files_count, episodes, smartstrm_triggered, status, message, created_at, quark302_queued
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                subscription_id,
                title,
                action,
                share_url,
                save_dir,
                files_count,
                episodes,
                1 if smartstrm_triggered else 0,
                status,
                message,
                now_str(),
                int(quark302_queued),
            ),
        )
        return cur.lastrowid


def list_logs(limit: int = 100, subscription_id: Optional[int] = None) -> List[Dict[str, Any]]:
    with get_conn() as conn:
        if subscription_id is not None:
            rows = conn.execute(
                "SELECT * FROM transfer_logs WHERE subscription_id = ? ORDER BY id DESC LIMIT ?",
                (subscription_id, limit),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM transfer_logs ORDER BY id DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [dict(r) for r in rows]


def parse_json_list(val: Optional[str]) -> List[Any]:
    if not val:
        return []
    try:
        parsed = json.loads(val)
        return parsed if isinstance(parsed, list) else []
    except Exception:
        return []
