"""Multi-account Quark Cookie + mobile-param storage and task tests."""
import os
from pathlib import Path
import socket
import tempfile
import unittest
from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient


class CookieStoreTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        cls.folder = Path(temp.name)
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            cls.port = sock.getsockname()[1]
        env = patch.dict(
            os.environ,
            DATA_DIR=temp.name,
            ADMIN_USER="test",
            ADMIN_PASS="local-fake-pass",
            Q302_BIND="127.0.0.1",
            Q302_STRM_DIR=str(cls.folder / "strm"),
            Q302_EMBY_PORT=str(cls.port),
        )
        env.start()
        cls.addClassCleanup(env.stop)
        import app.database as db_mod
        import app.quark302.runtime as rt_mod
        for mod, attr, val in (
            (db_mod, "DATA_DIR", cls.folder),
            (db_mod, "DB_PATH", cls.folder / "quarkpilot.db"),
            (rt_mod, "DATA_DIR", cls.folder),
        ):
            p = patch.object(mod, attr, val)
            p.start()
            cls.addClassCleanup(p.stop)
        from app.main import app
        cls.c = TestClient(app).__enter__()
        cls.addClassCleanup(cls.c.__exit__, None, None, None)
        token = cls.c.post("/api/auth/login", json={"username": "test", "password": "local-fake-pass"}).json()["token"]
        cls.auth = {"Authorization": "Bearer " + token}
        cls.c.put(
            "/api/settings",
            headers=cls.auth,
            json={"quark": {"cookie": "user=primary_ck"}, "smartstrm": {"enabled": False}},
        ).raise_for_status()
        cls.base = f"http://127.0.0.1:{cls.port}"
        cls.c.put(
            "/api/quark302/playback-config",
            headers=cls.auth,
            json={
                "enabled": True,
                "base": cls.base,
                "mode": "direct",
                "mobile": "https://drive-m.quark.cn/1/clouddrive/file/sort?kps=p1&sign=s1&vcode=v1&ut=u1",
            },
        ).raise_for_status()

    def test_cookie_storage_crud_browse_and_task(self):
        from app.quark302.drive import Link, Quark

        mobile2 = "https://drive-m.quark.cn/1/clouddrive/file/sort?kps=p2+a%2Bb%2Fc%3D&sign=s2&vcode=v2&ut=u2"
        # Create second Cookie + mobile account
        r = self.c.post(
            "/api/quark302/cookie-storages",
            headers=self.auth,
            json={"name": "夸克二", "cookie": "user=second_ck", "mobile": mobile2},
        )
        self.assertEqual(r.status_code, 200, r.text)
        aid = r.json()["aid"]
        self.assertTrue(aid.startswith("ck_"))

        # List must never expose raw cookies or mobile URLs
        lst = self.c.get("/api/quark302/storages", headers=self.auth).json()
        raw = str(lst)
        self.assertNotIn("primary_ck", raw)
        self.assertNotIn("second_ck", raw)
        self.assertNotIn("kps=", raw)
        by_aid = {s["aid"]: s for s in lst["items"]}
        self.assertEqual(by_aid["cineflow"]["state"], "ready")
        self.assertEqual(by_aid[aid]["state"], "ready")

        # Update name without wiping cookie/mobile
        r = self.c.put(f"/api/quark302/cookie-storages/{aid}", headers=self.auth, json={"name": "夸克副"})
        self.assertEqual(r.status_code, 200, r.text)

        from app.quark302.drive import mobile_url
        from app.quark302.runtime import runtime

        def query(account):
            drive = self.c.portal.call(runtime.lib.storage_tasks.cookie_drive, account)
            return mobile_url(drive.account["mobile"]).raw_query_string

        before = query("cineflow")
        self.assertIn("kps=p2%2Ba%2Bb%2Fc%3D&", query(aid))
        for value, status in [(mobile2 + "&ut=oops", 400), (mobile2.replace("p2+", "p3+"), 200)]:
            edit = self.c.put(f"/api/quark302/cookie-storages/{aid}", headers=self.auth, json={"mobile": value})
            self.assertEqual(edit.status_code, status)
            self.assertEqual(query("cineflow"), before)
        self.assertIn("kps=p3%2Ba%2Bb%2Fc%3D&", query(aid))
        self.assertNotIn("p3%", self.c.get("/api/quark302/status", headers=self.auth).text)

        async def mock_request(self_q, action, body=None, **params):
            return {
                "data": {"list": [{"fid": "dir1", "file_name": "电视剧", "dir": True}]},
                "metadata": {"_total": 1},
            }

        async def mock_folder(self_q, path):
            if path == "/电视剧":
                return "dir1"
            raise Exception("missing")

        async def mock_listing(self_q, folder):
            yield {"fid": f"{self_q.cookies.get('user')}_ep1", "file_name": "Ep01.mkv", "dir": False}

        with (
            patch.object(Quark, "request", mock_request),
            patch.object(Quark, "folder", mock_folder),
            patch.object(Quark, "listing", mock_listing),
            patch.object(Quark, "play", AsyncMock(return_value=Link("https://drive.quark.cn/ok", "4k"))),
        ):
            # Browse remote folder via unified endpoint
            r = self.c.get(f"/api/quark302/storages/{aid}/folders?path=/", headers=self.auth)
            self.assertEqual(r.status_code, 200, r.text)
            self.assertEqual(r.json()["folders"], [{"name": "电视剧", "path": "/电视剧"}])

            # Test account
            r = self.c.post(f"/api/quark302/cookie-storages/{aid}/test", headers=self.auth)
            self.assertEqual(r.status_code, 200, r.text)
            self.assertTrue(r.json()["has_mobile"])

            self.assertIsNone(r.json()["mobile_ok"])
            self.assertTrue(r.json()["pc_ok"])
            from app.quark302.drive import LoginProblem
            with patch.object(runtime.lib, "db") as db:
                db.execute.return_value.fetchone.return_value = ("sample",)
                Quark.play.side_effect = LoginProblem("移动端未登录（HTTP 401 / 31001）")
                for account in (aid, "cineflow"):
                    check = self.c.post(f"/api/quark302/cookie-storages/{account}/test", headers=self.auth).json()
                    self.assertTrue(check["pc_ok"])
                    self.assertFalse(check["mobile_ok"])
                    self.assertFalse(check["ok"])
                    self.assertIn("31001", check["message"])
                    self.assertEqual(db.execute.call_args.args[1], (account,))
            # Create scheduled task for ck_* account
            r = self.c.post(
                "/api/quark302/tasks",
                headers=self.auth,
                json={"name": "tv3", "aid": aid, "remote": "/电视剧", "target": "夸克副/电视剧", "daily": "00:00", "enabled": True, "run_now": False},
            )
            self.assertEqual(r.status_code, 200, r.text)
            tid = r.json()["id"]

            # Delete blocked while task exists
            self.assertEqual(self.c.delete(f"/api/quark302/cookie-storages/{aid}", headers=self.auth).status_code, 400)

            # Delete task then delete account
            self.assertEqual(self.c.delete(f"/api/quark302/tasks/{tid}", headers=self.auth).status_code, 200)
            self.assertEqual(self.c.delete(f"/api/quark302/cookie-storages/{aid}", headers=self.auth).status_code, 200)
