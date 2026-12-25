import asyncio
from collections import deque
import hashlib
import hmac
import json
import os
from pathlib import Path
import re
import secrets
import sqlite3
import time
from urllib.parse import urlsplit

from .drive import LEVELS, Problem, Quark, is_dir, mobile_params
from .tv import TV_ACCOUNT, TV_PREFIX, TVBridge, TVDrive
from .storage_tasks import StorageTasks
from .cookie_stores import CookieStores
from .emby_sync import EmbySync

ID = re.compile(r"[A-Za-z0-9_-]{1,100}")
MEDIA = {".mp4", ".mkv", ".mov", ".avi", ".flv", ".ts", ".m2ts", ".webm", ".m4v", ".wmv", ".rmvb", ".mpg"}
CLIENTS = ("Hills", "Yamby", "Infuse", "VidHub", "SenPlayer", "Filmly", "Kodi", "AfuseKt",
           "Emby", "Jellyfin", "mpv", "VLC", "FFmpeg", "Lavf", "Chrome", "Firefox", "Safari", "其他")
HLS_REWRITE_CLIENTS = frozenset({"Hills", "Yamby"})
ACCOUNT = "cineflow"
DEFAULTS = dict(enabled=False, base="", emby="", fntv="", mount="/strm", mode="auto",
                quality="dolby_vision", mobile="", force="", rewrite=True, rules={}, tv_enabled=False, transfer_tv_aid="", transfer_cookie_binding="", emby_refresh=False, emby_key="", primary_name="主存储账号（设置页）")


def component(name):
    text = re.sub(r'[\\/:*?"<>|\x00-\x1f]', "_", str(name)).strip(" .")
    if not text or text.split(".")[0].upper() in {"CON", "PRN", "AUX", "NUL", *(
            f"{p}{n}" for p in ("COM", "LPT") for n in range(10))}:
        text = "_" + text
    return text


def origin(value):
    if not value:
        return ""
    u = urlsplit(value)
    if (u.scheme not in ("http", "https") or u.username is not None or not u.hostname
            or u.path.strip("/") or u.query or u.fragment or u.port == 0 or re.search(r"[\s\\]", value)):
        raise Problem("服务地址只填写 http(s)://主机名:端口")
    return value.rstrip("/")


def atomic(path, body, private=False):
    tmp = path.with_suffix("." + secrets.token_hex(5) + ".tmp")
    try:
        with os.fdopen(os.open(tmp, os.O_CREAT | os.O_EXCL | os.O_WRONLY,
                               0o600 if private else 0o640), "w", encoding="utf8") as stream:
            stream.write(body)
        tmp.replace(path)
    finally:
        tmp.unlink(missing_ok=True)


def message(exc):
    if isinstance(exc, Problem):
        return str(exc)
    if isinstance(exc, TimeoutError):
        return "请求超时"
    if isinstance(exc, OSError):
        return "网络或文件访问失败，请检查连接与目录权限"
    return "响应格式异常或配置无效"


