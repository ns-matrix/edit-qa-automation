"""Built-in local RBAC and password/session handling."""
import hashlib
import hmac
import os
import secrets
from datetime import datetime, timedelta, timezone
from pathlib import Path

from fastapi import HTTPException, Request, status
from . import db

ROLES = {"viewer": 0, "analyst": 1, "operator": 2, "admin": 3}


def password_hash(password):
    salt = secrets.token_bytes(16)
    hash_bytes = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, 350000)
    return salt.hex() + ":" + hash_bytes.hex()


def password_ok(password, stored):
    try:
        salt_hex, expected_hex = stored.split(":", 1)
        actual = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt_hex), 350000)
        return hmac.compare_digest(actual, bytes.fromhex(expected_hex))
    except (ValueError, TypeError):
        return False


def bootstrap():
    if db.one("SELECT id FROM users LIMIT 1"):
        return
    username = os.environ.get("QA_ADMIN_USER", "admin")
    password = os.environ.get("QA_ADMIN_PASSWORD")
    if not password:
        password = secrets.token_urlsafe(22)
        path = db.DATA_DIR / "bootstrap-password.txt"
        path.write_text("username=" + username + "\npassword=" + password + "\n", encoding="utf-8")
        try:
            path.chmod(0o600)
        except OSError:
            pass
        print("First-run credentials saved locally to " + str(path))
    if len(password) < 12:
        raise RuntimeError("QA_ADMIN_PASSWORD must contain at least 12 characters")
    db.insert("users", {
        "id": db.ident(), "username": username,
        "password_hash": password_hash(password),
        "role": "admin", "created_at": db.now()
    })


def authenticate(username, password):
    user = db.one("SELECT * FROM users WHERE username=?", (username,))
    if not user or not password_ok(password, user["password_hash"]):
        raise HTTPException(401, "Invalid credentials")
    token = secrets.token_urlsafe(36)
    expires = (datetime.now(timezone.utc) + timedelta(hours=10)).isoformat()
    db.insert("sessions", {
        "token_hash": hashlib.sha256(token.encode()).hexdigest(),
        "user_id": user["id"], "expires_at": expires
    })
    db.audit(username, "login")
    return token, {k: user[k] for k in ("id", "username", "role")}


def current_user(request: Request):
    token = request.cookies.get("qa_session") or request.headers.get("Authorization", "").removeprefix("Bearer ").strip()
    if not token:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Sign in required")
    user = db.one(
        "SELECT u.id,u.username,u.role,s.expires_at FROM sessions s "
        "JOIN users u ON u.id=s.user_id WHERE s.token_hash=?",
        (hashlib.sha256(token.encode()).hexdigest(),)
    )
    if not user or datetime.fromisoformat(user["expires_at"]) < datetime.now(timezone.utc):
        raise HTTPException(401, "Session expired")
    return user


def require(request: Request, role="viewer"):
    user = current_user(request)
    if ROLES[user["role"]] < ROLES[role]:
        raise HTTPException(403, "Insufficient permissions")
    return user


def logout(request: Request):
    token = request.cookies.get("qa_session")
    if token:
        db.execute("DELETE FROM sessions WHERE token_hash=?", (hashlib.sha256(token.encode()).hexdigest(),))
