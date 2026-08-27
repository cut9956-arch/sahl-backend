"""
نظام الهوية والمصادقة — عقل منصة سهل
تشفير آمن لكلمات المرور (PBKDF2) وجلسات دخول بدون تبعيات خارجية.
"""

import hashlib
import os
import secrets
import uuid
from datetime import datetime, timedelta, timezone

SESSION_LIFETIME_DAYS = 7
PBKDF2_ITERATIONS = 200_000


def now():
    return datetime.now(timezone.utc).isoformat()


def hash_password(password: str) -> str:
    """يُنتج نصًا بصيغة 'salt_hex:hash_hex' آمن للتخزين."""
    salt = os.urandom(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, PBKDF2_ITERATIONS)
    return f"{salt.hex()}:{digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        salt_hex, hash_hex = stored.split(":")
    except ValueError:
        return False
    salt = bytes.fromhex(salt_hex)
    expected = bytes.fromhex(hash_hex)
    actual = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, PBKDF2_ITERATIONS)
    # مقارنة بزمن ثابت لمنع هجمات القياس الزمني (timing attack)
    return secrets.compare_digest(actual, expected)


def new_user_id() -> str:
    return str(uuid.uuid4())


def create_session(conn, user_id: str) -> str:
    token = secrets.token_hex(32)
    expires = (datetime.now(timezone.utc) + timedelta(days=SESSION_LIFETIME_DAYS)).isoformat()
    conn.execute(
        "INSERT INTO sessions (token, user_id, created_at, expires_at) VALUES (?, ?, ?, ?)",
        (token, user_id, now(), expires),
    )
    return token


def get_user_from_token(conn, token: str):
    """يرجع صف المستخدم إذا كانت الجلسة صالحة وغير منتهية، وإلا None."""
    if not token:
        return None
    row = conn.execute(
        """SELECT u.* FROM sessions s JOIN users u ON u.id = s.user_id
           WHERE s.token = ? AND s.expires_at > ?""",
        (token, now()),
    ).fetchone()
    return row


def extract_bearer_token(headers) -> str:
    auth = headers.get("Authorization", "")
    if auth.startswith("Bearer "):
        return auth[len("Bearer "):].strip()
    return ""
