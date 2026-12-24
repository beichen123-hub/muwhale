"""Verify decoupled playback-config vs integration-config unit boundaries."""
import os
from pathlib import Path
import socket
import tempfile
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient


class UnitBoundaryTests(unittest.TestCase):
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
            STRM_HOST_DIR="/nas/shared-strm",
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
            json={"quark": {"cookie": "user=cookie_a"}, "smartstrm": {"enabled": False}},
        ).raise_for_status()
        cls.base = f"http://127.0.0.1:{cls.port}"

    def status(self):
        return self.c.get("/api/quark302/status", headers=self.auth).json()

    def test_split_config_endpoints_preserve_other_unit(self):
        # Configure integration unit (Emby refresh + mount) while playback is disabled.
        r = self.c.put(
            "/api/quark302/integration-config",
            headers=self.auth,
            json={
                "emby": "http://127.0.0.1:18096",
                "mount": "/media/CineFlow-STRM",
                "emby_refresh": True,
                "emby_key": "emby-secret-key",
            },
        )
        self.assertEqual(r.status_code, 200, r.text)
        st = self.status()
        self.assertEqual(st["strm_host_dir"], "/nas/shared-strm")
        self.assertEqual(st["config"]["mount"], "/media/CineFlow-STRM")
        self.assertTrue(st["config"]["has_emby_key"])
        self.assertEqual(st["config"]["emby_key"], "")

        # Update playback unit only — integration fields must be preserved untouched.
        r = self.c.put(
            "/api/quark302/playback-config",
            headers=self.auth,
            json={
                "enabled": True,
                "emby": "http://127.0.0.1:18096",
                "base": self.base,
                "mode": "auto",
                "quality": "4k",
                "rewrite": False,
                "force": "REMUX",
                "rules": {"Chrome": "proxy"},
            },
        )
        self.assertEqual(r.status_code, 200, r.text)
        cfg = self.status()["config"]
        self.assertEqual(cfg["mount"], "/media/CineFlow-STRM")
        self.assertTrue(cfg["emby_refresh"])
        self.assertTrue(cfg["has_emby_key"])
        self.assertEqual(cfg["quality"], "4k")
        self.assertFalse(cfg["rewrite"])
        self.assertEqual(cfg["force"], "REMUX")
        self.assertEqual(cfg["rules"], {"Chrome": "proxy"})

        # Update integration mount/refresh without wiping playback settings.
        r = self.c.put(
            "/api/quark302/integration-config",
            headers=self.auth,
            json={
                "emby": "http://127.0.0.1:18096",
                "mount": "/media/New-STRM",
                "emby_refresh": True,
                "emby_key": "",
            },
        )
        self.assertEqual(r.status_code, 200, r.text)
        cfg = self.status()["config"]
        self.assertEqual(cfg["mount"], "/media/New-STRM")
        self.assertTrue(cfg["has_emby_key"])
        self.assertEqual(cfg["quality"], "4k")
        self.assertEqual(cfg["base"], self.base)

        # Changing Emby origin via integration-config must never reuse previous API key.
        r = self.c.put(
            "/api/quark302/integration-config",
            headers=self.auth,
            json={
                "emby": "http://127.0.0.1:18097",
                "mount": "/media/New-STRM",
                "emby_refresh": True,
                "emby_key": "",
            },
        )
        self.assertEqual(r.status_code, 400)

        # Default TV account name should not be mislabeled as the storage account ("夸克主").
        names = [a["name"] for a in self.status()["tv_accounts"]]
        self.assertNotIn("夸克主", names)
        self.assertIn("夸克 TV 账号 1", names)

    def test_playback_config_not_blocked_by_stale_transfer_binding(self):
        from app.quark302.runtime import runtime
        from app.quark302.tv import TV_ACCOUNT

        prior = dict(runtime.lib.config)
        self.addCleanup(setattr, runtime.lib, "config", prior)
        # Simulate a previously bound TV transfer account, then cookie changes.
        runtime.lib.config.update(
            {
                "enabled": True,
                "tv_enabled": True,
                "transfer_tv_aid": TV_ACCOUNT,
                "transfer_cookie_binding": "old-binding-hash",
                "emby": "http://127.0.0.1:18096",
                "base": self.base,
            }
        )
        with patch.object(type(runtime.lib.tv), "available", new=True):
            r = self.c.put(
                "/api/quark302/playback-config",
                headers=self.auth,
                json={
                    "enabled": True,
                    "tv_enabled": True,
                    "emby": "http://127.0.0.1:18096",
                    "base": self.base,
                    "mode": "direct",
                    "quality": "2k",
                },
            )
            self.assertEqual(r.status_code, 200, r.text)
            cfg = self.status()["config"]
            self.assertEqual(cfg["quality"], "2k")
            self.assertEqual(cfg["transfer_tv_aid"], TV_ACCOUNT)
            self.assertFalse(cfg["transfer_binding_ready"])
            # Disabling TV while still bound should fail explicitly with a clear message.
            r = self.c.put(
                "/api/quark302/playback-config",
                headers=self.auth,
                json={
                    "enabled": True,
                    "tv_enabled": False,
                    "emby": "http://127.0.0.1:18096",
                    "base": self.base,
                },
            )
            self.assertEqual(r.status_code, 400)
            self.assertIn("绑定", r.json()["detail"])

    def test_run_all_endpoint(self):
        r = self.c.post("/api/quark302/tasks/run-all", headers=self.auth)
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.json()["count"], 0)
