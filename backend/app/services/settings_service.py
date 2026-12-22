import json
from app.database import get_conn, now_str
from app.models import AppSettings

SETTINGS_KEY = "global_config"


def get_settings() -> AppSettings:
    with get_conn() as conn:
        row = conn.execute(
            "SELECT value FROM app_settings WHERE key = ?",
            (SETTINGS_KEY,),
        ).fetchone()
        if not row:
            return AppSettings()
        try:
            data = json.loads(row["value"])
            return AppSettings.model_validate(data)
        except Exception:
            return AppSettings()


def save_settings(settings: AppSettings) -> AppSettings:
    payload = settings.model_dump_json()
    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO app_settings (key, value, updated_at)
            VALUES (?, ?, ?)
            ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at
            """,
            (SETTINGS_KEY, payload, now_str()),
        )
    return settings


def get_category_root_dir(settings: AppSettings, category: str) -> str:
    mapping = {
        "tv": settings.quark.tv_dir,
        "movie": settings.quark.movie_dir,
        "anime": settings.quark.anime_dir,
        "variety": settings.quark.variety_dir,
    }
    return (mapping.get(category) or settings.quark.tv_dir or "/影视/电视剧").rstrip("/")


def build_default_save_dir(
    settings: AppSettings,
    title: str,
    category: str = "tv",
    year: str = "",
    season: int = 1,
) -> str:
    root = get_category_root_dir(settings, category)
    safe_title = "".join(c for c in title.strip() if c not in r'\/:*?"<>|').strip() or "未命名"
    folder = f"{safe_title} ({year})" if year else safe_title
    if category == "movie":
        return f"{root}/{folder}"
    return f"{root}/{folder}/Season {season}"
