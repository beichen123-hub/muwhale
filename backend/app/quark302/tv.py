"""Optional read-only Quark TV integration via the independently running OpenList HTTP API.
No mobile request parameters or provider credentials are exposed by CineFlow.
"""
import asyncio
import hashlib
import json
import os
import re
from urllib.parse import urlsplit

from aiohttp import ClientTimeout

from .drive import Link, Problem, safe_cdn

TV_ACCOUNT = "quarktv"
TV_PREFIX = "/QuarkTV"
MOUNT = "/cineflow-tv"
MARKER = "CineFlow private TV storage"
QR = re.compile(r"data:image/(?:png|jpeg|jpg);base64,[A-Za-z0-9+/=]{20,1400000}")


def tv_path(path):
    if not isinstance(path, str) or not path.startswith("/") or len(path) > 4096:
        raise Problem("无效的网盘路径")
    parts = path.split("/")[1:]
    if any(p in (".", "..") or "\\" in p or any(ord(c) < 32 for c in p) for p in parts):
        raise Problem("无效的网盘路径")
    return "/" + "/".join(p for p in parts if p)


class TVBridge:
    def __init__(self, http, db, *, url=None, password=None, aid=TV_ACCOUNT):
        self.http, self.db = http, db
        if aid != TV_ACCOUNT and not re.fullmatch(r"tv_[a-f0-9]{16}", aid):
            raise Problem("存储标识无效")
        self.aid = aid
        self.mount = MOUNT if aid == TV_ACCOUNT else MOUNT + "-" + aid
        self.marker = MARKER if aid == TV_ACCOUNT else MARKER + " " + aid
        self.url = (url if url is not None else os.getenv("Q302_TV_URL", "")).rstrip("/")
        self.password = password if password is not None else os.getenv("Q302_TV_PASSWORD", "")
        self.token = ""
        self.lock = asyncio.Lock()
        self.storage_lock = asyncio.Lock()
        self._last_qr = ""
        self.db.execute("CREATE TABLE IF NOT EXISTS tv_paths (fid TEXT PRIMARY KEY, path TEXT NOT NULL, storage_id INTEGER NOT NULL)")
        self.db.commit()
        if self.url:
            u = urlsplit(self.url)
            if u.scheme not in ("http", "https") or not u.hostname or u.path or u.username or u.query or u.fragment:
                raise Problem("TV 服务地址配置无效")

    @property
    def available(self):
        return bool(self.url and self.password)

    async def _request(self, path, method="GET", body=None, params=None, token=None):
        if not self.available:
            raise Problem("未部署 TV 授权组件")
        headers = {"Authorization": token} if token else {}
        async with self.http.request(method, self.url + path, json=body, params=params, headers=headers,
                                     allow_redirects=False, timeout=ClientTimeout(total=18)) as r:
            if r.status not in (200, 400, 401, 403, 500):
                raise Problem("TV 授权组件连接失败")
            raw = await r.json(content_type=None)
            if not isinstance(raw, dict):
                raise Problem("TV 授权组件返回格式异常")
            return raw

    async def login(self):
        async with self.lock:
            if not self.token:
                r = await self._request("/api/auth/login", "POST", {"username": "admin", "password": self.password})
                token = (r.get("data") or {}).get("token") if r.get("code") == 200 else None
                if not isinstance(token, str) or not token:
                    raise Problem("TV 授权组件登录失败，请检查本地部署密码")
                self.token = token
        return self.token

    async def api(self, path, method="GET", body=None, params=None, *, tolerate=False):
        token = await self.login()
        r = await self._request(path, method, body, params, token)
        if r.get("code") == 401:
            if self.token == token:
                self.token = ""
            r = await self._request(path, method, body, params, await self.login())
        if r.get("code") != 200 and not tolerate:
            why = str(r.get("message") or "").lower()
            if "object not found" in why or "dir not found" in why or "目录不存在" in why:
                raise Problem("网盘目录不存在，请从目录列表选择")
            if "设备数超限" in why or "device limit" in why:
                raise Problem("夸克提示设备数超限，请检查官方 App 的设备管理")
            if "refresh token" in why or "unauthorized" in why:
                raise Problem("TV 授权已失效，请重新授权")
            if path.startswith("/api/fs/"):
                raise Problem("夸克 TV 文件接口读取失败，请稍后刷新目录")
            raise Problem("TV 授权组件未完成操作，请检查扫码状态")
        return r

    async def storage(self):
        r = await self.api("/api/admin/storage/list", params={"page": 1, "per_page": 100})
        for row in (r.get("data") or {}).get("content", []):
            if row.get("mount_path") == self.mount:
                if row.get("driver") != "QuarkTV" or row.get("remark") != self.marker:
                    raise Problem("TV 固定挂载路径已被其他存储占用")
                return row
        return None

    async def status(self):
        row = await self.storage()
        if not row:
            return {"state": "unbound", "qr": ""}
        raw = str(row.get("status") or "")
        qr = QR.search(raw)
        if qr:
            self._last_qr = qr.group(0)
            return {"state": "scan", "qr": self._last_qr}
        if not row.get("disabled") and raw.lower() == "work":
            return {"state": "ready", "qr": ""}
        if "设备数超限" in raw or "device limit" in raw.lower():
            self._last_qr = ""
            return {"state": "device_limit", "qr": ""}
        if "refresh token is empty" in raw.lower() or "refresh token is invalid" in raw.lower():
            self._last_qr = ""
            return {"state": "token_invalid", "qr": ""}
        if "用户未确认" in raw and self._last_qr:
            return {"state": "scan", "qr": self._last_qr}
        if "过期" in raw or "expired" in raw.lower():
            self._last_qr = ""
            return {"state": "expired", "qr": ""}
        return {"state": "pending", "qr": ""}

    async def _renew_unbound(self, row, *, reset_failed=False):
        # The driver persists its QR query token, even after expiry. Clearing only
        # that token requests a new QR. Never clear a real account credential.
        try:
            addition = json.loads(row.get("addition") or "{}")
        except (TypeError, ValueError):
            raise Problem("无法确认 TV 授权状态，请检查授权组件") from None
        if not isinstance(addition, dict) or (addition.get("refresh_token") and not reset_failed) or self.db.execute(
            "SELECT 1 FROM tv_paths WHERE storage_id=? LIMIT 1", (int(row["id"]),)
        ).fetchone():
            raise Problem("已有 TV 授权或索引，不能自动重新绑定")
        addition["query_token"] = ""
        if reset_failed:
            addition["refresh_token"] = ""
        self._last_qr = ""
        updated = dict(row, addition=json.dumps(addition))
        await self.api("/api/admin/storage/update", "POST", updated, tolerate=True)
        return await self.status()

    async def start(self):
        async with self.storage_lock:
            row = await self.storage()
            if row:
                state = await self.status()
                if state["state"] in ("ready", "device_limit", "token_invalid"):
                    return state
                return await self._renew_unbound(row)
            await self.api("/api/admin/storage/create", "POST", {
                "mount_path": self.mount, "driver": "QuarkTV", "remark": self.marker,
                "cache_expiration": 1, "web_proxy": False, "webdav_policy": "302_redirect",
                "enable_sign": True, "disable_index": True, "addition": json.dumps({"root_folder_id": "0", "link_method": "streaming"})
            }, tolerate=True)
            return await self.status()

    async def reset_failed(self):
        # Only an explicit user action, for a rejected binding with no indexed files.
        async with self.storage_lock:
            row = await self.storage()
            if not row or (await self.status())["state"] not in ("device_limit", "token_invalid"):
                raise Problem("仅能重置失败的 TV 授权")
            return await self._renew_unbound(row, reset_failed=True)

    async def confirm(self):
        async with self.storage_lock:
            row = await self.storage()
            if not row:
                raise Problem("请先生成电视扫码授权")
            s = await self.status()
            if s["state"] in ("ready", "device_limit", "token_invalid"):
                return s
            if s["state"] == "expired":
                return await self._renew_unbound(row)
            # Documented OpenList TV flow: after the owner scans, disable/enable this managed storage only.
            sid = int(row["id"])
            if not row.get("disabled"):
                await self.api("/api/admin/storage/disable", "POST", params={"id": sid})
            await self.api("/api/admin/storage/enable", "POST", params={"id": sid}, tolerate=True)
            s = await self.status()
            if s["state"] == "expired":
                latest = await self.storage()
                if latest:
                    return await self._renew_unbound(latest)
            return s

    async def ready_id(self):
        row = await self.storage()
        if not row or row.get("disabled") or str(row.get("status")).lower() != "work":
            raise Problem("请先在云幕完成夸克 TV 扫码授权")
        return int(row["id"])

    async def _page(self, path, page):
        return (await self.api("/api/fs/list", "POST", {"path": self.mount + ("" if path == "/" else path),
                "password": "", "page": page, "per_page": 100, "refresh": False})).get("data") or {}

    async def folders(self, path, page=1):
        path = tv_path(path)
        await self.ready_id()
        d = await self._page(path, page)
        rows = d.get("content") or []
        folders = []
        for row in rows:
            name = row.get("name")
            if row.get("is_dir") and isinstance(name, str) and name and "/" not in name and "\\" not in name and name not in (".", ".."):
                folders.append({"name": name, "path": tv_path(path.rstrip("/") + "/" + name)})
        total = d.get("total") or 0
        return {"path": path, "folders": folders, "page": page, "more": len(rows) == 100 and (not total or page * 100 < total)}

    async def preflight(self, path):
        path = tv_path(path)
        if path == "/":
            raise Problem("请选择具体影视目录，不要同步整个网盘")
        await self.ready_id()
        await self._page(path, 1)
        return path

    async def list_path(self, path):
        path = tv_path(path)
        sid = await self.ready_id()
        page = 1
        while page <= 10000:
            d = await self._page(path, page)
            rows = d.get("content") or []
            for row in rows:
                name = row.get("name")
                if not isinstance(name, str) or not name or "/" in name or "\\" in name or name in (".",".."):
                    continue
                remote = tv_path(path.rstrip("/") + "/" + name)
                directory = bool(row.get("is_dir"))
                fid = remote if directory else hashlib.sha256(f"{sid}:{remote}".encode()).hexdigest()
                if not directory:
                    self.db.execute("INSERT OR IGNORE INTO tv_paths VALUES(?,?,?)", (fid, remote, sid))
                yield {"fid": fid, "file_name": name, "dir": directory}
            total = d.get("total") or 0
            if not rows or len(rows) < 100 or (total and page * 100 >= total):
                break
            page += 1
        else:
            raise Problem("TV 目录过大，请选择更小的子目录")
        self.db.commit()

    async def direct(self, fid):
        sid = await self.ready_id()
        row = self.db.execute("SELECT path, storage_id FROM tv_paths WHERE fid=?", (fid,)).fetchone()
        if not row or row[1] != sid:
            raise Problem("TV 索引不属于当前存储，请重新同步")
        path = self.mount + tv_path(row[0])
        r = await self.api("/api/fs/get", "POST", {"path": path, "password": ""})
        info = r.get("data") or {}
        raw = info.get("raw_url")
        # Only a direct provider CDN URL can be returned to Emby; never forward sidecar credentials or local proxy URLs.
        try:
            url = safe_cdn(raw)
        except (Problem, ValueError):
            raise Problem("TV 未返回安全的夸克 CDN 直链，已拒绝中转") from None
        if info.get("header") or info.get("headers"):
            raise Problem("TV 直链要求额外请求头，无法安全提供纯 302")
        hls = urlsplit(url).path.lower().endswith(".m3u8")
        return Link(url, "TV HLS 转码直连" if hls else "TV 文件直连", hls)


class TVDrive:
    def __init__(self, bridge):
        self.bridge = bridge
        self.account = {"mode": "direct", "force": "", "rewrite": False}

    async def folder(self, path):
        return tv_path(path)

    async def listing(self, folder):
        async for item in self.bridge.list_path(folder):
            yield item

    async def play(self, fid):
        return await self.bridge.direct(fid)
