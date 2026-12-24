import re
import unicodedata
from typing import Any, Dict, List, Optional
import httpx
from app.models import PanSouSettings
from app.services.quark_service import VIDEO_EXTS

QUARK_SHARE_RE = re.compile(r"https?://pan\.quark\.cn/s/([a-zA-Z0-9]+)")
YEAR_RE = re.compile(r"(?<!\d)(19[5-9]\d|20[0-3]\d)(?!\d)")


FPS_RE = re.compile(
    r"(?<!\d)(120|119\.88|100|90|60|59\.94|50|144|240)\s*[-_]?\s*(?:fps|帧|hz)(?![a-z0-9])"
    r"|(?:2160|1080|720)p(120|100|60|50)(?!\d)", re.I
)
INTERPOLATED = re.compile(r"(?<!非)(?<!无)(?<!未)(?<!不)(?:插帧|补帧|插幀|補幀)|interpolated", re.I)


def frame_hint(text):
    """Only advertised frame rates, never a measured stream property."""
    text = unicodedata.normalize("NFKC", text or "")
    rate = max((float(a or b) for a, b in FPS_RE.findall(text)), default=0)
    interpolated = bool(INTERPOLATED.search(text))
    tags = [f"{rate:g} FPS"] if rate else []
    if interpolated:
        tags.append("插帧")
    if not tags and re.search(r"高帧率|高幀率|\bHFR\b", text, re.I):
        tags.append("高帧率")
    return " · ".join(tags), 36 if interpolated or rate >= 90 else 12 if tags else 0


def frame_penalty(text, preference):
    # Respect explicit requests for high frame rates.
    return 0 if frame_hint(preference)[0] else frame_hint(text)[1]


async def ranked_shares(items, load, preference, errors):
    """Re-rank by actual filenames, only looking further when a score can improve."""
    pending = []
    for item in items:
        score = item.get("score", 0)
        while pending and pending[0][0] >= score:
            _, chosen, data = pending.pop(0)
            yield chosen, data
        try:
            data = await load(item)
        except Exception as exc:
            errors.append(str(exc))
            continue
        files = data[3]
        if not files:
            continue
        names = [f.get("file_name", "") for f in files
                 if f.get("dir") or f.get("file_name", "").lower().endswith(tuple(VIDEO_EXTS))]
        if not names:
            continue
        advertised = frame_penalty(item.get("title", ""), preference)
        found = max(frame_penalty(name, preference) for name in names)
        pending.append((score - max(0, found - advertised), item, data))
        pending.sort(key=lambda entry: entry[0], reverse=True)
    for _, item, data in pending:
        yield item, data


def extract_year(text: str) -> str:
    m = YEAR_RE.search(text or "")
    return m.group(1) if m else ""


def extract_quality_tags(text: str) -> List[str]:
    upper = (text or "").upper()
    tags = []
    checks = [
        ("4K", ["4K", "2160P", "UHD"]),
        ("HDR", ["HDR", "DV", "杜比视界"]),
        ("高码", ["REMUX", "原盘", "HQ", "高码"]),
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
    return score - frame_penalty(title, keyword + " " + quality_prefer)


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
            "frame_hint": frame_hint(title)[0],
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
