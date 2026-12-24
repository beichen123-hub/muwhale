from fastapi import APIRouter, HTTPException, Query
from app.database import add_log
from app.models import AutoBestSaveRequest, SaveTransferRequest, SharePreviewRequest
from app.services.notify_service import send_notification
from app.services.pansou_service import frame_hint, ranked_shares, search_quark_resources
from app.services.quark_service import QuarkClient, extract_episode_number, parse_share_id
from app.services.settings_service import build_default_save_dir, get_settings
from app.services.strm_service import after_transfer, legacy_result

router = APIRouter(prefix="/api/pansou", tags=["pansou"])


@router.get("/search")
async def search_quark(
    kw: str = Query(..., min_length=1),
    refresh: bool = Query(False),
    quality_prefer: str = Query("4K,2160P,1080P"),
):
    settings = get_settings()
    try:
        items = await search_quark_resources(
            settings.pansou,
            keyword=kw.strip(),
            refresh=refresh,
            quality_prefer=quality_prefer,
        )
        return {"items": items, "total": len(items)}
    except Exception as e:
        raise HTTPException(status_code=502, detail=str(e))


@router.post("/preview")
async def preview_share(req: SharePreviewRequest):
    settings = get_settings()
    try:
        quark = QuarkClient(settings.quark.cookie)
        data = await quark.preview_share(req.share_url, passcode=req.passcode, pdir_fid=req.pdir_fid)
        for row in data.get("files", []):
            row["frame_hint"] = frame_hint(row.get("file_name"))[0]
        return data
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/save")
async def save_manual(req: SaveTransferRequest):
    settings = get_settings()
    save_dir = req.save_dir.strip() or build_default_save_dir(
        settings, title=req.title, category=req.category, year=req.year, season=req.season
    )
    try:
        quark = QuarkClient(settings.quark.cookie)
        pwd_id = parse_share_id(req.share_url)
        stoken, _ = await quark.get_stoken(pwd_id, req.passcode)

        if req.fid_list and req.fid_token_list:
            fid_list = req.fid_list
            token_list = req.fid_token_list
            pdir_fid = req.pdir_fid
            ep_nums = []
        else:
            pdir_fid, candidates = await quark.collect_save_candidates(pwd_id, stoken, settings.quark, req.pdir_fid)
            if not candidates:
                raise RuntimeError("分享链接内未找到可转存的影视文件")
            fid_list = [c["fid"] for c in candidates]
            token_list = [c["share_fid_token"] for c in candidates]
            ep_nums = sorted(
                {ep for c in candidates if not c.get("dir") for ep in [extract_episode_number(c.get("file_name", ""))] if ep}
            )

        target_fid, normalized_dir = await quark.ensure_path(save_dir)
        save_res = await quark.save_share_files(
            pwd_id=pwd_id,
            stoken=stoken,
            to_pdir_fid=target_fid,
            fid_list=fid_list,
            fid_token_list=token_list,
            pdir_fid=pdir_fid,
        )

        strm_res = await after_transfer(settings, normalized_dir, req.category, target_fid, save_res,
                                        enabled=req.trigger_smartstrm)

        ep_desc = ", ".join(f"E{e:02d}" for e in ep_nums) if ep_nums else f"{len(fid_list)}项"
        msg = f"已转存至 {normalized_dir} ({ep_desc}) · {strm_res['message']}"
        add_log(
            title=req.title,
            action="manual_save",
            status="success",
            message=msg,
            share_url=req.share_url,
            save_dir=normalized_dir,
            files_count=len(fid_list),
            episodes=ep_desc,
            smartstrm_triggered=bool(legacy_result(strm_res).get("ok")),
            quark302_queued=bool(strm_res.get("queued")),
        )
        await send_notification(
            settings.notify,
            f"手动转存完成: {req.title}",
            f"目录: {normalized_dir}\n内容: {ep_desc}\n{strm_res['message']}",
            is_error=False,
        )
        return {
            "ok": True,
            "save_dir": normalized_dir,
            "count": len(fid_list),
            "smartstrm": legacy_result(strm_res),
            "strm": strm_res,
            "message": msg,
            "save_res": save_res,
        }
    except Exception as e:
        add_log(
            title=req.title,
            action="manual_save",
            status="error",
            message=str(e),
            share_url=req.share_url,
            save_dir=save_dir,
        )
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/auto-best")
async def auto_best_save(req: AutoBestSaveRequest):
    settings = get_settings()
    save_dir = req.save_dir.strip() or build_default_save_dir(
        settings, title=req.title, category=req.category, year=req.year, season=req.season
    )
    try:
        items = await search_quark_resources(
            settings.pansou,
            keyword=req.title,
            refresh=False,
            quality_prefer=req.quality_prefer,
        )
        if not items:
            raise RuntimeError("PanSou 未搜索到相关夸克资源")

        quark = QuarkClient(settings.quark.cookie)
        async def load(item):
            pwd_id = parse_share_id(item["url"])
            stoken, _ = await quark.get_stoken(pwd_id, item.get("password", ""))
            parent, files = await quark.collect_save_candidates(pwd_id, stoken, settings.quark)
            return pwd_id, stoken, parent, files

        errors = []
        async for item, result in ranked_shares(items[:5], load, req.title + " " + req.quality_prefer, errors):
            try:
                pwd_id, stoken, pdir_fid, candidates = result
                target_fid, normalized_dir = await quark.ensure_path(save_dir)
                fid_list = [c["fid"] for c in candidates]
                token_list = [c["share_fid_token"] for c in candidates]
                save_res = await quark.save_share_files(
                    pwd_id=pwd_id,
                    stoken=stoken,
                    to_pdir_fid=target_fid,
                    fid_list=fid_list,
                    fid_token_list=token_list,
                    pdir_fid=pdir_fid,
                )
                strm_res = await after_transfer(settings, normalized_dir, req.category, target_fid, save_res)
                msg = f"自动选优转存成功 ({item['title'][:40]}) -> {normalized_dir} · {strm_res['message']}"
                add_log(
                    title=req.title,
                    action="auto_best_save",
                    status="success",
                    message=msg,
                    share_url=item["url"],
                    save_dir=normalized_dir,
                    files_count=len(fid_list),
                    smartstrm_triggered=bool(legacy_result(strm_res).get("ok")),
                    quark302_queued=bool(strm_res.get("queued")),
                )
                await send_notification(
                    settings.notify,
                    f"一键转存完成: {req.title}",
                    f"资源: {item['title']}\n目录: {normalized_dir}\n文件数: {len(fid_list)}\n{strm_res['message']}",
                )
                return {
                    "ok": True,
                    "chosen": item,
                    "save_dir": normalized_dir,
                    "count": len(fid_list),
                    "smartstrm": legacy_result(strm_res),
                    "strm": strm_res,
                    "message": msg,
                }
            except Exception as inner_e:
                errors.append(str(inner_e))
                continue
        last_err = errors[-1] if errors else "未找到可转存视频或目录"
        raise RuntimeError(f"前 5 条夸克链接均无效或无法转存 ({last_err})")
    except Exception as e:
        add_log(title=req.title, action="auto_best_save", status="error", message=str(e), save_dir=save_dir)
        raise HTTPException(status_code=400, detail=str(e))
