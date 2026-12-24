import json
import logging
from typing import Any, Dict, List, Optional, Tuple
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger

from app.database import add_log, get_conn, now_str, parse_json_list
from app.services.notify_service import send_notification
from app.services.pansou_service import search_quark_resources
from app.services.quark_service import QuarkClient, extract_episode_number, parse_share_id
from app.services.settings_service import get_settings
from app.services.strm_service import after_transfer, legacy_result

logger = logging.getLogger("quarkpilot.scheduler")

scheduler = AsyncIOScheduler()


def get_subscription(sub_id: int) -> Optional[Dict[str, Any]]:
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM subscriptions WHERE id = ?", (sub_id,)).fetchone()
        if not row:
            return None
        d = dict(row)
        d["saved_episodes"] = parse_json_list(d.get("saved_episodes"))
        d["enabled"] = bool(d.get("enabled"))
        d["auto_rename"] = bool(d.get("auto_rename"))
        return d


def list_subscriptions() -> List[Dict[str, Any]]:
    with get_conn() as conn:
        rows = conn.execute("SELECT * FROM subscriptions ORDER BY id DESC").fetchall()
        out = []
        for r in rows:
            d = dict(r)
            d["saved_episodes"] = parse_json_list(d.get("saved_episodes"))
            d["enabled"] = bool(d.get("enabled"))
            d["auto_rename"] = bool(d.get("auto_rename"))
            out.append(d)
        return out


async def _pick_files_from_share(
    quark: QuarkClient,
    share_url: str,
    passcode: str,
    saved_eps: List[int],
    media_type: str,
    quark_settings,
) -> Tuple[str, str, str, List[Dict[str, Any]], List[int]]:
    pwd_id = parse_share_id(share_url)
    stoken, _ = await quark.get_stoken(pwd_id, passcode)
    pdir_fid, candidates = await quark.collect_save_candidates(pwd_id, stoken, quark_settings)

    saved_set = set(saved_eps)
    selected: List[Dict[str, Any]] = []
    new_eps: List[int] = []

    for item in candidates:
        if item.get("dir"):
            # If it's a movie or nothing saved yet and only folders exist, allow saving folder
            if not saved_set and media_type == "movie":
                selected.append(item)
            continue
        ep = extract_episode_number(item.get("file_name", ""))
        if ep is not None:
            if ep not in saved_set:
                selected.append(item)
                new_eps.append(ep)
        else:
            if not saved_set:
                selected.append(item)

    return pwd_id, stoken, pdir_fid, selected, sorted(set(new_eps))


