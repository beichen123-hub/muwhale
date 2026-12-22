from fastapi import APIRouter, HTTPException, Query
from app.models import MkdirRequest
from app.services.quark_service import QuarkClient
from app.services.settings_service import build_default_save_dir, get_settings

router = APIRouter(prefix="/api/quark", tags=["quark"])


@router.get("/account")
async def check_quark_account():
    settings = get_settings()
    try:
        quark = QuarkClient(settings.quark.cookie)
        return await quark.verify_account()
    except Exception as e:
        return {"ok": False, "message": str(e)}


@router.get("/dirs")
async def list_quark_dirs(pdir_fid: str = Query("0")):
    settings = get_settings()
    try:
        quark = QuarkClient(settings.quark.cookie)
        items = await quark.list_dir(pdir_fid=pdir_fid)
        dirs = [
            {"fid": i["fid"], "file_name": i["file_name"]}
            for i in items
            if i.get("dir")
        ]
        return {"items": dirs}
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/mkdir")
async def create_quark_path(req: MkdirRequest):
    settings = get_settings()
    try:
        quark = QuarkClient(settings.quark.cookie)
        fid, normalized = await quark.ensure_path(req.path)
        return {"ok": True, "fid": fid, "path": normalized}
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/suggest-dir")
async def suggest_save_dir(
    title: str = Query(...),
    category: str = Query("tv"),
    year: str = Query(""),
    season: int = Query(1, ge=1),
):
    settings = get_settings()
    return {"save_dir": build_default_save_dir(settings, title=title, category=category, year=year, season=season)}
