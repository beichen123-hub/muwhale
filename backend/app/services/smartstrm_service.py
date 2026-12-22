from typing import Any, Dict
import httpx
from app.models import SmartStrmSettings


def resolve_strm_task(settings: SmartStrmSettings, category: str) -> str:
    mapping = {
        "tv": settings.tv_task,
        "movie": settings.movie_task,
        "anime": settings.anime_task,
        "variety": settings.variety_task,
    }
    return (mapping.get(category) or settings.default_task or "电视剧").strip()


def format_smartstrm_path(settings: SmartStrmSettings, savepath: str) -> str:
    clean_path = "/" + (savepath or "").lstrip("/")
    prefix = (settings.path_prefix or "").strip().rstrip("/")
    if prefix:
        return f"{prefix}{clean_path}"
    return clean_path


async def trigger_smartstrm(
    settings: SmartStrmSettings,
    savepath: str,
    category: str = "tv",
) -> Dict[str, Any]:
    if not settings.enabled:
        return {"ok": False, "skipped": True, "message": "SmartStrm 联动未启用"}
    url = (settings.webhook_url or "").strip()
    if not url:
        return {"ok": False, "skipped": True, "message": "未配置 SmartStrm Webhook 地址"}

    task_name = resolve_strm_task(settings, category)
    final_path = format_smartstrm_path(settings, savepath)
    payload = {
        "event": settings.event or "cs_strm",
        "strmtask": task_name,
        "savepath": final_path,
    }

    try:
        async with httpx.AsyncClient(timeout=15, follow_redirects=True) as client:
            resp = await client.post(url, json=payload)
            if 200 <= resp.status_code < 300:
                return {
                    "ok": True,
                    "message": f"已触发 SmartStrm ({task_name}) -> {final_path}",
                    "payload": payload,
                }
            return {
                "ok": False,
                "message": f"SmartStrm 返回 HTTP {resp.status_code}: {resp.text[:160]}",
                "payload": payload,
            }
    except Exception as e:
        return {"ok": False, "message": f"调用 SmartStrm Webhook 失败: {e}", "payload": payload}
