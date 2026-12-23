"""
SQLite persistence layer (`chain.db`) for the Tamper-Evident Log Integrity System.

Manages four tables:
  - `blocks`: Local hash-chain blocks plus off-chain sync status (`anchored`, `tx_hash`, etc.).
  - `blocks_backup`: Automatic snapshot taken after each legitimate add/anchor/reset so
    the Tamper Simulator's "Restore from backup" action can cleanly undo simulated attacks.
  - `verification_history`: Audit log of every integrity verification run.
  - `meta`: Persistent application settings (Ganache RPC URL, selected account, difficulty).
"""

from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator, Optional

from blockchain import Block, VerificationResult

DEFAULT_DB_PATH = str(Path(__file__).resolve().parent / "chain.db")


@contextmanager
def get_connection(db_path: str = DEFAULT_DB_PATH) -> Iterator[sqlite3.Connection]:
    """Open a SQLite connection with Row factory and commit/rollback safety."""
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db(db_path: str = DEFAULT_DB_PATH) -> None:
    """Create all required SQLite tables if they do not already exist."""
    with get_connection(db_path) as conn:
        cur = conn.cursor()

        block_columns_sql = """
            idx INTEGER PRIMARY KEY,
            timestamp TEXT NOT NULL,
            source TEXT NOT NULL,
            level TEXT NOT NULL,
            user TEXT NOT NULL,
            message TEXT NOT NULL,
            previous_hash TEXT NOT NULL,
            nonce INTEGER NOT NULL,
            hash TEXT NOT NULL,
            anchored INTEGER NOT NULL DEFAULT 0,
            tx_hash TEXT,
            eth_block_number INTEGER,
            gas_used INTEGER
        """

        cur.execute(f"CREATE TABLE IF NOT EXISTS blocks ({block_columns_sql})")
        cur.execute(f"CREATE TABLE IF NOT EXISTS blocks_backup ({block_columns_sql})")

        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS verification_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                verified_at TEXT NOT NULL,
                status TEXT NOT NULL,
                first_broken_block INTEGER,
                failed_checks TEXT NOT NULL,
                details_json TEXT NOT NULL,
                on_chain_checked INTEGER NOT NULL DEFAULT 0
            )
            """
        )

        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS meta (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            )
            """
        )


def get_meta(
    key: str, default: Optional[str] = None, db_path: str = DEFAULT_DB_PATH
) -> Optional[str]:
    """Read a persisted configuration value from the `meta` table."""
    init_db(db_path)
    with get_connection(db_path) as conn:
        row = conn.execute(
            "SELECT value FROM meta WHERE key = ?", (key,)
        ).fetchone()
        return str(row["value"]) if row is not None else default


def set_meta(key: str, value: Any, db_path: str = DEFAULT_DB_PATH) -> None:
    """Insert or update a configuration key-value pair in the `meta` table."""
    init_db(db_path)
    with get_connection(db_path) as conn:
        conn.execute(
            """
            INSERT INTO meta (key, value) VALUES (?, ?)
            ON CONFLICT(key) DO UPDATE SET value = excluded.value
            """,
            (key, str(value)),
        )


