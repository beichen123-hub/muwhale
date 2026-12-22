from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class QuarkSettings(BaseModel):
    cookie: str = ""
    tv_dir: str = "/影视/电视剧"
    movie_dir: str = "/影视/电影"
    anime_dir: str = "/影视/动漫"
    variety_dir: str = "/影视/综艺"
    filter_ads: bool = True
    ad_keywords: str = "广告,推广,公众号,加群,扫码,备用,必看,教程,下载APP"


class PanSouSettings(BaseModel):
    base_url: str = "http://localhost:8888"
    token: str = ""
    timeout: int = 25


class SmartStrmSettings(BaseModel):
    enabled: bool = True
    webhook_url: str = ""
    default_task: str = "电视剧"
    tv_task: str = "电视剧"
    movie_task: str = "电影"
    anime_task: str = "动漫"
    variety_task: str = "综艺"
    event: str = "cs_strm"
    path_prefix: str = ""


class TmdbSettings(BaseModel):
    api_key: str = ""
    api_base: str = "https://api.themoviedb.org/3"
    image_base: str = "https://image.tmdb.org/t/p/w500"
    proxy: str = ""
    omdb_api_key: str = ""


class NotifySettings(BaseModel):
    enabled: bool = False
    on_success: bool = True
    on_error: bool = True
    telegram_enabled: bool = False
    telegram_bot_token: str = ""
    telegram_chat_id: str = ""
    telegram_api_base: str = "https://api.telegram.org"
    wecom_enabled: bool = False
    wecom_webhook_url: str = ""
    bark_enabled: bool = False
    bark_url: str = ""
    webhook_enabled: bool = False
    webhook_url: str = ""


class AppSettings(BaseModel):
    quark: QuarkSettings = Field(default_factory=QuarkSettings)
    pansou: PanSouSettings = Field(default_factory=PanSouSettings)
    smartstrm: SmartStrmSettings = Field(default_factory=SmartStrmSettings)
    tmdb: TmdbSettings = Field(default_factory=TmdbSettings)
    notify: NotifySettings = Field(default_factory=NotifySettings)


class SharePreviewRequest(BaseModel):
    share_url: str
    passcode: str = ""
    pdir_fid: str = "0"


class SaveTransferRequest(BaseModel):
    title: str
    media_type: str = "tv"
    category: str = "tv"
    year: str = ""
    season: int = Field(1, ge=1)
    share_url: str
    passcode: str = ""
    save_dir: str = ""
    fid_list: Optional[List[str]] = None
    fid_token_list: Optional[List[str]] = None
    pdir_fid: str = "0"
    trigger_smartstrm: bool = True


class AutoBestSaveRequest(BaseModel):
    title: str
    media_type: str = "tv"
    category: str = "tv"
    year: str = ""
    season: int = Field(1, ge=1)
    save_dir: str = ""
    quality_prefer: str = "4K,2160P,1080P"


class SubscriptionCreate(BaseModel):
    title: str
    original_title: str = ""
    media_type: str = "tv"
    category: str = "tv"
    year: str = ""
    poster_url: str = ""
    douban_id: str = ""
    tmdb_id: Optional[int] = None
    season: int = Field(1, ge=1)
    total_episodes: int = 0
    quality_prefer: str = "4K,2160P,1080P"
    save_dir: str = ""
    bound_share_url: str = ""
    bound_share_pwd: str = ""
    schedule_cron: str = "0 */4 * * *"
    next_air_date: str = ""
    auto_rename: bool = False
    enabled: bool = True
    run_immediately: bool = False


class SubscriptionUpdate(BaseModel):
    title: Optional[str] = None
    category: Optional[str] = None
    season: Optional[int] = Field(None, ge=1)
    total_episodes: Optional[int] = None
    quality_prefer: Optional[str] = None
    save_dir: Optional[str] = None
    bound_share_url: Optional[str] = None
    bound_share_pwd: Optional[str] = None
    schedule_cron: Optional[str] = None
    auto_rename: Optional[bool] = None
    enabled: Optional[bool] = None


class MkdirRequest(BaseModel):
    path: str


class TestNotifyRequest(BaseModel):
    settings: Optional[NotifySettings] = None


class TestSmartStrmRequest(BaseModel):
    savepath: str = "/影视/电视剧"
    category: str = "tv"
    settings: Optional[SmartStrmSettings] = None
