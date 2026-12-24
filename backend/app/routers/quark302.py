import os
from pathlib import Path
from typing import Literal

from aiohttp import ClientTimeout
from fastapi import APIRouter, HTTPException, Response, Query
from pydantic import BaseModel, Field

from app.quark302.drive import Problem
from app.quark302.library import ACCOUNT, CLIENTS, message
from app.quark302.runtime import runtime
from app.quark302.tv import TV_ACCOUNT
from app.services.settings_service import get_settings

router = APIRouter(prefix="/api/quark302", tags=["Quark302"])


class Config(BaseModel):
    enabled: bool
    emby: str = ""
    fntv: str = ""
    base: str = ""
    mount: str = "/strm"
    mobile: str = Field("", max_length=32768)
    clear_mobile: bool = False
    tv_enabled: bool = False
    transfer_tv_aid: str = Field("", max_length=100)
    confirm_transfer_account: bool = False
    emby_refresh: bool = False
    emby_key: str = Field("", max_length=512)
    clear_emby_key: bool = False
    mode: Literal["auto", "direct", "proxy"] = "auto"
    quality: str = "dolby_vision"
    rewrite: bool = True
    force: str = ""
    rules: dict[str, str] = Field(default_factory=dict)


class PlaybackConfig(BaseModel):
    enabled: bool
    emby: str = ""
    fntv: str = ""
    base: str = ""
    mobile: str = Field("", max_length=32768)
    clear_mobile: bool = False
    tv_enabled: bool = False
    mode: Literal["auto", "direct", "proxy"] = "auto"
    quality: str = "dolby_vision"
    rewrite: bool = True
    force: str = ""
    rules: dict[str, str] = Field(default_factory=dict)


class IntegrationConfig(BaseModel):
    emby: str = ""
    mount: str = "/strm"
    transfer_tv_aid: str = Field("", max_length=100)
    confirm_transfer_account: bool = False
    emby_refresh: bool = False
    emby_key: str = Field("", max_length=512)
    clear_emby_key: bool = False


class Directory(BaseModel):
    path: str = Field(min_length=1, max_length=1024)


@router.get("/status")
async def status(response: Response):
    lib = runtime.lib
    settings = get_settings()
    response.headers["Cache-Control"] = "no-store"
    dirs = [settings.quark.tv_dir, settings.quark.movie_dir, settings.quark.anime_dir, settings.quark.variety_dir]
    return dict(config=lib.public(), ports=runtime.ports, active=list(runtime.runners),
                error=runtime.error, clients=CLIENTS, cookie_ready=bool(settings.quark.cookie.strip()),
                tv_available=lib.tv.available,
                tv_accounts=[dict(aid=a,name=n) for a,n in lib.db.execute("SELECT aid,name FROM tv_storages ORDER BY rowid")],
                strm_output=str(lib.output), strm_host_dir=os.getenv("STRM_HOST_DIR", ""),
                emby_scan=lib.emby_sync.snapshot(),
                directories=list(dict.fromkeys(dirs)), smartstrm=settings.smartstrm.enabled,
                stats=lib.stats, events=list(lib.events)[:40], job=lib.job,
                count=lib.db.execute("SELECT count(*) FROM files").fetchone()[0],
                pending=lib.db.execute("SELECT count(*) FROM pending").fetchone()[0])


@router.put("/config")
async def configure(payload: Config):
    try:
        await runtime.configure(payload.model_dump())
    except Exception as e:
        raise HTTPException(400, message(e)) from None
    return runtime.lib.public()


@router.put("/playback-config")
async def configure_playback(payload: PlaybackConfig):
    lib = runtime.lib
    merged = {**lib.config, **payload.model_dump(), "clear_emby_key": False}
    merged["emby_key"] = lib.config.get("emby_key", "") if payload.emby.strip().rstrip("/") == lib.config.get("emby", "") else ""
    try:
        await runtime.configure(merged, preserve_transfer_binding=True)
    except Exception as e:
        raise HTTPException(400, message(e)) from None
    return runtime.lib.public()


@router.put("/integration-config")
async def configure_integration(payload: IntegrationConfig):
    lib = runtime.lib
    merged = {**lib.config, **payload.model_dump(), "clear_mobile": False, "mobile": ""}
    try:
        await runtime.configure(merged, preserve_transfer_binding=False)
    except Exception as e:
        raise HTTPException(400, message(e)) from None
    return runtime.lib.public()


