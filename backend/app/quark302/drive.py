"""Read-only adapter. Mobile credentials are sent only to the mobile API."""
from dataclasses import dataclass
import re
from urllib.parse import unquote, quote, urlsplit, urljoin

from aiohttp import ClientTimeout
from yarl import URL

DESKTOP = "https://drive-pc.quark.cn/1/clouddrive/file/"
MOBILE = "https://drive-m.quark.cn/1/clouddrive/file/v2/play/project"
LEVELS = ("low", "normal", "high", "super", "2k", "4k", "dolby_vision")
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131.0.0.0 Safari/537.36"
DOWNLOAD_UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) quark-cloud-drive/2.5.20 Chrome/100.0.4896.160 Electron/18.3.5.4-b478491100 Safari/537.36 Channel/pckk_other_ch"


class Problem(Exception):
    """Only static or validated messages may reach the console."""


class LoginProblem(Problem):
    """The requested endpoint rejected the supplied session."""


def check_login(action, status, data):
    code = str(data.get("code", "")) if isinstance(data, dict) else ""
    if status != 401 and code != "31001" and str(data.get("status")) != "401":
        return
    detail = f"HTTP {status}" + (" / 31001" if code == "31001" else "")
    if action == "mobile":
        raise LoginProblem(f"移动端未登录或参数已失效（{detail}），请在同账号已登录的夸克 App 重新获取移动端请求 URL")
    raise LoginProblem(f"电脑端登录未通过（{detail}），请检查 pan.quark.cn 的 Cookie")


REQUIRED = ("kps", "sign", "vcode", "ut")


def mobile_query(raw):
    """Preserve the captured query. Form decoding treats literal '+' as a space."""
    raw = raw.strip().replace("&amp;", "&")
    if re.search(r"[\x00-\x20\\\x7f]", raw):
        raise Problem("移动端 URL 包含空格或转义字符，请复制完整 URL")
    u = urlsplit(raw)
    if (u.scheme != "https" or u.netloc != "drive-m.quark.cn"
            or not u.path.startswith("/1/clouddrive/") or u.fragment):
        raise Problem("请使用自己账号的 drive-m.quark.cn 完整请求 URL")
    parts = []
    params = {}
    for pair in u.query.split("&"):
        if not pair:
            continue
        key, sep, value = pair.partition("=")
        name = unquote(key)
        if name.startswith(("_", "fetch_", "share_")) or name in (
            "fid", "fids", "pdir_fid", "resolutions", "supports"
        ):
            continue
        if name in REQUIRED and name in params:
            raise Problem("移动端 URL 中存在重复的登录参数，请只复制一条完整请求")
        if re.search(r"%(?![0-9a-fA-F]{2})", pair):
            raise Problem("移动端 URL 的百分号编码不完整")
        params[name] = unquote(value)
        # Only escape literal pluses in opaque fields. Preserve existing %XX bytes.
        if name in REQUIRED:
            if re.search(r"[\s\x00-\x1f\x7f\ufffd]", params[name]):
                raise Problem("移动端登录参数含空格或无效字符，请从原始请求复制完整 URL")
            pair = key + sep + value.replace("+", "%2B")
        parts.append(quote(pair, safe="!$'()*+,;=:@/?-%"))
    if not all(params.get(k) for k in REQUIRED):
        raise Problem("移动端 URL 缺少必要参数，请确认复制了完整链接")
    if "pr" not in params:
        parts.append("pr=ucpro")
        params["pr"] = "ucpro"
    return params, "&".join(parts)


def mobile_params(raw):
    return mobile_query(raw)[0]


def mobile_url(raw):
    return URL(MOBILE + "?" + mobile_query(raw)[1], encoded=True)


def safe_cdn(raw):
    if not isinstance(raw, str) or re.search(r"[\x00-\x20\\\x7f]", raw):
        raise Problem("网盘返回无效链接")
    u = urlsplit(raw)
    if (u.scheme != "https" or u.username is not None or u.port not in (None, 443)
            or not (u.hostname or "").endswith((".quark.cn", ".uc.cn", ".quarkcloud.com"))):
        raise Problem("网盘链接域名未获准，已停止访问")
    return raw


def absolute_playlist(body, base):
    if not body.lstrip("\ufeff").startswith("#EXTM3U"):
        raise Problem("返回内容不是 HLS 播放列表")

    def absolute(path):
        return safe_cdn(urljoin(base, path))

    out = []
    for line in body.lstrip("\ufeff").splitlines():
        line = line.strip()
        if line.startswith("#"):
            line = re.sub(r'\bURI="([^"]+)"', lambda m: 'URI="' + absolute(m[1]) + '"', line)
        elif line:
            line = absolute(line)
        out.append(line)
    return "\n".join(out) + "\n"


@dataclass(frozen=True)
class Link:
    url: str
    quality: str
    hls: bool = False


