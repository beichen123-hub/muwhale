import re
from typing import Any, Dict, List, Optional
import httpx
from app.models import PanSouSettings

QUARK_SHARE_RE = re.compile(r"https?://pan\.quark\.cn/s/([a-zA-Z0-9]+)")
YEAR_RE = re.compile(r"(?<!\d)(19[5-9]\d|20[0-3]\d)(?!\d)")


def extract_year(text: str) -> str:
    m = YEAR_RE.search(text or "")
    return m.group(1) if m else ""


def extract_quality_tags(text: str) -> List[str]:
    upper = (text or "").upper()
    tags = []
    checks = [
        ("4K", ["4K", "2160P", "UHD"]),
        ("HDR", ["HDR", "DV", "杜比视界"]),
        ("高码", ["REMUX", "原盘", "HQ", "高码", "60FPS", "120FPS"]),
        ("1080P", ["1080P", "FHD", "蓝光"]),
        ("全集", ["全集", "全", "完结", "更至"]),
    ]
    for label, kws in checks:
        if any(k in upper for k in kws):
            tags.append(label)
    return tags


def score_quark_item(item: Dict[str, Any], keyword: str, quality_prefer: str = "4K,2160P,1080P") -> int:
    title = (item.get("note") or item.get("work_title") or item.get("title") or "").strip()
    upper = title.upper()
    score = 0

    if keyword and keyword.lower() in title.lower():
        score += 40

    prefs = [p.strip().upper() for p in quality_prefer.split(",") if p.strip()]
    for idx, p in enumerate(prefs):
        if p in upper:
            score += max(30 - idx * 8, 5)

    if any(k in upper for k in ["4K", "2160P"]):
        score += 20
    elif "1080P" in upper:
        score += 10

    if any(k in upper for k in ["全集", "完结", "更新", "更至", "合集"]):
        score += 12

    if any(k in upper for k in ["预告", "花絮", "OST", "原声"]):
        score -= 30

    if item.get("datetime"):
        score += 5
    return score


async def search_quark_resources(
    pansou: PanSouSettings,
    keyword: str,
    refresh: bool = False,
    quality_prefer: str = "4K,2160P,1080P",
) -> List[Dict[str, Any]]:
    base = pansou.base_url.rstrip("/")
    if not base:
        raise ValueError("尚未配置 PanSou 服务地址")

    headers: Dict[str, str] = {}
    if pansou.token:
        headers["Authorization"] = f"Bearer {pansou.token}"

    params = {
        "kw": keyword,
        "res": "merge",
    }
    if refresh:
        params["refresh"] = "true"

    async with httpx.AsyncClient(timeout=pansou.timeout, follow_redirects=True) as client:
        resp = await client.get(f"{base}/api/search", params=params, headers=headers)
        resp.raise_for_status()
        payload = resp.json()

    data = payload.get("data") if isinstance(payload, dict) else {}
    raw_items: List[Dict[str, Any]] = []

    if isinstance(data, dict):
        merged = data.get("merged_by_type") or {}
        if isinstance(merged, dict) and isinstance(merged.get("quark"), list):
            raw_items.extend(merged["quark"])
        elif isinstance(data.get("results"), list):
            for entry in data["results"]:
                for link in entry.get("links") or []:
                    if link.get("type") == "quark" or "pan.quark.cn" in (link.get("url") or ""):
                        raw_items.append(
                            {
                                "url": link.get("url", ""),
                                "password": link.get("password", ""),
                                "note": entry.get("title") or entry.get("content") or "",
                                "datetime": entry.get("datetime", ""),
                                "source": entry.get("channel") or entry.get("source") or "",
                            }
                        )

    seen_urls = set()
    normalized: List[Dict[str, Any]] = []
    for item in raw_items:
        url = (item.get("url") or "").strip()
        m = QUARK_SHARE_RE.search(url)
        if not m:
            continue
        clean_url = f"https://pan.quark.cn/s/{m.group(1)}"
        if clean_url in seen_urls:
            continue
        seen_urls.add(clean_url)

        title = (item.get("note") or item.get("work_title") or item.get("title") or keyword).strip()
        entry = {
            "url": clean_url,
            "pwd_id": m.group(1),
            "password": (item.get("password") or "").strip(),
            "title": title,
            "year": extract_year(title),
            "datetime": item.get("datetime") or "",
            "source": item.get("source") or item.get("channel") or "PanSou",
            "tags": extract_quality_tags(title),
        }
        entry["score"] = score_quark_item(item, keyword, quality_prefer)
        normalized.append(entry)

    normalized.sort(key=lambda x: (x["score"], x.get("datetime", "")), reverse=True)
    return normalized


async def test_pansou_connection(pansou: PanSouSettings) -> Dict[str, Any]:
    base = pansou.base_url.rstrip("/")
    if not base:
        return {"ok": False, "message": "PanSou 地址不能为空"}
    headers = {"Authorization": f"Bearer {pansou.token}"} if pansou.token else {}
    try:
        async with httpx.AsyncClient(timeout=10, follow_redirects=True) as client:
            resp = await client.get(f"{base}/api/search", params={"kw": "测试", "res": "merge"}, headers=headers)
            if resp.status_code == 200:
                return {"ok": True, "message": f"连接成功 (HTTP 200)"}
            return {"ok": False, "message": f"HTTP {resp.status_code}: {resp.text[:160]}"}
    except Exception as e:
        return {"ok": False, "message": f"连接失败: {e}"}