def save_block(
    block: Block,
    anchored: bool = False,
    tx_hash: Optional[str] = None,
    eth_block_number: Optional[int] = None,
    gas_used: Optional[int] = None,
    db_path: str = DEFAULT_DB_PATH,
) -> None:
    """Persist a block and its anchoring status into the `blocks` table."""
    init_db(db_path)
    with get_connection(db_path) as conn:
        conn.execute(
            """
            INSERT OR REPLACE INTO blocks (
                idx, timestamp, source, level, user, message,
                previous_hash, nonce, hash, anchored, tx_hash,
                eth_block_number, gas_used
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                block.index,
                block.timestamp,
                block.log_data.get("source", ""),
                block.log_data.get("level", ""),
                block.log_data.get("user", ""),
                block.log_data.get("message", ""),
                block.previous_hash,
                block.nonce,
                block.hash,
                1 if anchored else 0,
                tx_hash,
                eth_block_number,
                gas_used,
            ),
        )


def update_block_anchor(
    index: int,
    anchored: bool,
    tx_hash: Optional[str],
    eth_block_number: Optional[int],
    gas_used: Optional[int],
    db_path: str = DEFAULT_DB_PATH,
) -> None:
    """Update on-chain anchoring columns for an existing local block."""
    init_db(db_path)
    with get_connection(db_path) as conn:
        conn.execute(
            """
            UPDATE blocks
            SET anchored = ?, tx_hash = ?, eth_block_number = ?, gas_used = ?
            WHERE idx = ?
            """,
            (1 if anchored else 0, tx_hash, eth_block_number, gas_used, index),
        )


def load_blocks(
    db_path: str = DEFAULT_DB_PATH,
) -> tuple[list[Block], list[dict[str, Any]], list[str]]:
    """Load all local blocks ordered by `idx`.

    Returns:
        (blocks, row_metadata_list, warnings)
        Malformed or corrupted rows are skipped safely with descriptive warnings
        so the UI never crashes with a raw traceback.
    """
    init_db(db_path)
    blocks: list[Block] = []
    meta_rows: list[dict[str, Any]] = []
    warnings: list[str] = []

    try:
        with get_connection(db_path) as conn:
            rows = conn.execute(
                "SELECT * FROM blocks ORDER BY idx ASC"
            ).fetchall()
    except sqlite3.DatabaseError as exc:
        return [], [], [f"SQLite read error in blocks table: {exc}"]

    for row in rows:
        try:
            idx = int(row["idx"])
            nonce = int(row["nonce"])
            block = Block(
                index=idx,
                timestamp=str(row["timestamp"]),
                log_data={
                    "source": str(row["source"]),
                    "level": str(row["level"]),
                    "user": str(row["user"]),
                    "message": str(row["message"]),
                },
                previous_hash=str(row["previous_hash"]),
                nonce=nonce,
                hash=str(row["hash"]),
            )
            blocks.append(block)
            meta_rows.append(
                {
                    "index": idx,
                    "anchored": bool(row["anchored"]),
                    "tx_hash": row["tx_hash"],
                    "eth_block_number": row["eth_block_number"],
                    "gas_used": row["gas_used"],
                }
            )
        except (TypeError, ValueError, KeyError) as exc:
            warnings.append(f"Skipped corrupted database row: {exc}")

    return blocks, meta_rows, warnings


def get_unanchored_blocks(db_path: str = DEFAULT_DB_PATH) -> list[Block]:
    """Return all blocks where `anchored = 0`, ordered by `idx` ascending."""
    blocks, meta_rows, _ = load_blocks(db_path)
    return [
        blk for blk, meta in zip(blocks, meta_rows) if not meta.get("anchored", False)
    ]


def create_backup(db_path: str = DEFAULT_DB_PATH) -> int:
    """Snapshot the current `blocks` table into `blocks_backup`."""
    init_db(db_path)
    with get_connection(db_path) as conn:
        conn.execute("DELETE FROM blocks_backup")
        conn.execute("INSERT INTO blocks_backup SELECT * FROM blocks")
        count_row = conn.execute("SELECT COUNT(*) AS cnt FROM blocks_backup").fetchone()
        return int(count_row["cnt"]) if count_row else 0


def has_backup(db_path: str = DEFAULT_DB_PATH) -> bool:
    """Return True if at least one block exists in `blocks_backup`."""
    init_db(db_path)
    with get_connection(db_path) as conn:
        row = conn.execute("SELECT COUNT(*) AS cnt FROM blocks_backup").fetchone()
        return bool(row and int(row["cnt"]) > 0)


def restore_from_backup(db_path: str = DEFAULT_DB_PATH) -> int:
    """Restore `blocks` from `blocks_backup` and return restored block count."""
    init_db(db_path)
    with get_connection(db_path) as conn:
        count_row = conn.execute("SELECT COUNT(*) AS cnt FROM blocks_backup").fetchone()
        count = int(count_row["cnt"]) if count_row else 0
        if count == 0:
            return 0
        conn.execute("DELETE FROM blocks")
        conn.execute("INSERT INTO blocks SELECT * FROM blocks_backup")
        return count


def clear_all_blocks(db_path: str = DEFAULT_DB_PATH) -> None:
    """Delete all records from `blocks` and `blocks_backup` (used for demo reset)."""
    init_db(db_path)
    with get_connection(db_path) as conn:
        conn.execute("DELETE FROM blocks")
        conn.execute("DELETE FROM blocks_backup")


def save_verification_result(
    result: VerificationResult, db_path: str = DEFAULT_DB_PATH
) -> None:
    """Store a verification run summary in `verification_history`."""
    init_db(db_path)
    if result.issues:
        unique_checks: list[str] = []
        for issue in result.issues:
            if issue.check_failed not in unique_checks:
                unique_checks.append(issue.check_failed)
        failed_checks_str = ", ".join(unique_checks)
    else:
        failed_checks_str = "None"

    with get_connection(db_path) as conn:
        conn.execute(
            """
            INSERT INTO verification_history (
                verified_at, status, first_broken_block,
                failed_checks, details_json, on_chain_checked
            ) VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                result.verified_at,
                result.status,
                result.first_broken_block,
                failed_checks_str,
                json.dumps(result.to_dict()),
                1 if result.on_chain_checked else 0,
            ),
        )


