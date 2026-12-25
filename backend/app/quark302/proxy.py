import asyncio
import gzip
import hashlib
import json
from pathlib import Path
import re
import time
from urllib.parse import urlsplit

import aiohttp
from aiohttp import web, WSMsgType
from multidict import CIMultiDict
from yarl import URL

from .library import CLIENTS, HLS_REWRITE_CLIENTS, message
from .drive import Problem, safe_cdn
from .tv import TV_ACCOUNT
from .mkv_compat import HEADERS, RANGE, inspect_stream

HOP = {"connection", "transfer-encoding", "keep-alive", "te", "trailer", "upgrade",
       "proxy-authenticate", "proxy-authorization", "proxy-connection"}
STREAM = re.compile(r"/videos/([^/]+)/(?:stream|universal)(?:\.[a-z0-9]+)?/?$", re.I)
INFO = re.compile(r"/items/([^/]+)/playbackinfo/?$", re.I)
TIMEOUT = aiohttp.ClientTimeout(total=None, sock_connect=10, sock_read=90)
PRIVATE = {"Cache-Control": "no-store", "Referrer-Policy": "no-referrer"}


def client_name(req):
    text = " ".join(req.headers.get(h, "") for h in (
        "X-Emby-Client", "X-Emby-Authorization", "Authorization", "User-Agent")).casefold()
    # Web clients also identify themselves as Emby in authorization headers.
    ua = req.headers.get("User-Agent", "").casefold()
    if "emby web" in text or "emby theater web" in text:
        for name in ("Chrome", "Firefox", "Safari"):
            if name.casefold() + "/" in ua:
                return name
    return next((c for c in CLIENTS if c.lower() in text), "其他")


def clean(headers, extra=()):
    excluded = HOP | set(extra) | {v.strip().lower() for v in headers.get("Connection", "").split(",")}
    return CIMultiDict((k, v) for k, v in headers.items() if k.lower() not in excluded)


async def relay(req, remote, headers, lib=None, record=None, *, patch=None, start=0):
    result = web.StreamResponse(status=remote.status, headers=headers)
    await result.prepare(req)
    total = 0
    try:
        if req.method != "HEAD":
            async for chunk in remote.content.iter_chunked(128 * 1024):
                if patch is not None:
                    chunk = patch.apply(chunk, start + total)
                await result.write(chunk)
                total += len(chunk)
                if record:
                    record["size"] = total
                    lib.stats["bytes"] += len(chunk)
        await result.write_eof()
    except (ConnectionError, aiohttp.ClientError, TimeoutError):
        if record:
            record["detail"] += " · 传输中断"
        result.force_close()
        if req.transport:
            req.transport.close()
    finally:
        if record:
            print(f"[q302] proxy_done | client={record.get('client') or '-'} | name={record.get('name')} | bytes={total} | detail={record.get('detail')}", flush=True)
    return result


async def original(req, lib, row, reason):
    aid, fid, path = row
    api = lib.clients[aid]
    url = safe_cdn(await api.original(fid))
    # Never forward media-server credentials or send drive cookies to a different domain.
    headers = api.headers(download=True)
    if not urlsplit(url).hostname.endswith(".quark.cn"):
        headers.pop("Cookie", None)
    for key in ("Range", "If-Range"):
        if key in req.headers:
            headers[key] = req.headers[key]
    headers["Accept-Encoding"] = "identity"
    async with lib.http.request(req.method, URL(url, encoded=True), headers=headers, timeout=TIMEOUT,
                                allow_redirects=False, auto_decompress=False) as resp:
        if resp.status not in (200, 206, 416):
            raise Problem(f"原画请求 HTTP {resp.status}")
        out = CIMultiDict(PRIVATE)
        for key in ("Content-Length", "Content-Type", "Accept-Ranges", "Content-Range",
                    "ETag", "Last-Modified", "Content-Encoding"):
            if key in resp.headers:
                out[key] = resp.headers[key]
        lib.event("proxy", Path(path).stem, reason, client_name(req))
        return await relay(req, resp, out, lib, lib.events[0])


