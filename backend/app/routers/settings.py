from fastapi import APIRouter
from app.models import AppSettings, PanSouSettings, QuarkSettings, TestNotifyRequest, TestSmartStrmRequest
from app.services.notify_service import send_notification
from app.services.pansou_service import test_pansou_connection
from app.services.quark_service import QuarkClient
from app.services.settings_service import get_settings, save_settings
from app.services.smartstrm_service import trigger_smartstrm

router = APIRouter(prefix="/api/settings", tags=["settings"])


@router.get("")
async def read_settings():
    return get_settings().model_dump()


@router.put("")
async def update_settings(payload: AppSettings):
    saved = save_settings(payload)
    return {"ok": True, "settings": saved.model_dump()}


@router.post("/test/pansou")
async def test_pansou(cfg: PanSouSettings):
    return await test_pansou_connection(cfg)


@router.post("/test/quark")
async def test_quark(cfg: QuarkSettings):
    try:
        quark = QuarkClient(cfg.cookie)
        return await quark.verify_account()
    except Exception as e:
        return {"ok": False, "message": str(e)}


@router.post("/test/smartstrm")
async def test_smartstrm(req: TestSmartStrmRequest):
    cfg = req.settings or get_settings().smartstrm
    return await trigger_smartstrm(cfg, savepath=req.savepath, category=req.category)


@router.post("/test/notify")
async def test_notify(req: TestNotifyRequest):
    cfg = req.settings or get_settings().notify
    return await send_notification(
        cfg,
        title="云幕 · CineFlow 测试通知",
        content="消息通知配置正常！后续追剧自动入库与 SmartStrm 联动状态将通过此渠道推送。",
        force=True,
    )
