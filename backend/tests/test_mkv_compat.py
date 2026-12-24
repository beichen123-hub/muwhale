"""Small synthetic EBML fixtures. No external playback, cloud drive or credentials."""
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, patch
import zlib

from aiohttp import web, ClientSession
from aiohttp.test_utils import TestClient, TestServer

from app.quark302.drive import Link
from app.quark302.mkv_compat import header_patch, Patch
from app.quark302.proxy import playback


def element(tag, payload):
    assert len(payload) < 127
    return bytes.fromhex(tag) + bytes([128 + len(payload)]) + payload


def sample(codec=b"V_MPEG4/ISO/AVC", profile=8, kind=1):
    config = bytes([1, 0, profile << 1, 53]) + bytes(20)
    mapping = element("41e4", element("41e7", b"dvvC") + element("41ed", config))
    entry = element("ae", element("83", bytes([kind])) + element("86", codec) + mapping)
    crc = element("bf", zlib.crc32(entry).to_bytes(4, "little"))
    tracks = element("1654ae6b", crc + entry)
    return element("1a45dfa3", b"") + bytes.fromhex("18538067ff") + tracks + bytes(160000)


class HeaderTests(unittest.TestCase):
    def test_skip_other_tracks(self):
        for source in (sample(codec=b"V_MPEGH/ISO/HEVC"), sample(profile=9), sample(kind=2),
                       sample()[:50], b"mp4 dvvC", bytes(4096) + b"dvvC"):
            self.assertIsNone(header_patch(source[:1024]))

    def test_range_and_crc(self):
        original = sample()[:1024]
        plan = Patch(*header_patch(original), len(original), "")
        fixed = plan.apply(original, 0)
        self.assertEqual(len(fixed), len(original))
        self.assertIsNone(header_patch(fixed))
        self.assertIn(b"V_MPEG4/ISO/AVC", fixed)
        crc_pos = fixed.index(b"\xbf\x84") + 2
        self.assertEqual(fixed[crc_pos:crc_pos+4],
                         zlib.crc32(fixed[crc_pos+4:plan.offset+len(plan.tracks)]).to_bytes(4, "little"))
        self.assertEqual(fixed, b"".join(plan.apply(original[i:i+3], i) for i in range(0, len(original), 3)))


class GatewayTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.body = sample()
        self.seen = []
        self.version = '"example"'

        async def cdn(req):
            self.seen.append(req.headers)
            return web.Response(body=self.body, headers={"ETag": self.version}, content_type="video/mkv")

        async def upstream(req):
            span = req.http_range
            if not req.headers.get("Range"):
                return await cdn(req)
            self.seen.append(req.headers)
            start = span.start or 0
            end = min(span.stop or len(self.body), len(self.body))
            if start >= end:
                raise web.HTTPRequestRangeNotSatisfiable()
            return web.Response(body=self.body[start:end], status=206, headers={
                "ETag": self.version, "Content-Range": f"bytes {start}-{end-1}/{len(self.body)}"
            })

        source = web.Application()
        source.router.add_get("/stream", upstream)
        server = TestServer(source)
        await server.start_server()
        self.addAsyncCleanup(server.close)
        url = str(server.make_url("/stream"))
        for module in ("proxy", "mkv_compat"):
            guard = patch("app.quark302." + module + ".safe_cdn", return_value=url)
            guard.start()
            self.addCleanup(guard.stop)
        http = ClientSession()
        self.addAsyncCleanup(http.close)
        self.account = dict(force="", mode="auto", rewrite=True)
        self.lib = SimpleNamespace(http=http, clients={"a": SimpleNamespace(account=self.account)},
                                   config={"rules": {"Yamby": "compat"}}, mkv_checks={}, events=[],
                                   links={}, tv_bridges={}, stats={"bytes": 0},
                                   resolve=AsyncMock(return_value=Link(url, "4k")))
        self.lib.event = lambda kind, name, detail, client: self.lib.events.insert(
            0, dict(kind=kind, name=name, detail=detail, client=client))

        async def serve(req):
            return await playback(req, self.lib, ("a", "file", "movie.mkv.strm"))

        proxy = web.Application()
        proxy.router.add_get("/", serve)
        self.client = TestClient(TestServer(proxy))
        await self.client.start_server()
        self.addAsyncCleanup(self.client.close)

    async def fetch(self, status, span="", client="Yamby", method="GET"):
        headers = {"User-Agent": client, "Cookie": "private=test", "X-Emby-Token": "test"}
        if span:
            headers["Range"] = span
        async with self.client.request(method, "/", headers=headers, allow_redirects=False) as response:
            self.assertEqual(response.status, status)
            return await response.read()

    async def test_stream_seek_and_head(self):
        data = await self.fetch(200)
        self.assertEqual(len(data), len(self.body))
        self.assertNotEqual(data, self.body)
        self.assertEqual(data[17:75], await self.fetch(206, "bytes=17-74"))
        self.assertEqual(data[140000:140010], await self.fetch(206, "bytes=140000-140009"))
        self.assertEqual(await self.fetch(200, method="HEAD"), b"")
        self.assertEqual(self.lib.stats["bytes"], len(data) + 68)
        self.assertEqual(self.lib.events[0]["kind"], "compat")
        self.assertEqual(len(self.seen), 5)
        self.assertTrue(all("Cookie" not in h and "X-Emby-Token" not in h for h in self.seen))
        await self.fetch(416, "bytes=900000-")
        self.version = '"changed"'
        await self.fetch(302, "bytes=0-99")

    async def test_default_and_direct_untouched(self):
        await self.fetch(302, client="Hills")
        self.account["mode"] = "direct"
        await self.fetch(302)
        self.assertFalse(self.seen)
        self.account["mode"] = "auto"
        self.body = sample(codec=b"V_MPEGH/ISO/HEVC")
        await self.fetch(302)
        self.assertEqual(len(self.seen), 1)
