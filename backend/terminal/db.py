"""SQLite (WAL) persistence. One process, one node. All statements are parameterised."""
from __future__ import annotations

import json
import sqlite3
import threading
from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from .util import clean, iso, utcnow

MIGRATIONS: list[str] = [
    """
    CREATE TABLE users(id INTEGER PRIMARY KEY, username TEXT UNIQUE NOT NULL COLLATE NOCASE, pw_hash TEXT NOT NULL,
      role TEXT NOT NULL CHECK(role IN('analyst','trainer','admin')), active INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL);
    CREATE TABLE sessions(token_hash TEXT PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE, expires_at TEXT NOT NULL);
    CREATE TABLE login_failures(username TEXT NOT NULL COLLATE NOCASE, at TEXT NOT NULL);
    CREATE TABLE audit_log(id INTEGER PRIMARY KEY, at TEXT NOT NULL, user TEXT, action TEXT NOT NULL, detail TEXT);
    CREATE TRIGGER audit_no_update BEFORE UPDATE ON audit_log BEGIN SELECT RAISE(ABORT,'audit log is append-only'); END;
    CREATE TRIGGER audit_no_delete BEFORE DELETE ON audit_log BEGIN SELECT RAISE(ABORT,'audit log is append-only'); END;

    CREATE TABLE equities(symbol TEXT PRIMARY KEY, name TEXT NOT NULL, isin TEXT, sector TEXT, industry TEXT, aliases TEXT, adr TEXT, source TEXT, updated_at TEXT);
    CREATE TABLE contracts(contract_id TEXT PRIMARY KEY, underlying TEXT NOT NULL, kind TEXT NOT NULL CHECK(kind IN('future','option')),
      expiry TEXT NOT NULL, strike REAL, option_type TEXT, close REAL, settle REAL, underlying_price REAL, open_interest REAL, oi_change REAL,
      volume REAL, lot_size INTEGER, trade_date TEXT NOT NULL, name TEXT);
    CREATE INDEX ix_contracts ON contracts(underlying, kind, expiry, strike);
    CREATE TABLE bonds(isin TEXT PRIMARY KEY, issuer TEXT NOT NULL, symbol TEXT, name TEXT NOT NULL, coupon_pct REAL NOT NULL, coupon_freq INTEGER NOT NULL,
      maturity TEXT NOT NULL, face_value REAL NOT NULL, clean_price REAL NOT NULL, price_date TEXT NOT NULL, rating TEXT, day_count TEXT NOT NULL, source TEXT);
    CREATE INDEX ix_bonds ON bonds(symbol);

    CREATE TABLE articles(id TEXT PRIMARY KEY, title TEXT NOT NULL, summary TEXT, url TEXT, publisher TEXT, published_at TEXT NOT NULL,
      first_seen_at TEXT NOT NULL, provider TEXT NOT NULL, simulated INTEGER NOT NULL DEFAULT 0);
    CREATE INDEX ix_articles_pub ON articles(published_at);
    CREATE TABLE article_links(article_id TEXT NOT NULL REFERENCES articles(id) ON DELETE CASCADE, symbol TEXT NOT NULL, scope TEXT NOT NULL,
      relevance REAL NOT NULL, category TEXT NOT NULL, about TEXT, PRIMARY KEY(article_id, symbol));
    CREATE INDEX ix_links ON article_links(symbol, scope);
    CREATE TABLE sentiment(article_id TEXT NOT NULL REFERENCES articles(id) ON DELETE CASCADE, model TEXT NOT NULL, score REAL NOT NULL,
      confidence REAL NOT NULL, detail TEXT, scored_at TEXT NOT NULL, PRIMARY KEY(article_id, model));

    CREATE TABLE forecasts(id INTEGER PRIMARY KEY, symbol TEXT NOT NULL, kind TEXT NOT NULL, origin_date TEXT NOT NULL, horizon INTEGER NOT NULL,
      forecast REAL NOT NULL, model TEXT NOT NULL, simulated INTEGER NOT NULL DEFAULT 0, created_at TEXT NOT NULL,
      realised REAL, resolved_at TEXT, UNIQUE(symbol, kind, origin_date, horizon, simulated));
    CREATE TABLE recommendations(id INTEGER PRIMARY KEY, symbol TEXT NOT NULL, user TEXT, created_at TEXT NOT NULL, action TEXT NOT NULL,
      payload TEXT NOT NULL, simulated INTEGER NOT NULL DEFAULT 0);
    CREATE TABLE positions(user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE, symbol TEXT NOT NULL, quantity REAL NOT NULL, avg_price REAL NOT NULL,
      PRIMARY KEY(user_id, symbol));

    CREATE TABLE uploads(id INTEGER PRIMARY KEY, filename TEXT NOT NULL, sha256 TEXT NOT NULL UNIQUE, uploaded_by TEXT NOT NULL, uploaded_at TEXT NOT NULL,
      extraction TEXT NOT NULL, status TEXT NOT NULL);
    CREATE TABLE models(id INTEGER PRIMARY KEY, engine TEXT NOT NULL, params TEXT NOT NULL, metrics TEXT NOT NULL, status TEXT NOT NULL
      CHECK(status IN('challenger','champion','retired','rejected')), trained_by TEXT NOT NULL, trained_at TEXT NOT NULL,
      approved_by TEXT, approved_at TEXT, upload_ids TEXT);
    CREATE UNIQUE INDEX ux_champion ON models(engine) WHERE status='champion';
    """,
]


class Database:
    def __init__(self, path: Path | str):
        self.path = str(path)
        self._local = threading.local()
        self._migrate()

    @property
    def conn(self) -> sqlite3.Connection:
        c = getattr(self._local, "c", None)
        if c is None:
            c = sqlite3.connect(self.path, timeout=30, isolation_level=None)
            c.row_factory = sqlite3.Row
            for p in ("journal_mode=WAL", "foreign_keys=ON", "synchronous=NORMAL", "busy_timeout=30000"):
                c.execute(f"PRAGMA {p}")
            self._local.c = c
        return c

    @contextmanager
    def tx(self) -> Iterator[sqlite3.Connection]:
        c = self.conn
        c.execute("BEGIN IMMEDIATE")
        try:
            yield c
        except BaseException:
            c.execute("ROLLBACK")
            raise
        c.execute("COMMIT")

    def _migrate(self) -> None:
        c = self.conn
        v = c.execute("PRAGMA user_version").fetchone()[0]
        for i, sql in enumerate(MIGRATIONS[v:], start=v + 1):
            c.executescript(f"BEGIN; {sql}; PRAGMA user_version={i}; COMMIT;")

    def all(self, sql: str, args: Iterable[Any] = ()) -> list[dict]:
        return [dict(r) for r in self.conn.execute(sql, tuple(args)).fetchall()]

    def one(self, sql: str, args: Iterable[Any] = ()) -> dict | None:
        r = self.conn.execute(sql, tuple(args)).fetchone()
        return dict(r) if r else None

    def run(self, sql: str, args: Iterable[Any] = ()) -> int:
        cur = self.conn.execute(sql, tuple(args))
        return cur.lastrowid or 0

    def audit(self, user: str | None, action: str, /, **detail: Any) -> None:
        self.run("INSERT INTO audit_log(at,user,action,detail) VALUES(?,?,?,?)",
                 (iso(utcnow()), user, action, json.dumps(clean(detail))))
