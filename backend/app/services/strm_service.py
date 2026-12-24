"""Dispatch only after a successful transfer. Never retry a transfer for a sync error."""
from app.quark302.runtime import runtime
from app.quark302.library import ACCOUNT, message
from app.services.smartstrm_service import trigger_smartstrm


async def after_transfer(settings, path, category, folder, transfer, enabled=True):
    if not enabled:
        return {"ok": False, "skipped": True, "provider": "none", "message": "已跳过 STRM 同步"}
    lib = runtime.lib
    if lib and lib.config["enabled"] and lib.config.get("transfer_tv_aid"):
        try:
            aid=lib.config["transfer_tv_aid"]
            if aid not in lib.clients or lib.cookie_binding(settings.quark.cookie) != lib.config.get("transfer_cookie_binding"):
                raise RuntimeError("storage binding changed")
            n=lib.storage_tasks.request_transfer(aid,path,pending=bool(transfer.get("pending")))
            return {"provider":"quark302","ok":True,"queued":True,"message":f"转存成功，已安排 {n} 个对应播放账号的 STRM 同步任务"}
        except Exception as e:
            return {"provider":"quark302","ok":False,"message":"转存成功，STRM 联动未触发："+(message(e) if not isinstance(e,RuntimeError) else "主账号绑定已变化，请重新确认对应播放账号")}
    if runtime.lib and runtime.lib.config["enabled"] and ACCOUNT in runtime.lib.clients:
        try:
            if settings.quark.cookie.strip() != runtime.lib.configured_cookie:
                return {"provider": "quark302", "ok": False, "message": "夸克账号已变更，请手动同步"}
            pending = bool(transfer.get("pending"))
            runtime.lib.enqueue(path, folder, delay=30 if pending else 1)
            msg = "已加入 Quark302 同步队列"
            if pending:
                msg += "，等待夸克完成转存"
            if runtime.error:
                msg += "，代理未启动，请检查播放页"
            return {"provider": "quark302", "ok": True, "queued": True, "message": msg}
        except Exception as e:
            return {"provider": "quark302", "ok": False, "message": "Quark302 入队失败 · " + message(e)}
    result = await trigger_smartstrm(settings.smartstrm, path, category=category)
    return {**result, "provider": "smartstrm"}


def legacy_result(result):
    if result["provider"] == "quark302":
        return {"ok": False, "skipped": True, "message": "已由内置 Quark302 接管"}
    return result