async def run_subscription_check(sub_id: int) -> Dict[str, Any]:
    sub = get_subscription(sub_id)
    if not sub:
        return {"ok": False, "message": "订阅不存在"}

    settings = get_settings()
    title = sub["title"]
    saved_eps: List[int] = [int(x) for x in sub.get("saved_episodes", []) if str(x).isdigit()]

    try:
        quark = QuarkClient(settings.quark.cookie)
    except Exception as e:
        msg = f"夸克未就绪: {e}"
        _update_sub_status(sub_id, msg)
        return {"ok": False, "message": msg}

    chosen_share_url = ""
    chosen_share_pwd = ""
    pwd_id = ""
    stoken = ""
    pdir_fid = "0"
    to_save: List[Dict[str, Any]] = []
    new_eps: List[int] = []

    # 1. Try bound share link first
    if sub.get("bound_share_url"):
        try:
            pwd_id, stoken, pdir_fid, to_save, new_eps = await _pick_files_from_share(
                quark,
                sub["bound_share_url"],
                sub.get("bound_share_pwd", ""),
                saved_eps,
                sub["media_type"],
                settings.quark,
            )
            if to_save:
                chosen_share_url = sub["bound_share_url"]
                chosen_share_pwd = sub.get("bound_share_pwd", "")
        except Exception as e:
            logger.warning("Bound share failed for %s: %s", title, e)

    # 2. Fallback to PanSou search
    if not to_save:
        try:
            search_kw = f"{title} 第{sub['season']}季" if sub["media_type"] == "tv" and sub.get("season", 1) > 1 else title
            results = await search_quark_resources(
                settings.pansou,
                search_kw,
                refresh=True,
                quality_prefer=sub.get("quality_prefer") or "4K,2160P,1080P",
            )
            for res in results[:6]:
                try:
                    c_pwd_id, c_stoken, c_pdir, c_files, c_new_eps = await _pick_files_from_share(
                        quark,
                        res["url"],
                        res.get("password", ""),
                        saved_eps,
                        sub["media_type"],
                        settings.quark,
                    )
                    if c_files:
                        pwd_id, stoken, pdir_fid, to_save, new_eps = c_pwd_id, c_stoken, c_pdir, c_files, c_new_eps
                        chosen_share_url = res["url"]
                        chosen_share_pwd = res.get("password", "")
                        break
                except Exception:
                    continue
        except Exception as e:
            msg = f"PanSou 搜索失败: {e}"
            _update_sub_status(sub_id, msg)
            add_log(title=title, action="subscribe_check", status="error", message=msg, subscription_id=sub_id)
            await send_notification(settings.notify, f"追剧搜索失败: {title}", msg, is_error=True)
            return {"ok": False, "message": msg}

    if not to_save:
        msg = "暂无新剧集更新"
        _update_sub_status(sub_id, msg)
        add_log(title=title, action="subscribe_check", status="skipped", message=msg, subscription_id=sub_id)
        return {"ok": True, "updated": False, "message": msg}

    # 3. Ensure target folder & save files
    try:
        target_fid, normalized_dir = await quark.ensure_path(sub["save_dir"])
        fid_list = [f["fid"] for f in to_save]
        token_list = [f["share_fid_token"] for f in to_save]
        save_res = await quark.save_share_files(
            pwd_id=pwd_id,
            stoken=stoken,
            to_pdir_fid=target_fid,
            fid_list=fid_list,
            fid_token_list=token_list,
            pdir_fid=pdir_fid,
        )

        merged_eps = sorted(set(saved_eps + new_eps))
        ep_desc = ", ".join(f"E{e:02d}" for e in new_eps) if new_eps else f"{len(to_save)}个文件"

        strm_res = await after_transfer(settings, normalized_dir, sub["category"], target_fid, save_res)

        summary = f"转存成功 ({ep_desc}) · {strm_res['message']}"
        with get_conn() as conn:
            conn.execute(
                """
                UPDATE subscriptions
                SET saved_episodes = ?, bound_share_url = ?, bound_share_pwd = ?,
                    last_checked_at = ?, last_result = ?, updated_at = ?
                WHERE id = ?
                """,
                (
                    json.dumps(merged_eps),
                    chosen_share_url or sub.get("bound_share_url", ""),
                    chosen_share_pwd or sub.get("bound_share_pwd", ""),
                    now_str(),
                    summary,
                    now_str(),
                    sub_id,
                ),
            )

        add_log(
            title=title,
            action="subscribe_save",
            status="success",
            message=summary,
            subscription_id=sub_id,
            share_url=chosen_share_url,
            save_dir=normalized_dir,
            files_count=len(to_save),
            episodes=ep_desc,
            smartstrm_triggered=bool(legacy_result(strm_res).get("ok")),
            quark302_queued=bool(strm_res.get("queued")),
        )

        notify_body = (
            f"影视: {title}\n"
            f"新增: {ep_desc} ({len(to_save)} 个文件)\n"
            f"目录: {normalized_dir}\n"
            f"{strm_res['message']}"
        )
        await send_notification(settings.notify, f"追剧更新入库: {title}", notify_body, is_error=False)
        return {"ok": True, "updated": True, "message": summary, "save_res": save_res,
                "smartstrm": legacy_result(strm_res), "strm": strm_res}
    except Exception as e:
        msg = f"转存失败: {e}"
        _update_sub_status(sub_id, msg)
        add_log(
            title=title,
            action="subscribe_save",
            status="error",
            message=msg,
            subscription_id=sub_id,
            share_url=chosen_share_url,
            save_dir=sub["save_dir"],
        )
        await send_notification(settings.notify, f"追剧转存失败: {title}", msg, is_error=True)
        return {"ok": False, "message": msg}


def _update_sub_status(sub_id: int, message: str):
    with get_conn() as conn:
        conn.execute(
            "UPDATE subscriptions SET last_checked_at = ?, last_result = ?, updated_at = ? WHERE id = ?",
            (now_str(), message, now_str(), sub_id),
        )


def sync_subscription_jobs():
    for job in scheduler.get_jobs():
        if job.id.startswith("sub_"):
            scheduler.remove_job(job.id)

    seen_tmdb = set()
    seen_douban = set()
    seen_savedir = set()

    # Process oldest first so the original subscription keeps scheduling priority when legacy conflicts exist
    for sub in sorted(list_subscriptions(), key=lambda x: x["id"]):
        if not sub["enabled"]:
            continue

        mtype = sub.get("media_type") or "tv"
        season = sub.get("season") or 1
        tmdb_key = (mtype, sub["tmdb_id"], season) if sub.get("tmdb_id") is not None else None
        douban_key = (mtype, sub["douban_id"].strip(), season) if (sub.get("douban_id") or "").strip() else None
        dir_key = (mtype, (sub.get("save_dir") or "").strip(), season)

        if (tmdb_key and tmdb_key in seen_tmdb) or (douban_key and douban_key in seen_douban) or (dir_key in seen_savedir):
            logger.warning("Skipping duplicate conflicting subscription job sub_%s (%s)", sub["id"], sub.get("title"))
            continue

        if tmdb_key:
            seen_tmdb.add(tmdb_key)
        if douban_key:
            seen_douban.add(douban_key)
        seen_savedir.add(dir_key)

        cron_expr = (sub.get("schedule_cron") or "0 */4 * * *").strip()
        try:
            trigger = CronTrigger.from_crontab(cron_expr)
        except Exception:
            trigger = CronTrigger.from_crontab("0 */4 * * *")

        scheduler.add_job(
            run_subscription_check,
            trigger=trigger,
            args=[sub["id"]],
            id=f"sub_{sub['id']}",
            replace_existing=True,
            max_instances=1,
            coalesce=True,
        )
