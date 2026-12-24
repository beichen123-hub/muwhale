import asyncio
import re
from typing import Any, Dict, List, Optional, Tuple
import httpx
from app.models import QuarkSettings

QUARK_API = "https://drive-pc.quark.cn/1/clouddrive"
QUARK_BASE_PARAMS = {"pr": "ucpro", "fr": "pc", "uc_param_str": ""}

VIDEO_EXTS = {".mp4", ".mkv", ".avi", ".ts", ".flv", ".mov", ".wmv", ".m2ts", ".rmvb", ".webm", ".iso"}
SUB_EXTS = {".srt", ".ass", ".ssa", ".vtt", ".sup"}

SHARE_ID_RE = re.compile(r"/s/([a-zA-Z0-9]+)")
EPISODE_PATTERNS = [
    re.compile(r"S\d{1,2}E(\d{1,3})", re.IGNORECASE),
    re.compile(r"(?:^|[\s._\-\[\(])EP?(\d{1,3})(?:[\s._\-\]\)]|$)", re.IGNORECASE),
    re.compile(r"第\s*(\d{1,3})\s*[集话期]"),
    re.compile(r"\[(\d{1,3})(?:v\d)?\]"),
]


def parse_share_id(share_url: str) -> str:
    m = SHARE_ID_RE.search(share_url or "")
    if not m:
        raise ValueError(f"无效的夸克分享链接: {share_url}")
    return m.group(1)


def extract_episode_number(filename: str) -> Optional[int]:
    for pattern in EPISODE_PATTERNS:
        m = pattern.search(filename or "")
        if m:
            try:
                num = int(m.group(1))
                if 0 < num < 2000:
                    return num
            except ValueError:
                pass
    return None


def is_ad_or_junk(filename: str, settings: QuarkSettings) -> bool:
    if not settings.filter_ads:
        return False
    lower = (filename or "").lower()
    keywords = [k.strip().lower() for k in settings.ad_keywords.split(",") if k.strip()]
    if any(k in lower for k in keywords):
        return True
    # Filter obvious non-media promotional files
    junk_exts = {".txt", ".url", ".html", ".htm", ".apk", ".exe", ".jpg", ".jpeg", ".png", ".gif", ".pdf", ".docx"}
    for ext in junk_exts:
        if lower.endswith(ext):
            return True
    return False


def is_media_file(filename: str) -> bool:
    lower = (filename or "").lower()
    return any(lower.endswith(ext) for ext in VIDEO_EXTS | SUB_EXTS)


