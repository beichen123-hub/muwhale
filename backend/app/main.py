from contextlib import asynccontextmanager
from pathlib import Path
from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.database import init_db
from app.routers import auth, discover, pansou, quark, quark302, settings, subscriptions
from app.quark302.runtime import runtime
from app.services.auth_service import get_auth_config, require_auth
from app.services.scheduler_service import scheduler, sync_subscription_jobs


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    get_auth_config()
    async with runtime.lifespan():
        if not scheduler.running:
            scheduler.start()
        try:
            sync_subscription_jobs()
            yield
        finally:
            if scheduler.running:
                scheduler.shutdown(wait=False)


app = FastAPI(title="云幕 CineFlow", version="1.3.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(discover.router)
app.include_router(pansou.router, dependencies=[Depends(require_auth)])
app.include_router(subscriptions.router, dependencies=[Depends(require_auth)])
app.include_router(quark.router, dependencies=[Depends(require_auth)])
app.include_router(quark302.router, dependencies=[Depends(require_auth)])
app.include_router(settings.router, dependencies=[Depends(require_auth)])


@app.get("/api/health")
async def health():
    return {"status": "ok", "app": "云幕 CineFlow", "version": app.version}


# Serve built Vue frontend if present
STATIC_DIR = Path(__file__).resolve().parent.parent.parent / "frontend" / "dist"
if STATIC_DIR.exists():
    assets_dir = STATIC_DIR / "assets"
    if assets_dir.exists():
        app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

    @app.get("/{full_path:path}")
    async def serve_spa(full_path: str):
        if full_path.startswith("api/"):
            return {"detail": "Not Found"}
        target = (STATIC_DIR / full_path).resolve()
        if target.is_relative_to(STATIC_DIR.resolve()) and target.is_file():
            return FileResponse(str(target))
        return FileResponse(str(STATIC_DIR / "index.html"))
