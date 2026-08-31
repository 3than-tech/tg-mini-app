import sqlite3
import time
import logging

import config

logger = logging.getLogger(__name__)

_BUSY_TIMEOUT_MS = 30000


def _resolve_path(db_name: str) -> str:
    if db_name in config.DB_FILES:
        return config.DB_FILES[db_name]
    key = db_name[:-3] if db_name.endswith('.db') else db_name
    if key in config.DB_FILES:
        return config.DB_FILES[key]
    import os
    if os.path.isabs(db_name):
        return db_name
    return os.path.join(config.DATA_DIR, db_name if db_name.endswith('.db') else db_name + '.db')


def get_connection(db_name: str, timeout: float = 30.0) -> sqlite3.Connection:
    path = _resolve_path(db_name)
    conn = sqlite3.connect(path, timeout=timeout, check_same_thread=False)
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA synchronous=NORMAL")
    conn.execute(f"PRAGMA busy_timeout={_BUSY_TIMEOUT_MS}")
    conn.execute("PRAGMA foreign_keys=ON")
    conn.execute("PRAGMA cache_size=-20000")
    conn.execute("PRAGMA temp_store=MEMORY")
    return conn


def execute_with_retry(db_name: str, sql: str, params=(), retries: int = 3, delay: float = 0.3):
    last_exc = None
    for attempt in range(retries):
        conn = get_connection(db_name)
        try:
            c = conn.cursor()
            c.execute(sql, params)
            conn.commit()
            return c.lastrowid, c.rowcount
        except sqlite3.OperationalError as e:
            last_exc = e
            conn.rollback()
            logger.warning("DB locked, retry %s/%s for %s: %s", attempt + 1, retries, db_name, e)
            time.sleep(delay * (attempt + 1))
        finally:
            conn.close()
    raise last_exc