async def compatible_stream(req, lib, url, name, client):
    patch = await inspect_stream(lib, url)
    if not patch:
        return None
    headers = dict(HEADERS)
    requested = req.headers.get("Range")
    if requested:
        if not re.fullmatch(r"bytes=(?:\d+-\d*|-\d+)", requested):
            return None
        headers["Range"] = requested
    # Use only the signed CDN URL. Do not pass Emby headers or drive cookies.
    try:
        async with lib.http.request(req.method, URL(url, encoded=True), headers=headers,
                                    allow_redirects=False, auto_decompress=False, timeout=TIMEOUT) as resp:
            if resp.status == 416:
                return web.Response(status=416, headers={**PRIVATE, "Content-Range": f"bytes */{patch.length}"})
            if (resp.status not in (200, 206) or (patch.etag and resp.headers.get("ETag") != patch.etag)
                    or resp.headers.get("Content-Encoding", "identity") != "identity"):
                return None
            start = 0
            if resp.status == 206:
                parts = RANGE.fullmatch(resp.headers.get("Content-Range", ""))
                if not parts or int(parts[3]) != patch.length:
                    return None
                start, end = int(parts[1]), int(parts[2])
                if not 0 <= start <= end < patch.length or resp.content_length != end - start + 1:
                    return None
            elif resp.content_length != patch.length:
                return None
            out = CIMultiDict(PRIVATE)
            for key in ("Content-Length", "Content-Type", "Content-Range", "Accept-Ranges"):
                if key in resp.headers:
                    out[key] = resp.headers[key]
            lib.event("compat", name, "H.264 · 已屏蔽冲突的杜比视界标记", client)
            return await relay(req, resp, out, lib, lib.events[0], patch=patch, start=start)
    except (aiohttp.ClientError, TimeoutError, OSError, ValueError):
        return None


async def playback(req, lib, row):
    aid, fid, path = row
    api = lib.clients[aid]
    acc = api.account
    client = client_name(req)
    rule = lib.config.get("rules", {}).get(client) or None
    name = Path(path).stem
    forced = any(word.strip().casefold() in name.casefold() for word in re.split("[,，]", acc["force"])
                 if word.strip())
    try:
        if aid in lib.tv_bridges:
            link = await lib.resolve(aid, fid)
            lib.event("redirect", name, "TV HLS 转码直连" if link.hls else "TV 文件直连", client)
            return web.Response(status=302, headers={**PRIVATE, "Location": safe_cdn(link.url)})
        if rule == "compat" and acc["mode"] != "auto":
            rule = None
        if acc["mode"] == "proxy" or rule == "proxy" or (forced and rule not in ("redirect", "playlist", "compat")):
            reason = "客户端策略" if rule == "proxy" else ("关键词匹配" if forced else "指定原画中转")
            return await original(req, lib, row, reason)
        try:
            link = await lib.resolve(aid, fid)
            if rule == "compat" and not link.hls:
                result = await compatible_stream(req, lib, link.url, name, client)
                if result is not None:
                    return result
            if link.hls and (rule == "playlist" or (rule in (None, "compat") and acc["rewrite"] and client in HLS_REWRITE_CLIENTS)):
                data = (await api.playlist(link)).encode()
                lib.event("playlist", name, "分片地址已补全 · " + link.quality, client, len(data))
                return web.Response(body=data, content_type="application/vnd.apple.mpegurl", headers=PRIVATE)
            lib.event("redirect", name, ("HLS" if link.hls else "文件") + " · " + link.quality, client)
            return web.Response(status=302, headers={**PRIVATE, "Location": safe_cdn(link.url)})
        except Exception as exc:
            lib.links.pop((aid, fid), None)
            if acc["mode"] != "auto":
                raise
            reason = message(exc)
        return await original(req, lib, row, "回落 · " + reason)
    except Exception as exc:
        lib.event("error", name, message(exc), client)
        return web.Response(status=502, text=message(exc), headers=PRIVATE)


