import base64
import hashlib
import hmac
import json
import os
import secrets
import time
from typing import Any, Dict, Optional, Tuple
from fastapi import HTTPException, Request

from app.database import get_conn, now_str

AUTH_KEY = "auth_config"
TOKEN_TTL_SECONDS = 60 * 60 * 24 * 30  # 30 days


def _hash_password(password: str, salt: Optional[str] = None) -> str:
    salt = salt or secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 120000)
    return f"{salt}${dk.hex()}"


def _verify_password(password: str, stored: str) -> bool:
    try:
        salt, hex_hash = stored.split("$", 1)
        expected = _hash_password(password, salt)
        return hmac.compare_digest(expected, stored)
    except Exception:
        return False


def get_auth_config() -> Dict[str, Any]:
    with get_conn() as conn:
        row = conn.execute("SELECT value FROM app_settings WHERE key = ?", (AUTH_KEY,)).fetchone()
        if row:
            try:
                return json.loads(row["value"])
            except Exception:
                pass

    # Initialize default admin credentials
    default_user = os.environ.get("ADMIN_USER", "admin")
    default_pass = os.environ.get("ADMIN_PASS", "admin123")
    cfg = {
        "enabled": True,
        "username": default_user,
        "password_hash": _hash_password(default_pass),
        "secret": secrets.token_hex(32),
        "is_default_password": True,
    }
    _save_auth_config(cfg)
    return cfg


def _save_auth_config(cfg: Dict[str, Any]):
    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO app_settings (key, value, updated_at)
            VALUES (?, ?, ?)
            ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at
            """,
            (AUTH_KEY, json.dumps(cfg), now_str()),
        )


def create_token(username: str, secret: str) -> str:
    payload = {"u": username, "exp": int(time.time()) + TOKEN_TTL_SECONDS}
    body = base64.urlsafe_b64encode(json.dumps(payload, separators=(",", ":")).encode("utf-8")).decode("ascii")
    sig = hmac.new(secret.encode("utf-8"), body.encode("ascii"), hashlib.sha256).hexdigest()
    return f"{body}.{sig}"


def verify_token(token: str) -> Optional[str]:
    if not token or "." not in token:
        return None
    cfg = get_auth_config()
    try:
        body, sig = token.rsplit(".", 1)
        expected = hmac.new(cfg["secret"].encode("utf-8"), body.encode("ascii"), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(sig, expected):
            return None
        padded = body + "=" * (-len(body) % 4)
        payload = json.loads(base64.urlsafe_b64decode(padded.encode("ascii")).decode("utf-8"))
        if payload.get("exp", 0) < int(time.time()):
            return None
        if payload.get("u") != cfg.get("username"):
            return None
        return payload.get("u")
    except Exception:
        return None


def authenticate_user(username: str, password: str) -> Tuple[bool, str]:
    cfg = get_auth_config()
    if username.strip() != cfg.get("username"):
        return False, "用户名或密码错误"
    if not _verify_password(password, cfg.get("password_hash", "")):
        return False, "用户名或密码错误"
    return True, create_token(cfg["username"], cfg["secret"])


def update_credentials(current_password: str, new_username: str, new_password: str) -> Tuple[bool, str, Optional[str]]:
    cfg = get_auth_config()
    if not _verify_password(current_password, cfg.get("password_hash", "")):
        return False, "当前密码不正确", None
    uname = new_username.strip() or cfg["username"]
    if len(uname) < 2:
        return False, "用户名至少 2 位", None
    if new_password and len(new_password) < 4:
        return False, "新密码至少 4 位", None

    cfg["username"] = uname
    if new_password:
        cfg["password_hash"] = _hash_password(new_password)
        cfg["is_default_password"] = False
    cfg["secret"] = secrets.token_hex(32)
    _save_auth_config(cfg)
    return True, "账号密码已更新", create_token(cfg["username"], cfg["secret"])


def require_auth(request: Request) -> str:
    cfg = get_auth_config()
    if not cfg.get("enabled", True):
        return cfg.get("username", "admin")
    auth_header = request.headers.get("Authorization", "")
    token = ""
    if auth_header.lower().startswith("bearer "):
        token = auth_header[7:].strip()
    elif request.cookies.get("qp_token"):
        token = request.cookies.get("qp_token", "")
    user = verify_token(token)
    if not user:
        raise HTTPException(status_code=401, detail="请先登录")
    return user
