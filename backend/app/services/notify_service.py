from typing import Any, Dict, List
from urllib.parse import quote
import httpx
from app.models import NotifySettings


async def send_notification(
    settings: NotifySettings,
    title: str,
    content: str,
    is_error: bool = False,
    force: bool = False,
) -> Dict[str, Any]:
    if not force:
        if not settings.enabled:
            return {"ok": True, "skipped": True, "results": []}
        if is_error and not settings.on_error:
            return {"ok": True, "skipped": True, "results": []}
        if not is_error and not settings.on_success:
            return {"ok": True, "skipped": True, "results": []}

    results: List[Dict[str, Any]] = []
    async with httpx.AsyncClient(timeout=15, follow_redirects=True) as client:
        if settings.telegram_enabled and settings.telegram_bot_token and settings.telegram_chat_id:
            try:
                api_base = (settings.telegram_api_base or "https://api.telegram.org").rstrip("/")
                url = f"{api_base}/bot{settings.telegram_bot_token}/sendMessage"
                resp = await client.post(
                    url,
                    json={
                        "chat_id": settings.telegram_chat_id,
                        "text": f"<b>{title}</b>\n{content}",
                        "parse_mode": "HTML",
                    },
                )
                results.append({"channel": "Telegram", "ok": resp.status_code == 200, "detail": resp.text[:120]})
            except Exception as e:
                results.append({"channel": "Telegram", "ok": False, "detail": str(e)})

        if settings.wecom_enabled and settings.wecom_webhook_url:
            try:
                resp = await client.post(
                    settings.wecom_webhook_url,
                    json={
                        "msgtype": "markdown",
                        "markdown": {"content": f"### {title}\n{content}"},
                    },
                )
                results.append({"channel": "企业微信", "ok": resp.status_code == 200, "detail": resp.text[:120]})
            except Exception as e:
                results.append({"channel": "企业微信", "ok": False, "detail": str(e)})

        if settings.bark_enabled and settings.bark_url:
            try:
                base = settings.bark_url.rstrip("/")
                url = f"{base}/{quote(title)}/{quote(content)}"
                resp = await client.get(url)
                results.append({"channel": "Bark", "ok": resp.status_code == 200, "detail": resp.text[:120]})
            except Exception as e:
                results.append({"channel": "Bark", "ok": False, "detail": str(e)})

        if settings.webhook_enabled and settings.webhook_url:
            try:
                resp = await client.post(
                    settings.webhook_url,
                    json={"title": title, "content": content, "level": "error" if is_error else "info"},
                )
                results.append({"channel": "Webhook", "ok": 200 <= resp.status_code < 300, "detail": resp.text[:120]})
            except Exception as e:
                results.append({"channel": "Webhook", "ok": False, "detail": str(e)})

    if not results:
        return {"ok": False, "message": "未启用或未完整配置任何通知渠道", "results": []}

    ok_count = sum(1 for r in results if r["ok"])
    return {
        "ok": ok_count > 0,
        "message": f"通知发送完成 ({ok_count}/{len(results)} 成功)",
        "results": results,
    }
