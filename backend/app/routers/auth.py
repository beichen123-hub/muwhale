from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from app.services.auth_service import (
    authenticate_user,
    get_auth_config,
    require_auth,
    update_credentials,
    verify_token,
)

router = APIRouter(prefix="/api/auth", tags=["auth"])


class LoginRequest(BaseModel):
    username: str
    password: str


class ChangePasswordRequest(BaseModel):
    current_password: str
    new_username: str = ""
    new_password: str = ""


@router.get("/status")
async def auth_status(request: Request):
    cfg = get_auth_config()
    auth_header = request.headers.get("Authorization", "")
    token = auth_header[7:].strip() if auth_header.lower().startswith("bearer ") else ""
    user = verify_token(token) if token else None
    return {
        "enabled": cfg.get("enabled", True),
        "authenticated": bool(user),
        "username": user or "",
        "is_default_password": bool(cfg.get("is_default_password", False)),
    }


@router.post("/login")
async def login(req: LoginRequest):
    ok, result = authenticate_user(req.username, req.password)
    if not ok:
        raise HTTPException(status_code=401, detail=result)
    cfg = get_auth_config()
    return {
        "ok": True,
        "token": result,
        "username": cfg["username"],
        "is_default_password": bool(cfg.get("is_default_password", False)),
    }


@router.post("/change-password")
async def change_password(req: ChangePasswordRequest, _user: str = Depends(require_auth)):
    ok, msg, new_token = update_credentials(req.current_password, req.new_username, req.new_password)
    if not ok:
        raise HTTPException(status_code=400, detail=msg)
    cfg = get_auth_config()
    return {"ok": True, "message": msg, "token": new_token, "username": cfg["username"]}