def identity(req, server):
    # Do not reuse an item ID across logins. Never put a raw Emby token in the cache.
    token = (req.headers.get("X-Emby-Token") or req.headers.get("X-MediaBrowser-Token")
             or req.query.get("api_key") or req.query.get("X-Emby-Token"))
    if not token:
        auth = req.headers.get("X-Emby-Authorization", "") or req.headers.get("Authorization", "")
        token_match = re.search(r'\bToken="([^"]+)"', auth, re.I)
        token = token_match[1] if token_match else auth if auth.lower().startswith("bearer ") else ""
    token = token or req.headers.get("Cookie")
    if not token:
        return None
    return server, hashlib.sha256(token.encode()).digest()


def save_source(lib, user, item, source, route):
    if not user or not item:
        return
    now = time.monotonic()
    if len(lib.sources) > 2048:
        lib.sources.clear()
    lib.sources[(user, str(item), str(source))] = (now + 90, route)


def cached(req, lib, user, item):
    mid = req.query.get("MediaSourceId") or req.query.get("mediaSourceId", "")
    exp, route = lib.sources.get((user, item, mid), (0, ""))
    if exp > time.monotonic():
        return lib.match(route)
    return None


async def cold_source(req, lib, target, user, item):
    """Clients may skip PlaybackInfo. Resolve with only this caller's upstream credentials."""
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,100}", item):
        return None
    path = "/emby" if req.path.lower().startswith("/emby/") else ""
    headers = {k: req.headers[k] for k in ("X-Emby-Token", "X-MediaBrowser-Token", "X-Emby-Authorization",
               "Authorization", "Cookie", "User-Agent") if k in req.headers}
    headers["X-Quark302-Hop"] = "1"
    params = {k: req.query[k] for k in ("UserId", "api_key", "X-Emby-Token") if k in req.query}
    try:
        async with lib.http.get(f"{target}{path}/Items/{item}/PlaybackInfo", params=params,
                                headers=headers, timeout=aiohttp.ClientTimeout(total=5),
                                allow_redirects=False) as response:
            if response.status == 200:
                rewrite_info(await response.read(), lib, user, item, "emby")
                return cached(req, lib, user, item)
    except (TimeoutError, aiohttp.ClientError, ValueError, TypeError, AttributeError, KeyError):
        pass
    return None


def rewrite_info(body, lib, user, item_id, server):
    obj = json.loads(body)
    sources = obj.get("MediaSources") or []
    changed = False
    for source in sources:
        if not isinstance(source, dict) or source.get("IsInfiniteStream"):
            continue
        row = lib.match(source.get("Path"))
        item = source.get("ItemId") or obj.get("ItemId") or item_id
        mid = source.get("Id", "")
        if not row:
            for k in {str(mid), ""}:
                lib.sources.pop((user, str(item), k), None)
            continue
        aid, fid, path = row
        route = lib.route(aid, fid, Path(Path(path).stem).suffix.lower())
        save_source(lib, user, item, mid, route)
        if len(sources) == 1:
            save_source(lib, user, item, "", route)
        if server == "emby":
            source.update(DirectStreamUrl=route, SupportsDirectPlay=True,
                          SupportsDirectStream=True, SupportsTranscoding=False)
            source.pop("TranscodingUrl", None)
            changed = True
    return json.dumps(obj, ensure_ascii=False).encode() if changed else body


async def bridge(req, http, url, headers):
    for k in list(headers):
        if k.lower().startswith("sec-websocket"):
            headers.popall(k, None)
    protocols = [s.strip() for s in req.headers.get("Sec-WebSocket-Protocol", "").split(",") if s.strip()]
    async with http.ws_connect(url, headers=headers, protocols=protocols) as ws:
        downstream = web.WebSocketResponse(protocols=[ws.protocol] if ws.protocol else ())
        await downstream.prepare(req)

        async def pump(src, dst):
            async for msg in src:
                if msg.type == WSMsgType.TEXT:
                    await dst.send_str(msg.data)
                elif msg.type == WSMsgType.BINARY:
                    await dst.send_bytes(msg.data)
                elif msg.type == WSMsgType.ERROR:
                    break

        tasks = [asyncio.create_task(pump(ws, downstream)), asyncio.create_task(pump(downstream, ws))]
        try:
            await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
        finally:
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
            await downstream.close()
        return downstream


