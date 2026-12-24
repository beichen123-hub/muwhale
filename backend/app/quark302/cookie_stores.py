"""Multi-account Quark Cookie + mobile-param storages (read-only playback/STRM sync)."""
import re
import secrets

from .drive import Problem, Quark, is_dir, mobile_params
from .tv import tv_path


def validate_cookie(cookie):
    cookie = (cookie or "").strip()
    if not cookie or "=" not in cookie or re.search(r"[\x00-\x1f\x7f]", cookie):
        raise Problem("请填写有效的夸克 Cookie")
    return cookie


def validate_mobile(mobile):
    mobile = (mobile or "").strip()
    if mobile:
        mobile_params(mobile)
    return mobile


async def browse_quark_folders(drive, path, page=1, page_size=100):
    """List direct subfolders of a Quark Drive path using desktop Cookie API."""
    path = tv_path(path)
    fid = "0" if path == "/" else await drive.folder(path)
    result = await drive.request(
        "sort",
        pdir_fid=fid,
        _page=page,
        _size=page_size,
        _fetch_total=1,
        _sort="file_type:asc,file_name:asc",
    )
    rows = (result.get("data") or {}).get("list") or []
    folders = []
    for row in rows:
        name = row.get("file_name")
        if is_dir(row) and isinstance(name, str) and name and "/" not in name and "\\" not in name and name not in (".", ".."):
            folders.append({"name": name, "path": tv_path(path.rstrip("/") + "/" + name)})
    total = int((result.get("metadata") or {}).get("_total") or 0)
    more = (page * page_size < total) if total else len(rows) == page_size
    return {"path": path, "folders": folders, "page": page, "more": more}


class CookieStores:
    def __init__(self, lib):
        self.lib, self.db = lib, lib.db
        self.db.execute(
            """
            CREATE TABLE IF NOT EXISTS cookie_storages (
                aid TEXT PRIMARY KEY,
                name TEXT NOT NULL UNIQUE,
                cookie TEXT NOT NULL,
                mobile TEXT NOT NULL DEFAULT '',
                enabled INTEGER NOT NULL DEFAULT 1
            )
            """
        )
        self.db.commit()

    def rows(self):
        return self.db.execute(
            "SELECT aid, name, cookie, mobile, enabled FROM cookie_storages ORDER BY rowid"
        ).fetchall()

    def public_list(self):
        items = []
        for aid, name, cookie, mobile, enabled in self.rows():
            if not enabled:
                state = "disabled"
            elif not cookie.strip():
                state = "unbound"
            elif not mobile.strip():
                state = "no_mobile"
            else:
                state = "ready"
            items.append(
                {
                    "aid": aid,
                    "name": name,
                    "state": state,
                    "type": "quark_cookie",
                    "has_cookie": bool(cookie.strip()),
                    "has_mobile": bool(mobile.strip()),
                    "enabled": bool(enabled),
                }
            )
        return items

    def attach_clients(self, config):
        if not config.get("enabled"):
            return
        for aid, _name, cookie, mobile, enabled in self.rows():
            if enabled and cookie.strip():
                self.lib.clients[aid] = Quark(
                    self.lib.http,
                    {**config, "cookie": cookie.strip(), "mobile": mobile.strip()},
                )

    def add(self, name, cookie, mobile=""):
        name = (name or "").strip()
        if not name or len(name) > 40:
            raise Problem("请输入 1–40 字的存储名称")
        if self.db.execute("SELECT 1 FROM cookie_storages WHERE name=?", (name,)).fetchone():
            raise Problem("存储名称已存在")
        if self.db.execute("SELECT count(*) FROM cookie_storages").fetchone()[0] >= 20:
            raise Problem("最多添加 20 个 Cookie 播放账号")
        cookie = validate_cookie(cookie)
        mobile = validate_mobile(mobile)
        aid = "ck_" + secrets.token_hex(8)
        self.db.execute(
            "INSERT INTO cookie_storages(aid, name, cookie, mobile, enabled) VALUES (?,?,?,?,1)",
            (aid, name, cookie, mobile),
        )
        self.db.commit()
        self.lib.refresh(self.lib.configured_cookie)
        return {"aid": aid, "name": name, "type": "quark_cookie"}

    def update(self, aid, *, name=None, cookie=None, mobile=None, clear_mobile=False, enabled=None):
        row = self.db.execute(
            "SELECT name, cookie, mobile, enabled FROM cookie_storages WHERE aid=?", (aid,)
        ).fetchone()
        if not row:
            raise Problem("Cookie 存储不存在")
        cur_name, cur_cookie, cur_mobile, cur_enabled = row
        new_name = cur_name if name is None else name.strip()
        if not new_name or len(new_name) > 40:
            raise Problem("请输入 1–40 字的存储名称")
        if new_name != cur_name and self.db.execute(
            "SELECT 1 FROM cookie_storages WHERE name=? AND aid!=?", (new_name, aid)
        ).fetchone():
            raise Problem("存储名称已存在")
        new_cookie = validate_cookie(cookie) if (cookie and cookie.strip()) else cur_cookie
        if clear_mobile:
            new_mobile = ""
        elif mobile and mobile.strip():
            new_mobile = validate_mobile(mobile)
        else:
            new_mobile = cur_mobile
        new_enabled = cur_enabled if enabled is None else int(bool(enabled))
        self.db.execute(
            "UPDATE cookie_storages SET name=?, cookie=?, mobile=?, enabled=? WHERE aid=?",
            (new_name, new_cookie, new_mobile, new_enabled, aid),
        )
        self.db.commit()
        self.lib.refresh(self.lib.configured_cookie)
        return {"ok": True}

    def delete(self, aid):
        if not self.db.execute("SELECT 1 FROM cookie_storages WHERE aid=?", (aid,)).fetchone():
            raise Problem("Cookie 存储不存在")
        if self.db.execute("SELECT 1 FROM tv_tasks WHERE aid=? LIMIT 1", (aid,)).fetchone():
            raise Problem("该账号仍有关联的同步任务，请先在「任务管理」删除任务后再移除账号")
        self.db.execute("DELETE FROM cookie_storages WHERE aid=?", (aid,))
        self.db.commit()
        self.lib.refresh(self.lib.configured_cookie)
        return {"ok": True}

    def drive(self, aid):
        row = self.db.execute(
            "SELECT cookie, mobile FROM cookie_storages WHERE aid=?", (aid,)
        ).fetchone()
        if not row:
            raise Problem("Cookie 存储不存在")
        return Quark(self.lib.http, {**self.lib.config, "cookie": row[0].strip(), "mobile": row[1].strip()})

    async def test(self, aid):
        d = self.drive(aid)
        res = await d.request("sort", pdir_fid="0", _page=1, _size=1, _fetch_total=1)
        total = int((res.get("metadata") or {}).get("_total") or 0)
        has_mobile = bool(d.account.get("mobile"))
        msg = f"Cookie 有效（根目录约 {total} 项）" + ("，移动端参数已配置" if has_mobile else "，尚未填写移动端参数（仅支持原画中转）")
        return {"ok": True, "has_mobile": has_mobile, "message": msg}
