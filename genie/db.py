"""Transaction boundaries and opaque, revocable credentials."""

import hashlib
import json
import os
import secrets
import sqlite3
import time
from contextlib import contextmanager
from pathlib import Path

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from dotenv import load_dotenv

from .models import Profile

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")
DB = Path(os.getenv("TWIGGY_DB", str(ROOT / "runtime" / "twiggy.sqlite3")))
PH = PasswordHasher(time_cost=3, memory_cost=32768, parallelism=1)
DUMMY = PH.hash(secrets.token_urlsafe())
TTL = int(os.getenv("SESSION_SECONDS", "604800"))
DDL = """
CREATE TABLE IF NOT EXISTS users(
 id TEXT PRIMARY KEY, email TEXT UNIQUE, password TEXT, profile TEXT NOT NULL,
 created REAL NOT NULL, cart TEXT NOT NULL DEFAULT '{}',
 rules TEXT NOT NULL DEFAULT '{}', version INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS sessions(
 digest TEXT PRIMARY KEY, uid TEXT NOT NULL REFERENCES users ON DELETE CASCADE,
 until REAL NOT NULL, dialogue TEXT NOT NULL DEFAULT '{}');
CREATE INDEX IF NOT EXISTS sessions_user ON sessions(uid);
CREATE TABLE IF NOT EXISTS previews(
 uid TEXT PRIMARY KEY REFERENCES users ON DELETE CASCADE, digest TEXT UNIQUE NOT NULL,
 snapshot TEXT NOT NULL, until REAL NOT NULL, stage INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS orders(
 id TEXT PRIMARY KEY, uid TEXT NOT NULL REFERENCES users ON DELETE CASCADE,
 snapshot TEXT NOT NULL, placed REAL NOT NULL, step REAL NOT NULL,
 cancelled INTEGER NOT NULL DEFAULT 0);
CREATE INDEX IF NOT EXISTS user_order_time ON orders(uid,placed DESC);
CREATE TABLE IF NOT EXISTS invites(
 uid TEXT PRIMARY KEY REFERENCES users ON DELETE CASCADE,
 digest TEXT UNIQUE NOT NULL, until REAL NOT NULL);
"""


def initialize():
    DB.parent.mkdir(exist_ok=True, parents=True)
    with connection() as c:
        c.execute("PRAGMA journal_mode=WAL")
        c.executescript(DDL)
        now = time.time()
        for table in ("sessions", "previews", "invites"):
            c.execute(f"DELETE FROM {table} WHERE until<=?", (now,))
        c.execute(
            "DELETE FROM users WHERE email IS NULL AND created < ? AND NOT EXISTS (SELECT 1 FROM sessions WHERE uid=users.id)",
            (now - TTL,),
        )


@contextmanager
def connection(write=False):
    c = sqlite3.connect(DB, timeout=10, isolation_level=None)
    c.row_factory = sqlite3.Row
    try:
        c.execute("PRAGMA foreign_keys=ON")
        if write:
            c.execute("BEGIN IMMEDIATE")
        yield c
        c.commit()
    except BaseException:
        c.rollback()
        raise
    finally:
        c.close()


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def secret():
    return secrets.token_urlsafe(32)


def uid():
    return secrets.token_hex(12)


def dumps(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"))


class Problem(Exception):
    def __init__(self, code, message, status=409):
        self.code, self.message, self.status = code, message, status
        super().__init__(message)


def issue(c, user):
    token = secret()
    c.execute(
        "INSERT INTO sessions(digest,uid,until) VALUES(?,?,?)",
        (digest(token), user, time.time() + TTL),
    )
    return token


def register(profile: Profile, email=None, password=None):
    hashed = PH.hash(password) if password else None
    user = uid()
    with connection(True) as c:
        try:
            c.execute(
                "INSERT INTO users(id,email,password,profile,created) VALUES(?,?,?,?,?)",
                (user, email, hashed, profile.model_dump_json(), time.time()),
            )
        except sqlite3.IntegrityError:
            raise Problem("SIGNUP_FAILED", "Account unavailable. Try signing in.")
        return issue(c, user)


def login(email, password):
    with connection() as c:
        row = c.execute(
            "SELECT id,password FROM users WHERE email=?", (email,)
        ).fetchone()
    try:
        PH.verify(row["password"] if row else DUMMY, password)
    except VerifyMismatchError:
        raise Problem("BAD_LOGIN", "Invalid email or password.", 401)
    if not row:
        raise Problem("BAD_LOGIN", "Invalid email or password.", 401)
    with connection(True) as c:
        return issue(c, row["id"])


def identity(header):
    scheme, _, token = (header or "").partition(" ")
    if scheme.lower() == "bearer" and 0 < len(token) < 160:
        with connection() as c:
            row = c.execute(
                "SELECT uid FROM sessions WHERE digest=? AND until>?",
                (digest(token), time.time()),
            ).fetchone()
            if row:
                return row["uid"], token
    raise Problem("UNAUTHORIZED", "A valid bearer token is required.", 401)


def dialogue(token, value=None):
    key = digest(token)
    with connection(value is not None) as c:
        if value is not None:
            c.execute(
                "UPDATE sessions SET dialogue=? WHERE digest=?", (dumps(value), key)
            )
        else:
            row = c.execute(
                "SELECT dialogue FROM sessions WHERE digest=? AND until>?",
                (key, time.time()),
            ).fetchone()
            if row:
                return json.loads(row[0])
            raise Problem("UNAUTHORIZED", "Session expired.", 401)
