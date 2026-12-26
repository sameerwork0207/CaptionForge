"""Local operator CLI and storage for the single-process hosted beta."""
from __future__ import annotations

import argparse
import hashlib
import json
import secrets
import sqlite3
import time
from contextlib import contextmanager
from pathlib import Path

from app.config import load_settings
from app.errors import CaptionForgeError

SESSION_SECONDS = 8 * 3600
COOKIE = "__Host-captionforge"


def digest(value: str) -> str:
    # Both credentials are independently generated 256-bit random tokens.
    return hashlib.sha256(value.encode()).hexdigest()


class Store:
    def __init__(self, path: Path):
        self.path = path
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        with self.connection() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS invites (
                    id TEXT PRIMARY KEY, hash TEXT UNIQUE, expires INTEGER NOT NULL);
                CREATE TABLE IF NOT EXISTS sessions (
                    hash TEXT PRIMARY KEY, owner TEXT REFERENCES invites ON DELETE CASCADE,
                    expires INTEGER NOT NULL);
                CREATE TABLE IF NOT EXISTS quota (
                    owner TEXT PRIMARY KEY, day INTEGER, used INTEGER);
                CREATE TABLE IF NOT EXISTS feedback (
                    expires INTEGER, usability INTEGER, accuracy INTEGER, bugs TEXT, wishes TEXT);
                CREATE TABLE IF NOT EXISTS totals (
                    name TEXT PRIMARY KEY, count INTEGER);
            """)
        path.chmod(0o600)

    @contextmanager
    def connection(self):
        db = sqlite3.connect(self.path, timeout=2)
        try:
            db.execute("PRAGMA foreign_keys=ON")
            db.execute("PRAGMA secure_delete=ON")
            with db:
                yield db
        finally:
            db.close()

    def issue(self, hours: int):
        owner, code = secrets.token_hex(16), secrets.token_urlsafe(32)
        with self.connection() as db:
            db.execute("INSERT INTO invites VALUES (?,?,?)",
                       (owner, digest(code), int(time.time()) + hours * 3600))
        return owner, code

    def revoke(self, owner: str):
        with self.connection() as db:
            return db.execute("DELETE FROM invites WHERE id=?", (owner,)).rowcount

    def login(self, code: str):
        now = int(time.time())
        with self.connection() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT id, expires FROM invites WHERE hash=? AND expires>?",
                             (digest(code), now)).fetchone()
            if not row:
                raise CaptionForgeError("Invalid or expired invitation.", code="invalid_invite",
                                        http_status=401)
            owner, expiry = row
            token = secrets.token_urlsafe(32)
            lifetime = min(expiry - now, SESSION_SECONDS)
            db.execute("DELETE FROM sessions WHERE owner=?", (owner,))
            db.execute("INSERT INTO sessions VALUES (?,?,?)", (digest(token), owner, now + lifetime))
            return token, lifetime

    def owner(self, token: str):
        now = int(time.time())
        with self.connection() as db:
            row = db.execute("""SELECT owner FROM sessions JOIN invites ON owner=id
                WHERE sessions.hash=? AND sessions.expires>? AND invites.expires>?""",
                             (digest(token), now, now)).fetchone()
            return row[0] if row else None

    def exhausted(self, owner: str, limit: int):
        with self.connection() as db:
            return db.execute("SELECT 1 FROM quota WHERE owner=? AND day=? AND used>=?",
                              (owner, int(time.time() // 86400), limit)).fetchone() is not None

    def claim(self, owner: str, limit: int):
        day = int(time.time() // 86400)
        with self.connection() as db:
            changed = db.execute("""INSERT INTO quota VALUES (?, ?, 1)
                ON CONFLICT(owner) DO UPDATE SET day=excluded.day,
                    used=CASE WHEN day=excluded.day THEN used+1 ELSE 1 END
                WHERE day<>excluded.day OR used<?""", (owner, day, limit)).rowcount
            if not changed:
                raise CaptionForgeError("Daily limit reached. Try again after midnight UTC.",
                                        code="daily_limit", http_status=429)
            db.execute("""INSERT INTO totals VALUES ('accepted',1)
                ON CONFLICT(name) DO UPDATE SET count=count+1""")

    def cleanup(self):
        now = int(time.time())
        with self.connection() as db:
            for table in ("sessions", "invites", "feedback"):
                db.execute(f"DELETE FROM {table} WHERE expires<=?", (now,))
            db.execute("DELETE FROM quota WHERE day<?", (now // 86400,))


def main():
    parser = argparse.ArgumentParser(description="Manage CaptionForge beta invitations")
    sub = parser.add_subparsers(required=True, dest="command")
    sub.add_parser("issue").add_argument("--hours", type=int, default=168)
    sub.add_parser("revoke").add_argument("owner")
    sub.add_parser("stats")
    sub.add_parser("feedback")
    args = parser.parse_args()
    cfg = load_settings()
    if not cfg.beta_db:
        parser.error("Beta mode is required")
    store = Store(cfg.beta_db)
    store.cleanup()
    if args.command == "issue":
        if not 1 <= args.hours <= 24 * 30:
            parser.error("Choose 1 to 720 hours")
        owner, code = store.issue(args.hours)
        print(f"Revoke ID {owner}\nInvite {code}")
    elif args.command == "revoke":
        if not store.revoke(args.owner):
            parser.error("Unknown or expired ID")
    else:
        with store.connection() as db:
            if args.command == "stats":
                print(json.dumps(dict(
                    accepted=db.execute("SELECT coalesce(sum(count),0) FROM totals").fetchone()[0],
                    active_invites=db.execute("SELECT count(*) FROM invites").fetchone()[0],
                    testers_today=db.execute("SELECT count(*) FROM quota").fetchone()[0],
                    feedback_last_week=db.execute("SELECT count(*) FROM feedback").fetchone()[0])))
            else:
                db.row_factory = sqlite3.Row
                for row in db.execute("SELECT usability,accuracy,bugs,wishes FROM feedback"):
                    print(json.dumps(dict(row)))


if __name__ == "__main__":
    main()
