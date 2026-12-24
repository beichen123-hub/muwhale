from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, Mock, patch

from app.quark302.drive import Link, LoginProblem, check_login, select_link, mobile_url, Problem
from app.quark302.proxy import playback, client_name


class PlaybackRules(unittest.IsolatedAsyncioTestCase):
    async def test_mobile_wire_encoding(self):
        from aiohttp import web, ClientSession
        from aiohttp.test_utils import TestServer
        from app.quark302.drive import Quark

        received = []

        async def capture(req):
            received.append((req.rel_url.raw_query_string, req.query["kps"]))
            return web.json_response({"code": 0, "data": {}})

        app = web.Application()
        app.router.add_post("/play", capture)
        async with TestServer(app) as server, ClientSession() as http:
            with patch("app.quark302.drive.MOBILE", str(server.make_url("/play"))):
                for path, value in [("behavior/recent/list", "a%2Bb"), ("batch/file/play/info", "a+b")]:
                    mobile = f"https://drive-m.quark.cn/1/clouddrive/{path}?kps={value}&ut=u&vcode=v&sign=s%2F%3D"
                    await Quark(http, {"cookie": "user=test", "mobile": mobile}).request("mobile", {"fid": "sample"})
        self.assertEqual(received, [("kps=a%2Bb&ut=u&vcode=v&sign=s%2F%3D&pr=ucpro", "a+b")] * 2)

    def test_login_errors(self):
        for status, data in [(401, None), (401, {"code": 31001}), (200, {"code": "31001"})]:
            with self.assertRaisesRegex(LoginProblem, "移动端") as ctx:
                check_login("mobile", status, data)
            self.assertNotIn("Cookie", str(ctx.exception))
            with self.assertRaisesRegex(LoginProblem, "电脑端"):
                check_login("sort", status, data)

    def test_mobile_query(self):
        prefix = "https://drive-m.quark.cn/1/clouddrive/batch/file/play/info?"
        query = "kps=a%2Fb%2B%3D&sign=a+b&ut=u&vcode=123&dmn=x&dmn=y"
        url = mobile_url(prefix + query + "&amp;fid=drop&_page=9")
        self.assertEqual(url.raw_query_string, query.replace("a+b", "a%2Bb") + "&pr=ucpro")
        self.assertEqual(url.path, "/1/clouddrive/file/v2/play/project")
        for invalid in [prefix + query + "&sign=dup", prefix + query + "%2",
                        prefix + query + "#fragment", prefix.replace("quark.cn", "example.org") + query]:
            with self.assertRaises(Problem):
                mobile_url(invalid)

    def test_quality(self):
        def row(res, rate):
            return {"resolution": res, "video_info": {"url": f"https://drive.quark.cn/{rate}", "bit_rate": rate}}
        data = {"video_list": [row("4k", 900), row("super", 100), row("super", 200)]}
        self.assertTrue(select_link(data, "super").url.endswith("/200"))

    def test_normal_video_info_preferred(self):
        data = {"video_list": [{
            "resolution": "4k",
            "video_info": {"url": "https://video-play.drive.quark.cn/video-only", "format": "mp4"},
            "normal_video_info": {"url": "https://video-play.drive.quark.cn/muxed-av", "format": "mp4"},
        }]}
        self.assertTrue(select_link(data, "dolby_vision").url.endswith("/muxed-av"))
        # Unsafe normal_video_info falls back to safe video_info.
        bad = {"video_list": [{
            "resolution": "4k",
            "video_info": {"url": "https://video-play.drive.quark.cn/safe-vi", "format": "mp4"},
            "normal_video_info": {"url": "https://evil.example.com/bad", "format": "mp4"},
        }]}
        self.assertTrue(select_link(bad, "dolby_vision").url.endswith("/safe-vi"))

    async def test_web_rules(self):
        req = SimpleNamespace(headers={"X-Emby-Client": "Emby Web", "User-Agent": "Chrome/130 Safari/530"})
        self.assertEqual(client_name(req), "Chrome")
        account = dict(force="REMUX", mode="auto", rewrite=True)
        api = SimpleNamespace(account=account, playlist=AsyncMock(return_value="#EXTM3U"))
        lib = SimpleNamespace(clients={"a": api}, config={"rules": {}}, tv_bridges={},
                              resolve=AsyncMock(return_value=Link("https://drive.quark.cn/v", "4k", True)),
                              event=Mock(), links={})
        for mode, rule, expected in [("auto", "", 206), ("auto", "redirect", 302),
                                     ("auto", "playlist", 200), ("proxy", "redirect", 206),
                                     ("direct", "proxy", 206)]:
            account["mode"] = mode
            lib.config["rules"]["Chrome"] = rule
            with patch("app.quark302.proxy.original", return_value=SimpleNamespace(status=206)):
                response = await playback(req, lib, ("a", "fid", "film.REMUX.mkv.strm"))
                self.assertEqual(response.status, expected)