class QuarkClient:
    def __init__(self, cookie: str):
        self.cookie = (cookie or "").strip()
        if not self.cookie:
            raise ValueError("尚未配置夸克网盘 Cookie")
        self.headers = {
            "Cookie": self.cookie,
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
            ),
            "Referer": "https://pan.quark.cn/",
            "Origin": "https://pan.quark.cn",
        }

    async def verify_account(self) -> Dict[str, Any]:
        async with httpx.AsyncClient(timeout=15, headers=self.headers) as client:
            acc_resp = await client.get("https://pan.quark.cn/account/info", params={"fr": "pc", "platform": "pc"})
            acc_data = acc_resp.json()
            if not acc_data.get("success") or not acc_data.get("data"):
                return {"ok": False, "message": "Cookie 无效或已过期，请重新获取"}

            nickname = acc_data["data"].get("nickname", "夸克用户")
            mem_resp = await client.get(
                f"{QUARK_API}/member",
                params={**QUARK_BASE_PARAMS, "fetch_subscribe": "true", "_ch": "home", "fetch_identity": "true"},
            )
            mem_data = mem_resp.json().get("data", {})
            total_cap = mem_data.get("total_capacity", 0)
            used_cap = mem_data.get("use_capacity", 0)
            member_type = mem_data.get("member_type", "")

            return {
                "ok": True,
                "nickname": nickname,
                "member_type": member_type,
                "total_gb": round(total_cap / (1024**3), 2) if total_cap else 0,
                "used_gb": round(used_cap / (1024**3), 2) if used_cap else 0,
                "free_gb": round((total_cap - used_cap) / (1024**3), 2) if total_cap else 0,
                "message": f"已登录: {nickname}",
            }

    async def list_dir(self, pdir_fid: str = "0", size: int = 100) -> List[Dict[str, Any]]:
        params = {
            **QUARK_BASE_PARAMS,
            "pdir_fid": pdir_fid,
            "_page": 1,
            "_size": size,
            "_fetch_total": 1,
            "_sort": "file_type:asc,file_name:asc",
        }
        async with httpx.AsyncClient(timeout=15, headers=self.headers) as client:
            resp = await client.get(f"{QUARK_API}/file/sort", params=params)
            data = resp.json()
            if data.get("code") != 0:
                raise RuntimeError(data.get("message") or "读取夸克目录失败")
            return data.get("data", {}).get("list", [])

    async def create_dir(self, pdir_fid: str, dir_name: str) -> str:
        payload = {
            "pdir_fid": pdir_fid,
            "file_name": dir_name,
            "dir_path": "",
            "dir_init_lock": False,
        }
        async with httpx.AsyncClient(timeout=15, headers=self.headers) as client:
            resp = await client.post(f"{QUARK_API}/file", params=QUARK_BASE_PARAMS, json=payload)
            data = resp.json()
            if data.get("code") != 0:
                raise RuntimeError(data.get("message") or f"创建目录 {dir_name} 失败")
            return data["data"]["fid"]

    async def ensure_path(self, path: str) -> Tuple[str, str]:
        segments = [seg.strip() for seg in (path or "/").split("/") if seg.strip()]
        current_fid = "0"
        for seg in segments:
            items = await self.list_dir(current_fid, size=200)
            matched = next((i for i in items if i.get("dir") and i.get("file_name") == seg), None)
            if matched:
                current_fid = matched["fid"]
            else:
                current_fid = await self.create_dir(current_fid, seg)
        normalized = "/" + "/".join(segments) if segments else "/"
        return current_fid, normalized

    async def get_stoken(self, pwd_id: str, passcode: str = "") -> Tuple[str, str]:
        payload = {"pwd_id": pwd_id, "passcode": passcode or ""}
        async with httpx.AsyncClient(timeout=15, headers=self.headers) as client:
            resp = await client.post(f"{QUARK_API}/share/sharepage/token", params=QUARK_BASE_PARAMS, json=payload)
            data = resp.json()
            if data.get("code") != 0:
                raise RuntimeError(data.get("message") or "分享链接无效或提取码错误")
            d = data.get("data", {})
            return d.get("stoken", ""), d.get("title", "")

    async def list_share_files(
        self,
        pwd_id: str,
        stoken: str,
        pdir_fid: str = "0",
        size: int = 100,
    ) -> List[Dict[str, Any]]:
        params = {
            **QUARK_BASE_PARAMS,
            "pwd_id": pwd_id,
            "stoken": stoken,
            "pdir_fid": pdir_fid,
            "force": 0,
            "_page": 1,
            "_size": size,
            "_fetch_banner": 0,
            "_fetch_share": 0,
            "_fetch_total": 1,
            "_sort": "file_type:asc,updated_at:desc",
        }
        async with httpx.AsyncClient(timeout=15, headers=self.headers) as client:
            resp = await client.get(f"{QUARK_API}/share/sharepage/detail", params=params)
            data = resp.json()
            if data.get("code") != 0:
                raise RuntimeError(data.get("message") or "获取分享文件列表失败")
            return data.get("data", {}).get("list", [])

    async def preview_share(self, share_url: str, passcode: str = "", pdir_fid: str = "0") -> Dict[str, Any]:
        pwd_id = parse_share_id(share_url)
        stoken, share_title = await self.get_stoken(pwd_id, passcode)
        items = await self.list_share_files(pwd_id, stoken, pdir_fid=pdir_fid)
        files = []
        for it in items:
            fname = it.get("file_name", "")
            files.append(
                {
                    "fid": it.get("fid"),
                    "share_fid_token": it.get("share_fid_token"),
                    "file_name": fname,
                    "size": it.get("size", 0),
                    "dir": bool(it.get("dir")),
                    "episode": None if it.get("dir") else extract_episode_number(fname),
                }
            )
        return {
            "pwd_id": pwd_id,
            "stoken": stoken,
            "share_title": share_title,
            "pdir_fid": pdir_fid,
            "files": files,
        }

    async def save_share_files(
        self,
        pwd_id: str,
        stoken: str,
        to_pdir_fid: str,
        fid_list: List[str],
        fid_token_list: List[str],
        pdir_fid: str = "0",
    ) -> Dict[str, Any]:
        if not fid_list:
            return {"ok": False, "message": "没有可转存的文件"}

        payload = {
            "fid_list": fid_list,
            "fid_token_list": fid_token_list,
            "to_pdir_fid": to_pdir_fid,
            "pwd_id": pwd_id,
            "stoken": stoken,
            "pdir_fid": pdir_fid,
            "scene": "link",
        }
        async with httpx.AsyncClient(timeout=20, headers=self.headers) as client:
            resp = await client.post(f"{QUARK_API}/share/sharepage/save", params=QUARK_BASE_PARAMS, json=payload)
            data = resp.json()
            if data.get("code") != 0:
                raise RuntimeError(data.get("message") or "夸克转存提交失败")

            task_id = data.get("data", {}).get("task_id")
            if not task_id:
                return {"ok": True, "message": "转存完成", "count": len(fid_list)}

            for retry in range(20):
                await asyncio.sleep(1.0)
                t_resp = await client.get(
                    f"{QUARK_API}/task",
                    params={**QUARK_BASE_PARAMS, "task_id": task_id, "retry_index": retry},
                )
                t_data = t_resp.json()
                status = t_data.get("data", {}).get("status")
                if status == 2:
                    return {"ok": True, "message": "转存成功", "count": len(fid_list)}
                if status == 3:
                    raise RuntimeError(t_data.get("message") or "夸克后台转存任务失败")

            return {"ok": True, "pending": True, "message": "转存任务已提交（后台处理中）", "count": len(fid_list)}

    async def collect_save_candidates(
        self,
        pwd_id: str,
        stoken: str,
        quark_settings: QuarkSettings,
        pdir_fid: str = "0",
        max_depth: int = 2,
    ) -> Tuple[str, List[Dict[str, Any]]]:
        """If root only contains a single folder, descend into it so we can filter ads & track episodes."""
        items = await self.list_share_files(pwd_id, stoken, pdir_fid=pdir_fid)
        current_pdir = pdir_fid
        depth = 0
        while depth < max_depth:
            dirs = [i for i in items if i.get("dir")]
            files = [i for i in items if not i.get("dir") and not is_ad_or_junk(i.get("file_name", ""), quark_settings)]
            if len(dirs) == 1 and len(files) == 0:
                current_pdir = dirs[0]["fid"]
                items = await self.list_share_files(pwd_id, stoken, pdir_fid=current_pdir)
                depth += 1
            else:
                break

        filtered = []
        for it in items:
            fname = it.get("file_name", "")
            if is_ad_or_junk(fname, quark_settings):
                continue
            filtered.append(it)
        return current_pdir, filtered