def select_link(data, max_quality):
    choices = []
    for row in data.get("video_list") or []:
        # Quark sometimes puts a video-only Bento4 track in video_info.url
        # while the muxed audio+video stream sits in normal_video_info.url.
        vi = row.get("video_info") or {}
        nvi = row.get("normal_video_info") or {}
        url = None
        info = vi
        for candidate in (nvi, vi):
            raw = candidate.get("url")
            if not raw:
                continue
            try:
                safe_cdn(raw)
                url, info = raw, candidate
                break
            except (Problem, ValueError):
                continue
        if not url:
            continue
        quality = str(row.get("resolution") or info.get("resolution") or "unknown").lower()
        if quality in ("dolby", "dolbyvision", "dv"):
            quality = "dolby_vision"
        rank = LEVELS.index(quality) if quality in LEVELS else -1
        if rank > LEVELS.index(max_quality) or (rank < 0 and max_quality != LEVELS[-1]):
            continue
        is_hls = "m3u8" in (url + str(info.get("format")) + str(row.get("format"))).lower()
        rate = str(info.get("bit_rate") or info.get("bitrate") or row.get("bitrate") or "")
        bitrate = int(rate) if re.fullmatch(r"[0-9]{1,12}", rate) else 0
        choices.append(((rank, bitrate), Link(url, quality if rank >= 0 else "自动", is_hls)))
    if not choices:
        raise Problem("没有符合画质或域名要求的播放地址")
    return max(choices, key=lambda pair: pair[0])[1]


class Quark:
    def __init__(self, session, account):
        self.http = session
        self.account = account
        self.cookies = dict(p.strip().split("=", 1) for p in account["cookie"].split(";") if "=" in p)

    def headers(self, *, download=False):
        return {"Cookie": "; ".join(f"{k}={v}" for k, v in self.cookies.items()),
                "Referer": "https://pan.quark.cn/", "User-Agent": DOWNLOAD_UA if download else UA}

    async def request(self, action, body=None, **params):
        if action == "mobile":
            if not self.account["mobile"]:
                raise Problem("未设置移动端 URL")
            url = mobile_url(self.account["mobile"])
            query = None
        else:
            url = DESKTOP + action
            query = {"pr": "ucpro", "fr": "pc", **params}
        async with self.http.request("POST" if body else "GET", url, params=query, json=body,
                                     headers=self.headers(download=(action == "download")), allow_redirects=False,
                                     timeout=ClientTimeout(total=14)) as resp:
            if resp.status == 401:
                try:
                    error = await resp.json(content_type=None)
                except (ValueError, LookupError):
                    error = {}
                check_login(action, 401, error)
            if resp.status != 200:
                raise Problem(f"夸克接口返回 HTTP {resp.status}")
            for key in ("__puus", "__pus"):
                if key in resp.cookies:
                    self.cookies[key] = resp.cookies[key].value
            result = await resp.json(content_type=None)
        if not isinstance(result, dict):
            raise Problem("夸克接口返回格式异常")
        check_login(action, 200, result)
        if result.get("code", 0) != 0 or result.get("status", 200) != 200:
            if "plf_invalid" in str(result.get("message")):
                raise Problem("夸克拒绝移动端参数 (plf_invalid)")
            code = result.get("code")
            raise Problem("夸克请求未获允许，请检查登录和播放权限" +
                          (f"（{code}）" if isinstance(code, int) else ""))
        return result

    async def listing(self, folder):
        seen = set()
        for page in range(1, 10001):
            result = await self.request("sort", pdir_fid=folder, _page=page, _size=100,
                                        _fetch_total=1, _sort="file_type:asc,file_name:asc")
            rows = result["data"]["list"]
            before = len(seen)
            for item in rows:
                fid = str(item["fid"])
                if fid not in seen:
                    seen.add(fid)
                    yield item
            total = int((result.get("metadata") or {}).get("_total") or 0)
            if not rows or (len(seen) >= total if total else len(rows) < 100):
                break
            if len(seen) == before:
                raise Problem("目录分页未更新，请稍后重试")
        else:
            raise Problem("目录过大，请指定更小的目录")

    async def folder(self, root):
        if not root.startswith("/"):
            return root
        folder = "0"
        for name in filter(None, root.split("/")):
            async for row in self.listing(folder):
                if is_dir(row) and row["file_name"] == name:
                    folder = str(row["fid"])
                    break
            else:
                raise Problem("未找到夸克目录，请检查路径")
        return folder

    async def play(self, fid):
        # Dolby Vision is advertised as a capability, separate from the resolution list.
        data = await self.request("mobile", {"fid": fid, "resolutions": ",".join(LEVELS[:-1]),
                                            "supports": "fmp4_av,m3u8,dolby_vision"})
        return select_link(data["data"], self.account["quality"])

    async def original(self, fid):
        result = await self.request("download", {"fids": [fid]})
        rows = result.get("data")
        if not rows or not rows[0].get("download_url"):
            raise Problem("未取得原画下载地址")
        return safe_cdn(rows[0]["download_url"])

    async def playlist(self, link):
        async with self.http.get(URL(safe_cdn(link.url), encoded=True), allow_redirects=False,
                                 headers={"User-Agent": UA}, timeout=ClientTimeout(total=8)) as resp:
            if resp.status != 200:
                raise Problem(f"播放列表 HTTP {resp.status}")
            body = bytearray()
            async for chunk in resp.content.iter_chunked(65536):
                body.extend(chunk)
                if len(body) > 2_000_000:
                    raise Problem("播放列表过大")
            return absolute_playlist(body.decode(), link.url)


def is_dir(row):
    return bool(row.get("dir", row.get("file_type") == 0 or row.get("file") is False))
