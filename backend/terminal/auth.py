"""Password login with opaque server-side sessions. Only the SHA-256 of a session token is stored."""
from __future__ import annotations

import hashlib
import hmac
import secrets
import threading
import time
from datetime import timedelta

from argon2 import PasswordHasher
from argon2.exceptions import Argon2Error, InvalidHashError

from .config import Settings
from .db import Database
from .util import InvalidInput, NotPermitted, TerminalError, iso, utcnow

ROLES = {"analyst": 0, "trainer": 1, "admin": 2}


class AuthError(TerminalError):
    status, code = 401, "unauthenticated"


class Auth:
    def __init__(self, db: Database, s: Settings):
        self.db, self.s, self.ph = db, s, PasswordHasher()
        self._dummy = self.ph.hash(secrets.token_hex(8))  # equalises timing for unknown users

    def create_user(self, username: str, password: str, role: str = "analyst") -> None:
        if role not in ROLES:
            raise InvalidInput(f"Unknown role: {role}")
        if len(password) < 12:
            raise InvalidInput("Password must have at least 12 characters")
        if not username.strip() or len(username) > 64:
            raise InvalidInput("Username must have 1 to 64 characters")
        if self.db.one("SELECT 1 FROM users WHERE username=?", (username,)):
            raise InvalidInput("That user already exists")
        self.db.run("INSERT INTO users(username,pw_hash,role,created_at) VALUES(?,?,?,?)",
                    (username.strip(), self.ph.hash(password), role, iso(utcnow())))
        self.db.audit(None, "user.create", username=username, role=role)

    def login(self, username: str, password: str) -> tuple[str, dict]:
        since = iso(utcnow() - timedelta(minutes=self.s.login_lockout_minutes))
        n = self.db.one("SELECT COUNT(*) n FROM login_failures WHERE username=? AND at>?", (username, since))["n"]
        if n >= self.s.login_max_failures:
            raise AuthError("Too many failed logins. Try again later.")
        u = self.db.one("SELECT * FROM users WHERE username=? AND active=1", (username,))
        try:
            self.ph.verify(u["pw_hash"] if u else self._dummy, password)
            ok = u is not None
        except (Argon2Error, InvalidHashError):
            ok = False
        if not ok:
            self.db.run("INSERT INTO login_failures VALUES(?,?)", (username[:64], iso(utcnow())))
            self.db.audit(username[:64], "login.failed")
            raise AuthError("Wrong username or password")
        self.db.run("DELETE FROM login_failures WHERE username=?", (username,))
        self.db.run("DELETE FROM sessions WHERE expires_at<?", (iso(utcnow()),))
        token = secrets.token_urlsafe(32)
        self.db.run("INSERT INTO sessions VALUES(?,?,?)",
                    (self._h(token), u["id"], iso(utcnow() + timedelta(hours=self.s.session_hours))))
        self.db.audit(u["username"], "login")
        return token, self._pub(u)

    def resolve(self, token: str | None) -> dict:
        if token:
            u = self.db.one("SELECT u.* FROM sessions s JOIN users u ON u.id=s.user_id WHERE s.token_hash=? AND s.expires_at>? AND u.active=1",
                            (self._h(token), iso(utcnow())))
            if u:
                return self._pub(u)
        raise AuthError("Sign in required")

    def logout(self, token: str | None) -> None:
        if token:
            self.db.run("DELETE FROM sessions WHERE token_hash=?", (self._h(token),))

    @staticmethod
    def require(user: dict, role: str) -> None:
        if ROLES[user["role"]] < ROLES[role]:
            raise NotPermitted(f"This action needs the {role} role")

    @staticmethod
    def _h(t: str) -> str:
        return hashlib.sha256(t.encode()).hexdigest()

    @staticmethod
    def _pub(u: dict) -> dict:
        return {"id": u["id"], "username": u["username"], "role": u["role"]}


class SharedPassword:
    """Sign-in for compact hosting, where no user table survives a restart. Without a password the site is open.

    The cookie holds an expiry time signed with a key derived from the password, so every instance can check it and
    changing the password signs everyone out."""
    USER = {"id": 0, "username": "guest", "role": "analyst"}

    def __init__(self, s: Settings):
        self.s, self._lock, self._fails = s, threading.Lock(), []
        self.key = hashlib.scrypt(s.password.encode(), salt=b"backbencher-terminal", n=2**14, r=8, p=1) if s.password else None

    def _sign(self, body: str) -> str:
        return hmac.new(self.key or b"", body.encode(), hashlib.sha256).hexdigest()

    def login(self, username: str, password: str) -> tuple[str, dict]:
        if self.key is None:
            return "", self.USER
        with self._lock:
            now = time.time()
            self._fails = [t for t in self._fails if t > now - self.s.login_lockout_minutes * 60]
            if len(self._fails) >= self.s.login_max_failures * 4:
                raise AuthError("Too many failed logins. Try again later.")
            if not hmac.compare_digest(password.encode(), self.s.password.encode()):
                self._fails.append(now)
                raise AuthError("Wrong password")
        body = str(int(now + self.s.session_hours * 3600))
        return f"{body}.{self._sign(body)}", self.USER

    def resolve(self, token: str | None) -> dict:
        if self.key is None:
            return self.USER
        body, _, sig = (token or "").partition(".")
        if body.isdigit() and hmac.compare_digest(sig.encode(), self._sign(body).encode()) and int(body) > time.time():
            return self.USER
        raise AuthError("Sign in required")

    def logout(self, token: str | None) -> None:
        pass
