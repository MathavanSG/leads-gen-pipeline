import sqlite3
from contextlib import contextmanager
from pathlib import Path

from storage.models import Lead

_SCHEMA = """
CREATE TABLE IF NOT EXISTS leads (
    id          TEXT PRIMARY KEY,
    source      TEXT NOT NULL,
    name        TEXT NOT NULL,
    category    TEXT,
    address     TEXT,
    city        TEXT,
    country     TEXT,
    phone       TEXT,
    email       TEXT,
    raw_website TEXT,
    lat         REAL,
    lon         REAL,
    fetched_at  TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS run_log (
    run_id        TEXT PRIMARY KEY,
    city          TEXT,
    radius        REAL,
    categories    TEXT,
    started_at    TEXT,
    finished_at   TEXT,
    leads_fetched INTEGER DEFAULT 0
);
"""


class Database:
    def __init__(self, db_path: str):
        Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        self.db_path = db_path
        with self._conn() as conn:
            conn.executescript(_SCHEMA)
        self._migrate()

    def _migrate(self):
        # Safe migration: add email column to existing DBs that predate it
        with self._conn() as conn:
            try:
                conn.execute("ALTER TABLE leads ADD COLUMN email TEXT")
            except sqlite3.OperationalError:
                pass  # column already exists

    @contextmanager
    def _conn(self):
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def exists(self, lead_id: str) -> bool:
        with self._conn() as conn:
            row = conn.execute("SELECT id FROM leads WHERE id = ?", (lead_id,)).fetchone()
            return row is not None

    def get(self, lead_id: str) -> dict | None:
        with self._conn() as conn:
            row = conn.execute("SELECT * FROM leads WHERE id = ?", (lead_id,)).fetchone()
            return dict(row) if row else None

    def insert(self, lead: Lead):
        with self._conn() as conn:
            conn.execute(
                """INSERT INTO leads
                   (id, source, name, category, address, city, country,
                    phone, email, raw_website, lat, lon, fetched_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    lead.id, lead.source, lead.name, lead.category,
                    lead.address, lead.city, lead.country,
                    lead.phone, lead.email, lead.raw_website,
                    lead.lat, lead.lon, lead.fetched_at,
                ),
            )

    def merge(self, lead_id: str, phone: str | None, email: str | None,
              raw_website: str | None, lat: float | None, lon: float | None):
        existing = self.get(lead_id)
        if not existing:
            return
        updates: dict = {}
        if existing["phone"] is None and phone:
            updates["phone"] = phone
        if existing["email"] is None and email:
            updates["email"] = email
        if existing["raw_website"] is None and raw_website:
            updates["raw_website"] = raw_website
        if existing["lat"] is None and lat is not None:
            updates["lat"] = lat
        if existing["lon"] is None and lon is not None:
            updates["lon"] = lon
        if not updates:
            return
        cols = ", ".join(f"{k} = ?" for k in updates)
        with self._conn() as conn:
            conn.execute(
                f"UPDATE leads SET {cols} WHERE id = ?",
                [*updates.values(), lead_id],
            )

    def get_all_for_city(self, city_fragment: str, categories: list[str] | None = None) -> list[dict]:
        query = "SELECT * FROM leads WHERE lower(city) LIKE lower(?)"
        params = [f"%{city_fragment}%"]
        
        if categories:
            placeholders = ", ".join("?" for _ in categories)
            query += f" AND category IN ({placeholders})"
            params.extend(categories)
            
        with self._conn() as conn:
            rows = conn.execute(query, params).fetchall()
            return [dict(r) for r in rows]

    def get_all(self) -> list[dict]:
        with self._conn() as conn:
            return [dict(r) for r in conn.execute("SELECT * FROM leads").fetchall()]

    def count(self) -> int:
        with self._conn() as conn:
            return conn.execute("SELECT count(*) FROM leads").fetchone()[0]

    def log_run_start(self, run_id: str, city: str, radius: float,
                      categories: list[str], started_at: str):
        with self._conn() as conn:
            conn.execute(
                """INSERT OR REPLACE INTO run_log
                   (run_id, city, radius, categories, started_at)
                   VALUES (?, ?, ?, ?, ?)""",
                (run_id, city, radius, ",".join(categories), started_at),
            )

    def log_run_finish(self, run_id: str, finished_at: str, leads_fetched: int):
        with self._conn() as conn:
            conn.execute(
                "UPDATE run_log SET finished_at = ?, leads_fetched = ? WHERE run_id = ?",
                (finished_at, leads_fetched, run_id),
            )