async def gateway(req, lib, server):
    if req.path.startswith(("/q302/", "/emby/q302/")):
        row = lib.match(req.path.removeprefix("/emby"))
        if row and req.method in ("GET", "HEAD"):
            return await playback(req, lib, row)
        raise web.HTTPNotFound()
    target = lib.config[server]
    if not target:
        return web.Response(status=503, text="请先在 Quark302 管理页配置媒体服务器")
    if req.headers.get("X-Quark302-Hop") or req.method in ("CONNECT", "TRACE"):
        raise web.HTTPBadRequest()
    user = identity(req, server)
    stream = STREAM.search(req.path)
    if stream and user and req.method in ("GET", "HEAD"):
        row = cached(req, lib, user, stream[1])
        if not row and server == "emby" and lib.clients:
            row = await cold_source(req, lib, target, user, stream[1])
        if row:
            return await playback(req, lib, row)
    info = INFO.search(req.path)
    headers = clean(req.headers, ["host", "content-length", "expect", "x-forwarded-for",
                                  "x-real-ip", "forwarded", "x-forwarded-host", "x-forwarded-proto"])
    headers["X-Quark302-Hop"] = "1"
    headers["X-Forwarded-For"] = req.remote or ""
    headers["X-Forwarded-Proto"] = req.scheme
    headers["X-Forwarded-Host"] = req.host
    if info:
        headers["Accept-Encoding"] = "identity"
    url = URL(target + req.rel_url.raw_path_qs, encoded=True)
    try:
        if req.headers.get("Upgrade", "").lower() == "websocket":
            return await bridge(req, lib.http, url, headers)
        # Emby may ignore a chunked JSON login body. Keep small structured
        # request bodies as bytes so aiohttp sends a real Content-Length.
        # Do not buffer large binary uploads or change the original body.
        data = None
        if req.can_read_body:
            content_type = req.content_type.lower()
            if (req.path.rstrip("/").lower().endswith("/users/authenticatebyname")
                    or content_type == "application/json" or content_type.endswith("+json")
                    or content_type == "application/x-www-form-urlencoded"):
                data = await req.read()
            else:
                data = req.content
                if req.content_length is not None:
                    headers["Content-Length"] = str(req.content_length)
        async with lib.http.request(req.method, url, headers=headers, data=data,
                                    auto_decompress=False, allow_redirects=False, timeout=TIMEOUT,
                                    skip_auto_headers={"Content-Type", "Accept-Encoding", "User-Agent"}) as resp:
            out = clean(resp.headers)
            encoding = resp.headers.get("Content-Encoding", "").lower()
            if info and req.method != "HEAD" and resp.status == 200 and encoding in ("", "identity", "gzip"):
                body = await resp.read()
                try:
                    plain = gzip.decompress(body) if encoding == "gzip" else body
                    updated = rewrite_info(plain, lib, user, info[1], server)
                    if encoding == "gzip":
                        out.popall("Content-Encoding", None)
                except (ValueError, TypeError, AttributeError, KeyError, gzip.BadGzipFile, EOFError):
                    updated = body
                out.popall("Content-Length", None)
                if updated != body:
                    out.popall("ETag", None)
                    out["Cache-Control"] = "private, no-store"
                return web.Response(body=updated, headers=out)
            if out.get("Location", "").startswith(target + "/"):
                out["Location"] = out["Location"][len(target):]
            return await relay(req, resp, out)
    except (aiohttp.ClientError, TimeoutError, OSError, ValueError):
        return web.Response(status=502, text="无法连接媒体服务器，请检查上游地址")