@router.post("/sync", status_code=202)
async def sync(payload: Directory):
    if not runtime.runners:
        raise HTTPException(409, runtime.error or "请先启用内置播放")
    try:
        path = runtime.lib.enqueue(payload.path)
    except Exception as e:
        raise HTTPException(400, message(e)) from None
    return {"ok": True, "message": f"已加入同步队列 · {path}"}


@router.get("/tv/status")
async def tv_status(response: Response):
    response.headers["Cache-Control"] = "no-store"
    try:
        return await runtime.lib.tv.status()
    except Exception as e:
        raise HTTPException(502, message(e)) from None


@router.post("/tv/start")
async def tv_start(response: Response):
    response.headers["Cache-Control"] = "no-store"
    try:
        return await runtime.lib.tv.start()
    except Exception as e:
        raise HTTPException(502, message(e)) from None


@router.post("/tv/confirm")
async def tv_confirm(response: Response):
    response.headers["Cache-Control"] = "no-store"
    try:
        result = await runtime.lib.tv.confirm()
        return result
    except Exception as e:
        raise HTTPException(502, message(e)) from None


@router.post("/tv/reset")
async def tv_reset(response: Response):
    response.headers["Cache-Control"] = "no-store"
    try:
        return await runtime.lib.tv.reset_failed()
    except Exception as e:
        raise HTTPException(502, message(e)) from None


@router.get("/tv/folders")
async def tv_folders(response: Response, path: str = Query("/", max_length=1024), page: int = Query(1, ge=1, le=10000)):
    response.headers["Cache-Control"] = "no-store"
    try:
        return await runtime.lib.tv.folders(path, page)
    except Exception as e:
        raise HTTPException(400, message(e)) from None


@router.post("/tv/sync", status_code=202)
async def tv_sync(payload: Directory):
    if not runtime.runners or TV_ACCOUNT not in runtime.lib.clients:
        raise HTTPException(409, "请先保存启用的 TV 播放配置")
    try:
        directory = await runtime.lib.tv.preflight(payload.path)
        path = runtime.lib.enqueue(directory, aid=TV_ACCOUNT)
    except Exception as e:
        raise HTTPException(400, message(e)) from None
    return {"ok": True, "message": f"已加入 TV 同步队列 · {path}"}


class StorageName(BaseModel):
    name: str = Field(min_length=1, max_length=40)


