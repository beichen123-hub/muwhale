"""Run with PYTHONPATH=backend. Uses only a temporary database, a loopback proxy and fake drive."""
import os
from pathlib import Path
import socket
import tempfile
import time
import unittest
from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient
import httpx


class PlaybackTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        cls.folder = Path(temp.name)
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            cls.port = sock.getsockname()[1]
        environment = patch.dict(os.environ, DATA_DIR=temp.name, ADMIN_USER="test", ADMIN_PASS="local-fake-pass",
                                 Q302_BIND="127.0.0.1", Q302_STRM_DIR=str(cls.folder / "strm"),
                                 Q302_EMBY_PORT=str(cls.port))
        environment.start()
        cls.addClassCleanup(environment.stop)
        from app.database import DATA_DIR
        assert DATA_DIR == cls.folder
        from app.main import app
        from app.quark302.drive import Link, Quark
        from app.quark302.runtime import runtime
        cls.runtime = runtime
        cls.c = TestClient(app).__enter__()
        cls.addClassCleanup(cls.c.__exit__, None, None, None)
        token = cls.c.post("/api/auth/login", json={"username":"test","password":"local-fake-pass"}).json()["token"]
        cls.auth = {"Authorization":"Bearer " + token}
        cls.c.put("/api/settings", headers=cls.auth, json={"quark":{"cookie":"user=fictional"},
                                                        "smartstrm":{"enabled":False}}).raise_for_status()

        async def files(self, folder):
            yield {"fid":folder + "_film", "file_name":"movie.mkv","dir":False}
        for name, val in (
                ("folder", AsyncMock(return_value="abc")), ("listing", files),
                ("play", AsyncMock(return_value=Link("https://drive.quark.cn/test", "4k")))):
            hook = patch.object(Quark, name, val)
            hook.start()
            cls.addClassCleanup(hook.stop)
        cls.base = f"http://127.0.0.1:{cls.port}"
        cls.config = {"enabled":True, "base":cls.base, "mode":"direct",
                      "mobile":"https://drive-m.quark.cn/1/clouddrive/file/sort?kps=mock&vcode=b&sign=c&ut=d"}

    def setUp(self):
        self.c.put("/api/quark302/config",headers=self.auth,json=self.config).raise_for_status()

    def status(self):
        return self.c.get("/api/quark302/status",headers=self.auth).json()

    def drain(self):
        for _ in range(75):
            if self.status()["pending"] == 0:
                return
            time.sleep(.1)
        self.fail("queue stalled")

    def test_credentials(self):
        self.assertEqual(self.c.get("/api/quark302/status").status_code,401)
        self.assertNotIn("kps=",str(self.status()))
        self.assertNotIn("user=fictional",str(self.status()))
        result = self.c.put("/api/quark302/config",json=self.status()["config"],headers=self.auth)
        self.assertTrue(result.json()["has_mobile"])
        self.assertEqual(self.c.post("/api/quark302/sync",json={"path":"/"},headers=self.auth).status_code,400)
        bad = self.c.put("/api/quark302/config",json={**self.config,"emby":self.base},headers=self.auth)
        self.assertEqual(bad.status_code,400)
        self.assertEqual(self.status()["active"],["emby"])

    def test_manual_sync_playlist(self):
        r = self.c.post("/api/quark302/sync",headers=self.auth,json={"path":"/测试/电影"})
        self.assertEqual(r.status_code,202)
        self.drain()
        self.assertEqual(self.status()["job"]["status"],"同步完成")
        f = self.c.get("/api/quark302/files?q=测试",headers=self.auth).json()["items"][0]
        url = "/api/quark302/playlist/" + f["id"]
        self.assertEqual(self.c.get(url).status_code,401)
        playlist = self.c.get(url,headers=self.auth).text
        self.assertNotIn("mock",playlist)
        link = playlist.splitlines()[-1]
        self.assertEqual((self.folder/"strm/测试/电影/movie.mkv.strm").read_text("utf8").strip(),link)
        with httpx.Client(trust_env=False) as client:
            self.assertEqual(client.get(link).status_code,302)
            self.assertEqual(client.get(link.replace("abc_film","fake")).status_code,404)
        self.assertEqual(self.status()["stats"]["redirect"],1)

    def test_transfers(self):
        from app.services.quark_service import QuarkClient
        from app.database import get_conn, list_logs
        from app.services.scheduler_service import run_subscription_check
        from app.services.strm_service import after_transfer
        from app.services.settings_service import get_settings
        from app.quark302.library import Problem
        item = {"fid":"1","share_fid_token":"fake","file_name":"S01E01.mkv"}
        body = {"title":"测试","share_url":"https://pan.quark.cn/s/test","save_dir":"/测试/剧"}
        with patch.object(QuarkClient,"get_stoken",return_value=("test",{})), \
                patch.object(QuarkClient,"ensure_path",return_value=("series","/测试/剧")), \
                patch.object(QuarkClient,"collect_save_candidates",return_value=("0",[item])), \
                patch.object(QuarkClient,"save_share_files",return_value={"ok":True}) as saved, \
                patch("app.services.strm_service.trigger_smartstrm") as external, \
                patch("app.routers.pansou.search_quark_resources",return_value=[{"url":body["share_url"],"title":"剧"}]):
            for route in ("save","auto-best"):
                r = self.c.post("/api/pansou/"+route,headers=self.auth,json=body)
                self.assertTrue(r.json()["strm"]["queued"])
                self.assertFalse(r.json()["smartstrm"]["ok"])
            with get_conn() as conn:
                conn.execute("INSERT INTO subscriptions (title,save_dir,bound_share_url,created_at,updated_at) VALUES (?,?,?,CURRENT_TIMESTAMP,CURRENT_TIMESTAMP)",
                             ("剧","/测试/剧",body["share_url"]))
            result = self.c.portal.call(run_subscription_check,1)
            self.assertTrue(result["strm"]["queued"])
            self.assertTrue(all(x["quark302_queued"] for x in list_logs()[:3]))
            self.drain()
            self.assertTrue((self.folder/"strm/测试/剧/movie.mkv.strm").exists())
            with patch.object(self.runtime.lib,"enqueue",side_effect=Problem("模拟失败")):
                result = self.c.post("/api/pansou/auto-best",headers=self.auth,json=body).json()
                self.assertTrue(result["ok"])
                self.assertFalse(result["strm"]["ok"])
                self.assertEqual(saved.await_count,4)
            external.assert_not_awaited()
            self.c.put("/api/quark302/config",headers=self.auth,json={"enabled":False}).raise_for_status()
            external.return_value={"ok":True,"message":"SmartStrm"}
            result = self.c.portal.call(after_transfer,get_settings(),"/测试","tv","abc",{})
            self.assertEqual(result["provider"],"smartstrm")
            external.assert_awaited_once()
            self.assertEqual(self.status()["active"],[])
