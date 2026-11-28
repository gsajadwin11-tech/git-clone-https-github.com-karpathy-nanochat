"""Owner/guest boundary for Sara's relationship style and private memory.

The default is guest. Voice recognition is deliberately not an authenticator.
Owner access requires an explicit PIN verification in the local application.
"""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import hmac
import os
import re
import sqlite3
from threading import RLock


@dataclass(frozen=True)
class AccessContext:
    role: str
    authenticated: bool

    @property
    def is_owner(self) -> bool:
        return self.role == "owner" and self.authenticated


GUEST_CONTEXT = AccessContext(role="guest", authenticated=False)


class OwnerAccessPolicy:
    ITERATIONS = 310_000
    PIN_MIN_LENGTH = 6

    def __init__(self, connection: sqlite3.Connection, lock: RLock | None = None):
        self.db = connection
        self.lock = lock or RLock()
        self._owner_authenticated = False
        with self.lock:
            self.db.execute("""CREATE TABLE IF NOT EXISTS sara_owner_auth (
                id INTEGER PRIMARY KEY CHECK(id=1), salt BLOB NOT NULL,
                pin_hash BLOB NOT NULL, iterations INTEGER NOT NULL)""")
            self.db.commit()

    @classmethod
    def _derive(cls, pin: str, salt: bytes, iterations: int | None = None) -> bytes:
        return hashlib.pbkdf2_hmac("sha256", pin.encode("utf-8"), salt,
                                   iterations or cls.ITERATIONS, dklen=32)

    def has_owner_account(self) -> bool:
        with self.lock:
            return self.db.execute("SELECT 1 FROM sara_owner_auth WHERE id=1").fetchone() is not None

    def configure_owner_pin(self, pin: str, confirmation: str) -> None:
        if not isinstance(pin, str) or not re.fullmatch(r"[0-9]{6,12}", pin):
            raise ValueError("رمز صاحب اصلی باید ۶ تا ۱۲ رقم باشد.")
        if not hmac.compare_digest(pin, str(confirmation)):
            raise ValueError("تکرار رمز با رمز اول یکسان نیست.")
        salt = os.urandom(16)
        digest = self._derive(pin, salt)
        with self.lock:
            exists = self.db.execute("SELECT 1 FROM sara_owner_auth WHERE id=1").fetchone()
            if exists:
                raise RuntimeError("حساب صاحب اصلی قبلاً ایجاد شده است؛ برای تغییر رمز از فرایند تغییر رمز استفاده شود.")
            self.db.execute("INSERT INTO sara_owner_auth(id,salt,pin_hash,iterations) VALUES(1,?,?,?)",
                            (salt, digest, self.ITERATIONS))
            self.db.commit()
        self._owner_authenticated = True

    def authenticate(self, pin: str) -> bool:
        with self.lock:
            row = self.db.execute("SELECT salt,pin_hash,iterations FROM sara_owner_auth WHERE id=1").fetchone()
        if row is None:
            self._owner_authenticated = False
            return False
        salt, expected, iterations = row
        actual = self._derive(str(pin), bytes(salt), int(iterations))
        self._owner_authenticated = hmac.compare_digest(actual, bytes(expected))
        return self._owner_authenticated

    def logout(self) -> None:
        self._owner_authenticated = False

    @property
    def context(self) -> AccessContext:
        return AccessContext("owner", True) if self._owner_authenticated else GUEST_CONTEXT

    def authorize_owner(self, context: AccessContext | None) -> bool:
        return bool(context and context.is_owner and self._owner_authenticated)