def load_verification_history(
    limit: int = 50, db_path: str = DEFAULT_DB_PATH
) -> list[dict[str, Any]]:
    """Fetch recent verification history rows, newest first."""
    init_db(db_path)
    with get_connection(db_path) as conn:
        rows = conn.execute(
            """
            SELECT id, verified_at, status, first_broken_block,
                   failed_checks, details_json, on_chain_checked
            FROM verification_history
            ORDER BY id DESC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()
    return [dict(r) for r in rows]


def clear_verification_history(db_path: str = DEFAULT_DB_PATH) -> None:
    """Clear all rows in `verification_history`."""
    init_db(db_path)
    with get_connection(db_path) as conn:
        conn.execute("DELETE FROM verification_history")


# ---------------------------------------------------------------------------
# Direct-SQLite Tamper Simulation Helpers (intentionally bypass app & chain)
# ---------------------------------------------------------------------------


def tamper_edit_message(
    index: int, new_message: str, db_path: str = DEFAULT_DB_PATH
) -> bool:
    """Simulate a simple attacker modifying a log message directly in SQLite."""
    init_db(db_path)
    with get_connection(db_path) as conn:
        cur = conn.execute(
            "UPDATE blocks SET message = ? WHERE idx = ?",
            (new_message, index),
        )
        return cur.rowcount > 0


def tamper_delete_block(index: int, db_path: str = DEFAULT_DB_PATH) -> bool:
    """Simulate an attacker deleting a block directly from SQLite."""
    init_db(db_path)
    with get_connection(db_path) as conn:
        cur = conn.execute("DELETE FROM blocks WHERE idx = ?", (index,))
        return cur.rowcount > 0


def tamper_delete_tail(count: int, db_path: str = DEFAULT_DB_PATH) -> int:
    """Simulate an attacker deleting the last `count` block(s) from SQLite."""
    if count <= 0:
        return 0
    init_db(db_path)
    with get_connection(db_path) as conn:
        rows = conn.execute(
            "SELECT idx FROM blocks ORDER BY idx DESC LIMIT ?", (count,)
        ).fetchall()
        if not rows:
            return 0
        indices = [int(r["idx"]) for r in rows]
        placeholders = ",".join("?" for _ in indices)
        cur = conn.execute(
            f"DELETE FROM blocks WHERE idx IN ({placeholders})", indices
        )
        return cur.rowcount


def tamper_rewrite_chain(
    blocks: list[Block], db_path: str = DEFAULT_DB_PATH
) -> None:
    """Write re-mined blocks back to SQLite (simulates sophisticated attack)."""
    init_db(db_path)
    with get_connection(db_path) as conn:
        for blk in blocks:
            conn.execute(
                """
                UPDATE blocks
                SET message = ?, previous_hash = ?, nonce = ?, hash = ?
                WHERE idx = ?
                """,
                (
                    blk.log_data.get("message", ""),
                    blk.previous_hash,
                    blk.nonce,
                    blk.hash,
                    blk.index,
                ),
            )