class TVTask(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    aid: str = Field(max_length=100)
    remote: str = Field(min_length=1, max_length=1024)
    target: str = Field(min_length=1, max_length=512)
    daily: str = Field(default="02:00", max_length=5)
    enabled: bool = True
    run_now: bool = True


class CookieStorageCreate(BaseModel):
    name: str = Field(min_length=1, max_length=40)
    cookie: str = Field(min_length=1, max_length=65536)
    mobile: str = Field("", max_length=32768)


class CookieStorageUpdate(BaseModel):
    name: str | None = Field(default=None, max_length=40)
    cookie: str | None = Field(default=None, max_length=65536)
    mobile: str | None = Field(default=None, max_length=32768)
    clear_mobile: bool = False
    enabled: bool | None = None


@router.get("/storages")
async def storage_list(response: Response):
    response.headers["Cache-Control"] = "no-store"
    lib = runtime.lib
    return {
        "items": await lib.storage_tasks.all_storages(include_tv=bool(lib.tv.available)),
        "available": lib.tv.available,
        "enabled": bool(lib.config["enabled"]),
        "tv_enabled": bool(lib.config["enabled"] and lib.config["tv_enabled"]),
        "output_root": str(lib.output),
    }


@router.post("/cookie-storages")
async def cookie_storage_add(payload: CookieStorageCreate):
    try:
        return runtime.lib.cookie_stores.add(payload.name, payload.cookie, payload.mobile)
    except Exception as e:
        raise HTTPException(400, message(e)) from None


@router.put("/cookie-storages/{aid}")
async def cookie_storage_update(aid: str, payload: CookieStorageUpdate):
    try:
        if aid == ACCOUNT:
            lib = runtime.lib
            raw = {**lib.config, "clear_mobile": payload.clear_mobile}
            if payload.name is not None:
                nm = payload.name.strip()
                if not nm or len(nm) > 40:
                    raise Problem("请输入 1–40 字的存储名称")
                if lib.db.execute("SELECT 1 FROM cookie_storages WHERE name=?", (nm,)).fetchone():
                    raise Problem("存储名称已存在")
                raw["primary_name"] = nm
            if payload.mobile and payload.mobile.strip():
                raw["mobile"] = payload.mobile.strip()
            await runtime.configure(raw, preserve_transfer_binding=True)
            return {"ok": True}
        return runtime.lib.cookie_stores.update(
            aid,
            name=payload.name,
            cookie=payload.cookie,
            mobile=payload.mobile,
            clear_mobile=payload.clear_mobile,
            enabled=payload.enabled,
        )
    except Exception as e:
        raise HTTPException(400, message(e)) from None


@router.delete("/cookie-storages/{aid}")
async def cookie_storage_delete(aid: str):
    try:
        return runtime.lib.cookie_stores.delete(aid)
    except Exception as e:
        raise HTTPException(400, message(e)) from None


@router.post("/cookie-storages/{aid}/test")
async def cookie_storage_test(aid: str):
    try:
        lib = runtime.lib
        drive = lib.storage_tasks.cookie_drive(aid)
        sample = lib.db.execute("SELECT fid FROM files WHERE aid=? ORDER BY rowid DESC LIMIT 1", (aid,)).fetchone()
    except Exception as e:
        raise HTTPException(400, message(e)) from None
    has_mobile = bool(drive.account.get("mobile"))
    try:
        await drive.request("sort", pdir_fid="0", _page=1, _size=1, _fetch_total=1)
        pc = "有效"
    except Exception as exc:
        pc = message(exc)
    mobile_ok = None
    mobile = "未配置" if not has_mobile else "暂无视频样本，请先同步一个视频目录"
    if has_mobile and sample:
        try:
            # Probe this account directly, without any cached link or proxy fallback.
            link = await drive.play(sample[0])
            mobile_ok = True
            mobile = f"取链成功（{link.quality}）"
        except Exception as exc:
            mobile_ok = False
            mobile = message(exc)
    return {"ok": pc == "有效" and mobile_ok is not False, "has_mobile": has_mobile,
            "pc_ok": pc == "有效", "mobile_ok": mobile_ok,
            "message": f"电脑端 Cookie · {pc} ｜ 移动端 · {mobile}"}


@router.post("/storages")
async def storage_add(payload: StorageName):
    try:
        return runtime.lib.storage_tasks.add(payload.name)
    except Exception as e:
        raise HTTPException(400, message(e)) from None


@router.put("/storages/{aid}")
async def storage_rename(aid: str, payload: StorageName):
    try:
        runtime.lib.storage_tasks.rename(aid,payload.name)
        return {"ok":True}
    except Exception as e:
        raise HTTPException(400, message(e)) from None


@router.get("/storages/{aid}/status")
async def storage_status(aid: str, response: Response):
    response.headers["Cache-Control"] = "no-store"
    try:
        return await runtime.lib.storage_tasks.bridge(aid).status()
    except Exception as e:
        raise HTTPException(400, message(e)) from None


@router.post("/storages/{aid}/auth/{op}")
async def storage_auth(aid: str, op: Literal["start","confirm","reset"], response: Response):
    response.headers["Cache-Control"] = "no-store"
    try:
        bridge=runtime.lib.storage_tasks.bridge(aid)
        return await {"start":bridge.start,"confirm":bridge.confirm,"reset":bridge.reset_failed}[op]()
    except Exception as e:
        raise HTTPException(400, message(e)) from None


@router.get("/storages/{aid}/folders")
async def storage_folders(aid: str, response: Response, path: str = Query("/", max_length=1024), page: int = Query(1,ge=1,le=10000)):
    response.headers["Cache-Control"] = "no-store"
    try:
        return await runtime.lib.storage_tasks.folders(aid, path, page)
    except Exception as e:
        raise HTTPException(400, message(e)) from None


@router.get("/tasks")
async def tasks_list(response: Response):
    response.headers["Cache-Control"] = "no-store"
    return {"items":runtime.lib.storage_tasks.tasks()}


@router.post("/tasks")
async def task_add(payload: TVTask):
    try:
        task=await runtime.lib.storage_tasks.save(payload.model_dump())
        if payload.enabled and payload.run_now: runtime.lib.storage_tasks.request(task)
        return {"id":task}
    except Exception as e:
        raise HTTPException(400, message(e)) from None


@router.put("/tasks/{task_id}")
async def task_edit(task_id: str, payload: TVTask):
    try:
        return {"id":await runtime.lib.storage_tasks.save(payload.model_dump(),task_id)}
    except Exception as e:
        raise HTTPException(400, message(e)) from None


@router.post("/tasks/run-all")
async def task_run_all():
    try:
        count = runtime.lib.storage_tasks.request_all()
        msg = f"已将 {count} 个启用任务加入同步队列" if count else "没有可运行的已启用任务"
        return {"ok": True, "count": count, "message": msg}
    except Exception as e:
        raise HTTPException(400, message(e)) from None


@router.post("/tasks/{task_id}/run")
async def task_run(task_id: str):
    try:
        runtime.lib.storage_tasks.request(task_id)
        return {"ok":True}
    except Exception as e:
        raise HTTPException(400, message(e)) from None


@router.delete("/tasks/{task_id}")
async def task_delete(task_id: str):
    try:
        runtime.lib.storage_tasks.delete(task_id)
        return {"ok":True}
    except Exception as e:
        raise HTTPException(400, message(e)) from None


@router.post("/check/{server}")
async def check(server: Literal["emby", "fntv"]):
    lib = runtime.lib
    url = lib.config[server]
    if not url:
        raise HTTPException(400, "请先保存上游地址")
    try:
        path = "/System/Info/Public" if server == "emby" else "/"
        async with lib.http.get(url + path, allow_redirects=False, timeout=ClientTimeout(total=6)) as r:
            if not 200 <= r.status < 300:
                raise Problem(f"上游返回 HTTP {r.status}")
            if server == "emby" and not (await r.json()).get("Version"):
                raise Problem("未识别到 Emby 服务器")
            return {"ok": True, "message": f"上游连接成功 · HTTP {r.status}"}
    except Exception as e:
        raise HTTPException(502, message(e)) from None


@router.post("/emby/scan/check")
async def emby_scan_check():
    try:
        return await runtime.lib.emby_sync.check()
    except Exception as e:
        raise HTTPException(400, message(e)) from None


@router.post("/emby/scan/refresh")
async def emby_scan_refresh():
    try:
        await runtime.lib.emby_sync.check()
        runtime.lib.emby_sync.queue(manual=True)
        return {"ok":True,"message":"已安排 Emby 媒体库扫描"}
    except Exception as e:
        raise HTTPException(400, message(e)) from None


@router.post("/clear")
async def clear():
    runtime.lib.links.clear()
    runtime.lib.sources.clear()
    runtime.lib.mkv_checks.clear()
    return {"ok": True, "message": "已清空直链缓存"}


@router.get("/files")
async def files(q: str = "", page: int = 1):
    db = runtime.lib.db
    offset = (max(1, min(page, 1000000)) - 1) * 20
    rows = db.execute("SELECT aid,fid,path FROM files WHERE instr(lower(path),lower(?))>0 "
                      "ORDER BY rowid DESC LIMIT 21 OFFSET ?", (q.strip(), offset)).fetchall()
    return {"items": [{"aid": aid, "id": fid, "path": path[:-5]} for aid, fid, path in rows[:20]], "more": len(rows) > 20}


def indexed(fid, aid=ACCOUNT):
    lib = runtime.lib
    if not runtime.runners or aid not in lib.clients:
        raise HTTPException(409, runtime.error or "请先启用对应的播放授权")
    row = lib.db.execute("SELECT path FROM files WHERE aid=? AND fid=?", (aid, fid)).fetchone()
    if not row:
        raise HTTPException(404, "未找到索引文件")
    return Path(row[0]).stem


@router.post("/probe/{fid}")
async def probe(fid: str, aid: str = ACCOUNT):
    indexed(fid, aid)
    lib = runtime.lib
    try:
        lib.links.pop((aid, fid), None)
        link = await lib.resolve(aid, fid)
        if link.hls and aid == ACCOUNT and lib.config["rewrite"]:
            await lib.clients[aid].playlist(link)
        label = "HLS" if link.hls else "文件"
        return {"ok": True, "message": f"已取链 · {label} · {link.quality}"}
    except Exception as e:
        raise HTTPException(502, message(e)) from None


@router.get("/playlist/{fid}")
async def playlist(fid: str, aid: str = ACCOUNT):
    name = indexed(fid, aid)
    lib = runtime.lib
    url = lib.config["base"] + lib.route(aid, fid, Path(name).suffix.lower())
    return Response(f"#EXTM3U\n#EXTINF:-1,{name}\n{url}\n", media_type="audio/x-mpegurl",
                    headers={"Cache-Control": "no-store", "Content-Disposition": 'attachment; filename="CineFlow.m3u"'})