class Library:
    def __init__(self, folder, output, http, cookie):
        self.output = output.resolve()
        self.http = http
        folder.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.path = folder / "settings.json"
        key_file = folder / "signing.key"
        if not key_file.exists():
            atomic(key_file, secrets.token_urlsafe(32), private=True)
        self.key = key_file.read_bytes().strip()
        if not self.key:
            raise Problem("签名密钥为空")
        self.db = sqlite3.connect(folder / "index.db")
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS files (aid TEXT, fid TEXT, path TEXT UNIQUE, PRIMARY KEY(aid,fid));
            CREATE TABLE IF NOT EXISTS pending (
                path TEXT PRIMARY KEY, folder TEXT, due REAL, attempt INTEGER, stamp TEXT
            );
        """)
        if "aid" not in {r[1] for r in self.db.execute("PRAGMA table_info(pending)")}:
            self.db.execute("ALTER TABLE pending ADD COLUMN aid TEXT NOT NULL DEFAULT 'cineflow'")
            self.db.commit()
        self.tv = TVBridge(http, self.db)
        self.tv_bridges = {TV_ACCOUNT: self.tv}
        self.cookie_stores = CookieStores(self)
        self.storage_tasks = StorageTasks(self)
        self.storage_tasks.load_bridges()
        self.emby_sync = EmbySync(self)
        self.links, self.sources, self.mkv_checks = {}, {}, {}
        self.locks = [asyncio.Lock() for _ in range(64)]
        self.events = deque(maxlen=150)
        self.stats = {"redirect": 0, "playlist": 0, "proxy": 0, "compat": 0, "bytes": 0, "error": 0}
        self.job = dict(busy=False, status="尚未同步", scanned=0, written=0)
        self.config = DEFAULTS.copy()
        if self.path.exists():
            self.config.update(json.loads(self.path.read_text("utf8")))
        self.refresh(cookie)

    def refresh(self, cookie):
        self.configured_cookie = cookie.strip()
        self.links.clear()
        self.sources.clear()
        self.mkv_checks.clear()
        self.clients = {}
        if cookie.strip() and self.config["enabled"]:
            self.clients[ACCOUNT] = Quark(self.http, {**self.config, "cookie": cookie.strip()})
        self.cookie_stores.attach_clients(self.config)
        if self.config["enabled"] and self.config["tv_enabled"] and self.tv.available:
            for aid, bridge in self.tv_bridges.items():
                self.clients[aid] = TVDrive(bridge)

    def cookie_binding(self, cookie):
        return hmac.new(self.key, cookie.strip().encode(), hashlib.sha256).hexdigest() if cookie.strip() else ""

    def validate(self, raw, cookie, *, preserve_transfer_binding=False):
        cfg = {**DEFAULTS, **{k: raw[k] for k in DEFAULTS if k in raw}}
        if not raw.get("clear_mobile") and not cfg["mobile"].strip():
            cfg["mobile"] = self.config["mobile"]
        else:
            cfg["mobile"] = "" if raw.get("clear_mobile") else cfg["mobile"].strip()
        for name in ("base", "emby", "fntv"):
            cfg[name] = origin(cfg[name].strip())
        cfg["mount"] = cfg["mount"].strip().replace("\\", "/").rstrip("/")
        # Secret stays on the server, never re-use it for a different Emby origin.
        cfg["emby_key"] = cfg["emby_key"].strip()
        if raw.get("clear_emby_key"):
            cfg["emby_key"] = ""
        elif not cfg["emby_key"] and cfg["emby"] == self.config["emby"]:
            cfg["emby_key"] = self.config.get("emby_key", "")
        if re.search(r"[\x00-\x20\x7f]", cfg["emby_key"]):
            raise Problem("Emby API Key 格式无效")
        cfg["primary_name"] = (str(cfg.get("primary_name") or "").strip() or "主存储账号（设置页）")[:40]
        if cfg["emby_refresh"] and (not cfg["emby"] or not cfg["emby_key"] or not cfg["mount"]):
            raise Problem("自动扫描需要 Emby 后端地址、API Key 和 Emby 内 STRM 路径")
        aid = cfg["transfer_tv_aid"]
        cfg["transfer_cookie_binding"] = ""
        if aid:
            if preserve_transfer_binding:
                if not cfg["tv_enabled"]:
                    raise Problem("当前已在「设置」中绑定 TV 转存联动，请先到「设置 → STRM 自动生成与联动」取消绑定后再关闭 TV 播放")
                if aid not in self.tv_bridges:
                    raise Problem("已绑定的 TV 播放账号不存在，请到「设置」中重新选择")
                cfg["transfer_cookie_binding"] = self.config.get("transfer_cookie_binding", "")
            else:
                if aid not in self.tv_bridges or not cfg["tv_enabled"] or not cookie.strip():
                    raise Problem("请先配置唯一转存账号、启用 TV，并选择其对应的扫码播放账号")
                binding = self.cookie_binding(cookie)
                already = aid == self.config.get("transfer_tv_aid") and binding == self.config.get("transfer_cookie_binding")
                if not already and not raw.get("confirm_transfer_account"):
                    raise Problem("请确认选择的播放账号与转存账号是同一个夸克账号")
                cfg["transfer_cookie_binding"] = binding

        if cfg["mode"] not in ("direct", "proxy", "auto") or cfg["quality"] not in LEVELS:
            raise Problem("播放策略或画质无效")
        cfg["rules"] = {k: v for k, v in cfg["rules"].items()
                        if k in CLIENTS and v in ("redirect", "playlist", "proxy", "compat")}
        if cfg["mobile"]:
            mobile_params(cfg["mobile"])
        if cfg["enabled"]:
            if not cfg["base"] or not cfg["mount"]:
                raise Problem("请填写播放入口和 STRM 挂载路径")
            if cfg["base"] in (cfg["emby"], cfg["fntv"]):
                raise Problem("播放入口不能与媒体上游相同")
            if cfg["tv_enabled"] and not self.tv.available:
                raise Problem("请先启动可选 TV 授权组件")
            if not cfg["tv_enabled"] and ("=" not in cookie or re.search(r"[\x00-\x1f\x7f]", cookie)):
                raise Problem("请先在幕鲸设置中保存有效的夸克 Cookie")
            if cfg["mode"] == "direct" and not cfg["mobile"] and not cfg["tv_enabled"]:
                raise Problem("仅直连需要移动端请求 URL 或 TV 扫码授权")
        return cfg

    def public(self):
        return {**self.config, "mobile": "", "has_mobile": bool(self.config["mobile"]),
                "emby_key": "", "has_emby_key": bool(self.config.get("emby_key")),
                "transfer_cookie_binding": "", "transfer_binding_ready": bool(self.config.get("transfer_tv_aid") and self.cookie_binding(self.configured_cookie) == self.config.get("transfer_cookie_binding"))}

    def enqueue(self, directory, folder="", delay=0, aid=ACCOUNT):
        if aid not in self.clients:
            raise Problem("请先启用内置播放并配置夸克账号")
        parts = [p for p in directory.strip().split("/") if p]
        if not parts or any(p in (".", "..") for p in parts):
            raise Problem("请选择一个具体的夸克子目录")
        path = "/" + "/".join(parts)
        if aid == TV_ACCOUNT:
            path = TV_PREFIX + path
        elif path == TV_PREFIX or path.startswith(TV_PREFIX + "/"):
            raise Problem("QuarkTV 是电视授权专用索引目录")
        with self.db:
            self.db.execute("INSERT OR REPLACE INTO pending(path,folder,due,attempt,stamp,aid) VALUES(?,?,?,?,?,?)",
                            (path, folder, time.time() + delay, 0, secrets.token_hex(8), aid))
        return path

    async def scan(self, directory, folder, aid=ACCOUNT, *, target=None):
        api = self.clients[aid]
        dest = Path(*(component(s) for s in (target or directory).split("/") if s))
        remote = directory if target is not None else (directory[len(TV_PREFIX):] if aid == TV_ACCOUNT else directory)
        stack = [(folder or await api.folder(remote), dest)]
        visited = set()
        while stack:
            fid, parent = stack.pop()
            if fid in visited:
                continue
            visited.add(fid)
            async for row in api.listing(fid):
                child = parent / component(row["file_name"])
                if is_dir(row):
                    stack.append((str(row["fid"]), child))
                elif child.suffix.lower() in MEDIA:
                    self.write(aid, str(row["fid"]), child)
                    if self.job["scanned"] % 100 == 0:
                        self.db.commit()
                        await asyncio.sleep(0)
            self.db.commit()
            await asyncio.sleep(.2)

    async def run_next(self):
        if not self.clients:
            return False
        active = tuple(self.clients)
        query = "SELECT path,folder,attempt,stamp,aid FROM pending WHERE due<=? AND aid IN (" + ",".join("?" for _ in active) + ") ORDER BY due LIMIT 1"
        row = self.db.execute(query, (time.time(), *active)).fetchone()
        if not row:
            return False
        path, folder, attempt, stamp, aid = row
        self.job = dict(busy=True, status="同步中", path=path, scanned=0, written=0)
        retry = False
        try:
            await self.scan(path, folder, aid)
            if not self.job["scanned"] and folder:
                raise Problem("转存目录暂未发现视频")
            self.job["status"] = "同步完成"
            self.event("sync", path, f"扫描 {self.job['scanned']} · 写入 {self.job['written']}")
        except Exception as exc:
            retry = bool(folder) and attempt < 2
            self.job["status"] = message(exc) + ("，等待重试" if retry else "")
            self.event("error", path, self.job["status"])
        finally:
            self.job["busy"] = False
            self.db.commit()
            if self.job["written"]:
                self.emby_sync.queue()
        # A transfer may have queued the same directory again while this scan was in flight.
        with self.db:
            if retry:
                self.db.execute("UPDATE pending SET attempt=attempt+1, due=? WHERE path=? AND stamp=?",
                                (time.time() + (10, 40)[attempt], path, stamp))
            else:
                self.db.execute("DELETE FROM pending WHERE path=? AND stamp=?", (path, stamp))
        return True

    def event(self, kind, name, detail, client="", count=0):
        if kind in self.stats:
            self.stats[kind] += 1
        self.events.appendleft(dict(time=int(time.time()), kind=kind, name=name,
                                     detail=detail, client=client, size=count))
        print(f"[q302] {kind} | client={client or '-'} | name={name} | detail={detail} | bytes={count}", flush=True)

    def signature(self, aid, fid):
        return hmac.new(self.key, f"{aid}/{fid}".encode(), hashlib.sha256).hexdigest()[:40]

    def route(self, aid, fid, suffix):
        return f"/q302/play/{aid}/{fid}/{self.signature(aid, fid)}/video{suffix}"

    def match(self, path):
        if not path or not isinstance(path, str):
            return None
        try:
            parsed = urlsplit(path)
        except ValueError:
            return None
        if parsed.scheme in ("http", "https") or path.startswith("/q302/"):
            parts = parsed.path.split("/")
            if len(parts) != 7 or parts[1:3] != ["q302", "play"]:
                return None
            aid, fid, sig = parts[3:6]
            if (aid not in self.clients or not ID.fullmatch(fid)
                    or not hmac.compare_digest(sig.encode(), self.signature(aid, fid).encode())):
                return None
            found = self.db.execute("SELECT path FROM files WHERE aid=? AND fid=?", (aid, fid)).fetchone()
            return (aid, fid, found[0]) if found else None
        mount = self.config["mount"] + "/"
        path = path.replace("\\", "/")
        if path.startswith(mount) and path.lower().endswith(".strm"):
            row = self.db.execute("SELECT aid,fid,path FROM files WHERE path=?", (path[len(mount):],)).fetchone()
            if row and row[0] in self.clients:
                return row
        return None

    def write(self, aid, fid, dest):
        if not ID.fullmatch(fid):
            raise Problem("文件标识格式无效")
        rel = dest.as_posix() + ".strm"
        path = self.output / rel
        if not path.resolve().is_relative_to(self.output) or path.is_symlink():
            raise Problem("输出目录含不安全的路径")
        current = self.db.execute("SELECT aid, fid FROM files WHERE path=?", (rel,)).fetchone()
        indexed = self.db.execute("SELECT path FROM files WHERE aid=? AND fid=?", (aid, fid)).fetchone()
        if indexed and indexed[0] != rel:
            raise Problem("同一视频已在其他 STRM 目录索引，请保留原任务路径或选择未同步的视频目录")
        if (path.exists() and not current) or (current and current != (aid, fid)):
            raise Problem("检测到同名文件，请使用独立的 STRM 输出目录")
        path.parent.mkdir(exist_ok=True, parents=True)
        text = self.config["base"] + self.route(aid, fid, dest.suffix.lower()) + "\n"
        if not current or not path.exists() or path.read_text("utf8") != text:
            atomic(path, text)
            self.db.execute("INSERT OR REPLACE INTO files VALUES (?,?,?)", (aid, fid, rel))
            self.job["written"] += 1
        self.job["scanned"] += 1

    async def resolve(self, aid, fid):
        key = (aid, fid)
        async with self.locks[hash(key) % len(self.locks)]:
            now = time.monotonic()
            if key in self.links and self.links[key][0] > now:
                return self.links[key][1]
            api = self.clients[aid]
            link = await api.play(fid)
            if len(self.links) >= 512:
                self.links.pop(next(iter(self.links)))
            if self.clients.get(aid) is api:
                self.links[key] = (now + 60, link)
            return link
