"""One runtime per CineFlow process. No separate Quark302 admin account or webhook."""
import asyncio
from contextlib import asynccontextmanager
import json
import os
from pathlib import Path

from aiohttp import ClientSession, DummyCookieJar, web

from app.database import DATA_DIR
from app.services.settings_service import get_settings
from .drive import Problem
from .library import Library, atomic, message
from .proxy import gateway


class Runtime:
    def __init__(self):
        self.lib = None
        self.runners = {}
        self.error = ""
        self.changing = False

    async def bind(self, name):
        async def handle(req):
            if not self.lib.config["enabled"]:
                raise web.HTTPServiceUnavailable()
            return await gateway(req, self.lib, name)

        app = web.Application(handler_args={"auto_decompress": False})
        app.router.add_route("*", "/{path:.*}", handle)
        runner = web.AppRunner(app, access_log=None, shutdown_timeout=3, handle_signals=False)
        await runner.setup()
        try:
            await web.TCPSite(runner, self.host, self.ports[name]).start()
        except OSError:
            await runner.cleanup()
            raise Problem(f"无法监听 {self.ports[name]}，请检查端口占用或绑定地址") from None
        self.runners[name] = runner

    async def configure(self, raw, *, persist=True, preserve_transfer_binding=False):
        if self.changing or self.lib.job["busy"]:
            raise Problem("配置或同步正在进行，请稍后保存")
        self.changing = True
        old = set(self.runners)
        try:
            cookie = get_settings().quark.cookie
            cfg = self.lib.validate(raw, cookie, preserve_transfer_binding=preserve_transfer_binding) if persist else self.lib.config
            needed = set()
            if cfg["enabled"]:
                needed.add("emby")
                if cfg["fntv"]:
                    needed.add("fntv")
                self.lib.output.mkdir(parents=True, exist_ok=True)
            for server in sorted(needed - old):
                await self.bind(server)
            if persist:
                atomic(self.lib.path, json.dumps(cfg, ensure_ascii=False), private=True)
            self.lib.config = cfg
            self.lib.refresh(cookie)
            for server in old - needed:
                await self.runners.pop(server).cleanup()
            self.error = ""
        except Exception:
            for server in set(self.runners) - old:
                await self.runners.pop(server).cleanup()
            raise
        finally:
            self.changing = False

    async def worker(self):
        while True:
            try:
                if not self.changing and self.runners:
                    if await self.lib.emby_sync.run_due():
                        continue
                    if await self.lib.storage_tasks.run_due():
                        continue
                    if await self.lib.run_next():
                        continue
            except Exception as e:
                self.lib.event("error", "同步队列", message(e))
            await asyncio.sleep(1)

    @asynccontextmanager
    async def lifespan(self):
        self.host = os.getenv("Q302_BIND", "127.0.0.1")
        self.ports = {"emby": int(os.getenv("Q302_EMBY_PORT", "8099")),
                      "fntv": int(os.getenv("Q302_FNTV_PORT", "8100"))}
        output = Path(os.getenv("Q302_STRM_DIR") or DATA_DIR / "strm")
        async with ClientSession(cookie_jar=DummyCookieJar(), trust_env=False) as http:
            self.lib = Library(DATA_DIR / "quark302", output, http, get_settings().quark.cookie)
            try:
                await self.configure(None, persist=False)
            except (Problem, OSError) as exc:
                self.error = message(exc)
            worker = asyncio.create_task(self.worker())
            try:
                yield
            finally:
                worker.cancel()
                await asyncio.gather(worker, return_exceptions=True)
                await asyncio.gather(*(r.cleanup() for r in self.runners.values()))
                self.runners.clear()
                self.lib.db.close()
                self.lib = None


runtime = Runtime()
