import re
from typing import Any, Dict, List, Optional
from urllib.parse import quote
import httpx
from app.models import TmdbSettings

DOUBAN_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
    ),
    "Referer": "https://movie.douban.com/",
}

DOUBAN_MOBILE_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (iPhone; CPU iPhone OS 17_5 like Mac OS X) "
        "AppleWebKit/605.1.15 (KHTML, like Gecko) Mobile/15E148 MicroMessenger/8.0.50"
    ),
    "Referer": "https://servicewechat.com/wx2f9b06c1de1ccfca/91/page-frame.html",
}

# Real-time Douban App collections (much fresher & higher quality than legacy search_subjects)
DOUBAN_COLLECTIONS = {
    "realtime_hot": ("subject_real_time_hotest", "tv", "tv"),
    "tv_hot": ("tv_hot", "tv", "tv"),
    "tv_cn": ("tv_domestic", "tv", "tv"),
    "tv_us": ("tv_american", "tv", "tv"),
    "tv_kr": ("tv_korean", "tv", "tv"),
    "tv_jp": ("tv_japanese", "tv", "tv"),
    "anime": ("tv_animation", "tv", "anime"),
    "variety": ("tv_variety_show", "tv", "variety"),
    "movie_showing": ("movie_showing", "movie", "movie"),
    "movie_hot": ("movie_hot_gaia", "movie", "movie"),
    "movie_foreign": ("movie_hot_gaia", "movie", "movie"),
}

# Mapping for Douban Rexxar recommend endpoint (supports exact year tags 2000-2026)
DOUBAN_RECOMMEND_MAP = {
    "realtime_hot": ("tv", "", "tv"),
    "tv_hot": ("tv", "", "tv"),
    "tv_cn": ("tv", "国产剧", "tv"),
    "tv_us": ("tv", "美剧", "tv"),
    "tv_kr": ("tv", "韩剧", "tv"),
    "tv_jp": ("tv", "日剧", "tv"),
    "anime": ("tv", "动画", "anime"),
    "variety": ("tv", "综艺", "variety"),
    "movie_showing": ("movie", "", "movie"),
    "movie_hot": ("movie", "", "movie"),
    "movie_foreign": ("movie", "欧美", "movie"),
}

LEGACY_TAG_MAP = {
    "realtime_hot": ("tv", "热门", "tv"),
    "tv_hot": ("tv", "热门", "tv"),
    "tv_cn": ("tv", "国产剧", "tv"),
    "tv_us": ("tv", "美剧", "tv"),
    "tv_jp": ("tv", "日剧", "tv"),
    "tv_kr": ("tv", "韩剧", "tv"),
    "anime": ("tv", "日本动画", "anime"),
    "variety": ("tv", "综艺", "variety"),
    "movie_showing": ("movie", "最新", "movie"),
    "movie_hot": ("movie", "热门", "movie"),
}

IMDB_ID_RE = re.compile(r"IMDb:?\s*(?:</span>)?\s*(tt\d{6,9})", re.IGNORECASE)


def proxy_image_url(raw_url: str) -> str:
    if not raw_url:
        return ""
    if "doubanio.com" in raw_url:
        return f"/api/discover/image?url={quote(raw_url, safe='')}"
    return raw_url


async def _fetch_douban_collection_raw(
    client: httpx.AsyncClient,
    collection_id: str,
    default_type: str,
    default_cat: str,
    start: int,
    count: int,
) -> List[Dict[str, Any]]:
    resp = await client.get(
        f"https://m.douban.com/rexxar/api/v2/subject_collection/{collection_id}/items",
        params={"start": start, "count": count, "items_only": 1, "for_mobile": 1},
        headers=DOUBAN_MOBILE_HEADERS,
    )
    if resp.status_code != 200:
        return []
    items = resp.json().get("subject_collection_items") or []
    out = []
    for s in items:
        mtype = "movie" if s.get("type") == "movie" else default_type
        cat = "movie" if mtype == "movie" else default_cat
        pic = (
            (s.get("pic") or {}).get("large")
            or (s.get("pic") or {}).get("normal")
            or (s.get("cover") or {}).get("url")
            or ""
        )
        rating_val = (s.get("rating") or {}).get("value")
        year = str(s.get("year") or "")
        if not year and s.get("card_subtitle"):
            ym = re.search(r"(19|20)\d{2}", s["card_subtitle"])
            if ym:
                year = ym.group(0)
        out.append(
            {
                "id": f"douban_{s.get('id')}",
                "douban_id": str(s.get("id", "")),
                "tmdb_id": None,
                "title": s.get("title", ""),
                "original_title": "",
                "rating": f"{float(rating_val):.1f}" if rating_val else "",
                "year": year,
                "poster": proxy_image_url(pic),
                "media_type": mtype,
                "category": cat,
                "overview": s.get("card_subtitle") or s.get("info") or "",
                "episodes_info": s.get("episodes_info") or "",
                "source": "douban",
            }
        )
    return out


async def fetch_douban_list(board: str = "tv_hot", page: int = 1, limit: int = 24) -> List[Dict[str, Any]]:
    collection_id, default_type, default_cat = DOUBAN_COLLECTIONS.get(board, ("tv_hot", "tv", "tv"))
    start = max(page - 1, 0) * limit

    async with httpx.AsyncClient(timeout=15, follow_redirects=True) as client:
        # 1. Primary: Douban Rexxar subject_collection (real-time hot lists)
        try:
            out = await _fetch_douban_collection_raw(client, collection_id, default_type, default_cat, start, limit)
            # If Douban caps a single request (e.g. 20), fetch the remaining slice so rows are always full (24)
            if out and len(out) < limit:
                seen = {x["id"] for x in out}
                extra = await _fetch_douban_collection_raw(
                    client, collection_id, default_type, default_cat, start + len(out), limit - len(out)
                )
                for x in extra:
                    if x["id"] not in seen and len(out) < limit:
                        seen.add(x["id"])
                        out.append(x)
                # For realtime_hot (which often has only 20 items total), top up from tv_hot to fill exact 24
                if len(out) < limit and board == "realtime_hot":
                    topup = await _fetch_douban_collection_raw(client, "tv_hot", "tv", "tv", 0, 24)
                    for x in topup:
                        if x["id"] not in seen and len(out) < limit:
                            seen.add(x["id"])
                            out.append(x)
            if out:
                return out
        except Exception:
            pass

        # 2. Fallback: legacy search_subjects
        media_type, tag, category = LEGACY_TAG_MAP.get(board, ("tv", "热门", "tv"))
        resp2 = await client.get(
            "https://movie.douban.com/j/search_subjects",
            params={
                "type": media_type,
                "tag": tag,
                "sort": "recommend",
                "page_limit": limit,
                "page_start": start,
            },
            headers=DOUBAN_HEADERS,
        )
        resp2.raise_for_status()
        subjects = resp2.json().get("subjects") or []
        return [
            {
                "id": f"douban_{s.get('id')}",
                "douban_id": str(s.get("id", "")),
                "tmdb_id": None,
                "title": s.get("title", ""),
                "original_title": "",
                "rating": s.get("rate", ""),
                "year": "",
                "poster": proxy_image_url(s.get("cover", "")),
                "media_type": media_type,
                "category": category,
                "overview": s.get("episodes_info", ""),
                "episodes_info": s.get("episodes_info", ""),
                "source": "douban",
            }
            for s in subjects
        ]


async def fetch_douban_recommend(
    board: str = "movie_foreign",
    year: Optional[int] = None,
    page: int = 1,
    limit: int = 24,
) -> List[Dict[str, Any]]:
    kind, tag, default_cat = DOUBAN_RECOMMEND_MAP.get(board, ("movie", "", "movie"))
    tags_parts = []
    if year:
        tags_parts.append(str(year))
    if tag:
        tags_parts.append(tag)
    tags_str = ",".join(tags_parts)
    sort_mode = "T" if year else "U"  # T=popularity/classic for a specific year, U=recent hot when browsing all
    start = max(page - 1, 0) * limit

    async with httpx.AsyncClient(timeout=15, follow_redirects=True) as client:
        resp = await client.get(
            f"https://m.douban.com/rexxar/api/v2/{kind}/recommend",
            params={
                "refresh": 0,
                "start": start,
                "count": limit,
                "selected_categories": "{}",
                "uncollect": "false",
                "tags": tags_str,
                "sort": sort_mode,
            },
            headers=DOUBAN_MOBILE_HEADERS,
        )
        resp.raise_for_status()
        items = resp.json().get("items") or []

    seen = set()
    out: List[Dict[str, Any]] = []
    for s in items:
        sid = s.get("id")
        if not sid:
            continue
        uid = f"douban_{sid}"
        if uid in seen:
            continue
        seen.add(uid)
        pic = (
            (s.get("pic") or {}).get("large")
            or (s.get("pic") or {}).get("normal")
            or (s.get("cover") or {}).get("url")
            or ""
        )
        rating_val = (s.get("rating") or {}).get("value")
        item_year = str(s.get("year") or "")
        if not item_year and s.get("card_subtitle"):
            ym = re.search(r"(19|20)\d{2}", s["card_subtitle"])
            if ym:
                item_year = ym.group(0)
        if not item_year and year:
            item_year = str(year)
        mtype = "movie" if s.get("type") == "movie" or kind == "movie" else "tv"
        out.append(
            {
                "id": uid,
                "douban_id": str(sid),
                "tmdb_id": None,
                "title": s.get("title", ""),
                "original_title": "",
                "rating": f"{float(rating_val):.1f}" if rating_val else "",
                "year": item_year,
                "poster": proxy_image_url(pic),
                "media_type": mtype,
                "category": "movie" if mtype == "movie" else default_cat,
                "overview": s.get("card_subtitle") or "",
                "episodes_info": s.get("episodes_info") or "",
                "source": "douban",
            }
        )
    return out


async def fetch_tmdb_by_year(
    tmdb: TmdbSettings,
    board: str = "tmdb_tv_trending",
    year: int = 2026,
    page: int = 1,
    limit: int = 24,
) -> List[Dict[str, Any]]:
    if not tmdb.api_key:
        return []
    base = (tmdb.api_base or "https://api.themoviedb.org/3").rstrip("/")
    img_base = (tmdb.image_base or "https://image.tmdb.org/t/p/w500").rstrip("/")

    is_movie = board.startswith("tmdb_movie") or board.startswith("movie_")
    ep = "/discover/movie" if is_movie else "/discover/tv"
    media_type = "movie" if is_movie else "tv"
    category = "movie" if is_movie else "tv"

    base_params: Dict[str, Any] = {
        "api_key": tmdb.api_key,
        "language": "zh-CN",
        "sort_by": "popularity.desc",
        "include_adult": "false",
    }
    if is_movie:
        base_params["primary_release_year"] = year
    else:
        base_params["first_air_date_year"] = year

    start_idx = max(page - 1, 0) * limit
    end_idx = start_idx + limit
    seen_ids = set()
    unique_raw: List[Dict[str, Any]] = []
    tp = 1
    max_pages = max(((end_idx - 1) // 20) + 3, 4)

    async with _tmdb_client(tmdb) as client:
        while len(unique_raw) < end_idx and tp <= max_pages:
            resp = await client.get(f"{base}{ep}", params={**base_params, "page": tp})
            resp.raise_for_status()
            payload = resp.json()
            page_results = payload.get("results") or []
            if not page_results:
                break
            for it in page_results:
                tid = it.get("id")
                if tid is None:
                    continue
                dedup_key = (media_type, tid)
                if dedup_key in seen_ids:
                    continue
                seen_ids.add(dedup_key)
                unique_raw.append(it)
            total_pages = payload.get("total_pages") or tp
            if tp >= total_pages:
                break
            tp += 1

    items = unique_raw[start_idx:end_idx]
    results = []
    for it in items:
        date_str = it.get("first_air_date") or it.get("release_date") or ""
        item_year = date_str[:4] if len(date_str) >= 4 else str(year)
        poster_path = it.get("poster_path") or ""
        backdrop_path = it.get("backdrop_path") or ""
        results.append(
            {
                "id": f"tmdb_{media_type}_{it.get('id')}",
                "douban_id": "",
                "tmdb_id": it.get("id"),
                "title": it.get("name") or it.get("title") or "",
                "original_title": it.get("original_name") or it.get("original_title") or "",
                "rating": f"{it.get('vote_average', 0):.1f}" if it.get("vote_average") else "",
                "year": item_year,
                "poster": f"{img_base}{poster_path}" if poster_path else "",
                "backdrop": f"https://image.tmdb.org/t/p/w1280{backdrop_path}" if backdrop_path else "",
                "media_type": media_type,
                "category": category,
                "overview": it.get("overview") or "",
                "episodes_info": "",
                "source": "tmdb",
            }
        )
    return results


def _tmdb_client(tmdb: TmdbSettings) -> httpx.AsyncClient:
    kwargs: Dict[str, Any] = {"timeout": 15, "follow_redirects": True}
    if tmdb.proxy:
        kwargs["proxy"] = tmdb.proxy
    return httpx.AsyncClient(**kwargs)


async def fetch_tmdb_list(tmdb: TmdbSettings, board: str = "tmdb_tv_trending", page: int = 1, limit: int = 24) -> List[Dict[str, Any]]:
    if not tmdb.api_key:
        return []
    base = (tmdb.api_base or "https://api.themoviedb.org/3").rstrip("/")
    img_base = (tmdb.image_base or "https://image.tmdb.org/t/p/w500").rstrip("/")

    endpoints = {
        "tmdb_tv_trending": ("/trending/tv/week", "tv", "tv"),
        "tmdb_tv_on_air": ("/tv/on_the_air", "tv", "tv"),
        "tmdb_movie_trending": ("/trending/movie/week", "movie", "movie"),
    }
    ep, media_type, category = endpoints.get(board, ("/trending/tv/week", "tv", "tv"))

    # TMDB pages are 20 items each and may contain intra-page or cross-page duplicates.
    # Deduplicate in-order by (media_type, tmdb_id) up to the requested slice end.
    start_idx = max(page - 1, 0) * limit
    end_idx = start_idx + limit

    seen_ids = set()
    unique_raw: List[Dict[str, Any]] = []
    tp = 1
    max_pages = max(((end_idx - 1) // 20) + 3, 4)

    async with _tmdb_client(tmdb) as client:
        while len(unique_raw) < end_idx and tp <= max_pages:
            resp = await client.get(
                f"{base}{ep}",
                params={"api_key": tmdb.api_key, "language": "zh-CN", "page": tp},
            )
            resp.raise_for_status()
            payload = resp.json()
            page_results = payload.get("results") or []
            if not page_results:
                break
            for it in page_results:
                tid = it.get("id")
                if tid is None:
                    continue
                dedup_key = (media_type, tid)
                if dedup_key in seen_ids:
                    continue
                seen_ids.add(dedup_key)
                unique_raw.append(it)
            total_pages = payload.get("total_pages") or tp
            if tp >= total_pages:
                break
            tp += 1

    items = unique_raw[start_idx:end_idx]

    results = []
    for it in items:
        date_str = it.get("first_air_date") or it.get("release_date") or ""
        year = date_str[:4] if len(date_str) >= 4 else ""
        poster_path = it.get("poster_path") or ""
        backdrop_path = it.get("backdrop_path") or ""
        results.append(
            {
                "id": f"tmdb_{media_type}_{it.get('id')}",
                "douban_id": "",
                "tmdb_id": it.get("id"),
                "title": it.get("name") or it.get("title") or "",
                "original_title": it.get("original_name") or it.get("original_title") or "",
                "rating": f"{it.get('vote_average', 0):.1f}" if it.get("vote_average") else "",
                "year": year,
                "poster": f"{img_base}{poster_path}" if poster_path else "",
                "backdrop": f"https://image.tmdb.org/t/p/w1280{backdrop_path}" if backdrop_path else "",
                "media_type": media_type,
                "category": category,
                "overview": it.get("overview") or "",
                "episodes_info": "",
                "source": "tmdb",
            }
        )
    return results


async def search_media(tmdb: TmdbSettings, query: str) -> List[Dict[str, Any]]:
    results: List[Dict[str, Any]] = []
    if tmdb.api_key:
        base = (tmdb.api_base or "https://api.themoviedb.org/3").rstrip("/")
        img_base = (tmdb.image_base or "https://image.tmdb.org/t/p/w500").rstrip("/")
        try:
            async with _tmdb_client(tmdb) as client:
                resp = await client.get(
                    f"{base}/search/multi",
                    params={"api_key": tmdb.api_key, "language": "zh-CN", "query": query},
                )
                if resp.status_code == 200:
                    for it in resp.json().get("results") or []:
                        mtype = it.get("media_type")
                        if mtype not in ("tv", "movie"):
                            continue
                        date_str = it.get("first_air_date") or it.get("release_date") or ""
                        poster_path = it.get("poster_path") or ""
                        results.append(
                            {
                                "id": f"tmdb_{mtype}_{it.get('id')}",
                                "douban_id": "",
                                "tmdb_id": it.get("id"),
                                "title": it.get("name") or it.get("title") or "",
                                "original_title": it.get("original_name") or it.get("original_title") or "",
                                "rating": f"{it.get('vote_average', 0):.1f}" if it.get("vote_average") else "",
                                "year": date_str[:4] if len(date_str) >= 4 else "",
                                "poster": f"{img_base}{poster_path}" if poster_path else "",
                                "media_type": mtype,
                                "category": mtype,
                                "overview": it.get("overview") or "",
                                "episodes_info": "",
                                "source": "tmdb",
                            }
                        )
        except Exception:
            pass

    if not results:
        try:
            async with httpx.AsyncClient(timeout=12, headers=DOUBAN_HEADERS) as client:
                resp = await client.get(
                    "https://movie.douban.com/j/subject_suggest",
                    params={"q": query},
                )
                if resp.status_code == 200:
                    for s in resp.json() or []:
                        if s.get("type") not in ("movie", "tv"):
                            continue
                        mtype = "movie" if s.get("type") == "movie" else "tv"
                        results.append(
                            {
                                "id": f"douban_{s.get('id')}",
                                "douban_id": str(s.get("id", "")),
                                "tmdb_id": None,
                                "title": s.get("title", ""),
                                "original_title": s.get("sub_title", ""),
                                "rating": "",
                                "year": str(s.get("year") or ""),
                                "poster": proxy_image_url(s.get("img", "")),
                                "media_type": mtype,
                                "category": mtype,
                                "overview": s.get("episode") or "",
                                "episodes_info": s.get("episode") or "",
                                "source": "douban",
                            }
                        )
        except Exception:
            pass
    return results


async def enrich_with_tmdb(tmdb: TmdbSettings, title: str, media_type: str = "tv", tmdb_id: Optional[int] = None) -> Dict[str, Any]:
    if not tmdb.api_key:
        return {}
    base = (tmdb.api_base or "https://api.themoviedb.org/3").rstrip("/")
    img_base = (tmdb.image_base or "https://image.tmdb.org/t/p/w500").rstrip("/")
    try:
        async with _tmdb_client(tmdb) as client:
            resolved_id = tmdb_id
            if not resolved_id:
                clean_title = re.sub(
                    r"\s*(?:Season\s*\d+|S\d{1,2}|第[一二三四五六七八九十\d]+季).*$",
                    "",
                    title or "",
                    flags=re.IGNORECASE,
                ).strip() or title
                ep = "/search/movie" if media_type == "movie" else "/search/tv"
                s_resp = await client.get(
                    f"{base}{ep}",
                    params={"api_key": tmdb.api_key, "language": "zh-CN", "query": clean_title},
                )
                items = s_resp.json().get("results") or []
                if not items:
                    return {}
                resolved_id = items[0].get("id")

            detail_ep = f"/movie/{resolved_id}" if media_type == "movie" else f"/tv/{resolved_id}"
            d_resp = await client.get(
                f"{base}{detail_ep}",
                params={"api_key": tmdb.api_key, "language": "zh-CN", "append_to_response": "external_ids"},
            )
            if d_resp.status_code != 200:
                return {}
            d = d_resp.json()
            date_str = d.get("first_air_date") or d.get("release_date") or ""
            next_ep = d.get("next_episode_to_air") or {}
            poster_path = d.get("poster_path") or ""
            backdrop_path = d.get("backdrop_path") or ""
            imdb_id = (d.get("external_ids") or {}).get("imdb_id") or d.get("imdb_id") or ""
            return {
                "tmdb_id": resolved_id,
                "imdb_id": imdb_id,
                "title": d.get("name") or d.get("title") or title,
                "original_title": d.get("original_name") or d.get("original_title") or "",
                "year": date_str[:4] if len(date_str) >= 4 else "",
                "overview": d.get("overview") or "",
                "poster": f"{img_base}{poster_path}" if poster_path else "",
                "backdrop": f"https://image.tmdb.org/t/p/w1280{backdrop_path}" if backdrop_path else "",
                "tmdb_rating": f"{d.get('vote_average', 0):.1f}" if d.get("vote_average") else "",
                "number_of_seasons": d.get("number_of_seasons", 1),
                "number_of_episodes": d.get("number_of_episodes", 0),
                "status": d.get("status", ""),
                "next_air_date": next_ep.get("air_date", ""),
                "next_episode_number": next_ep.get("episode_number"),
            }
    except Exception:
        return {}


async def _fetch_douban_detail(douban_id: str, media_type: str = "tv") -> Dict[str, Any]:
    if not douban_id:
        return {}
    out: Dict[str, Any] = {"douban_id": douban_id}
    async with httpx.AsyncClient(timeout=12, follow_redirects=True) as client:
        for kind in ([media_type, "movie" if media_type == "tv" else "tv"]):
            try:
                r = await client.get(
                    f"https://m.douban.com/rexxar/api/v2/{kind}/{douban_id}",
                    headers=DOUBAN_MOBILE_HEADERS,
                )
                if r.status_code == 200:
                    d = r.json()
                    if d.get("title"):
                        rating_obj = d.get("rating") or {}
                        pic = (d.get("pic") or {}).get("large") or (d.get("pic") or {}).get("normal") or ""
                        out.update(
                            {
                                "title": d.get("title", ""),
                                "original_title": d.get("original_title", ""),
                                "year": str(d.get("year") or ""),
                                "overview": d.get("intro") or "",
                                "poster": proxy_image_url(pic),
                                "genres": d.get("genres") or [],
                                "countries": d.get("countries") or [],
                                "directors": [x.get("name") for x in (d.get("directors") or []) if x.get("name")][:4],
                                "actors": [x.get("name") for x in (d.get("actors") or []) if x.get("name")][:8],
                                "episodes_count": d.get("episodes_count") or 0,
                                "episodes_info": d.get("episodes_info") or "",
                                "douban_rating": f"{float(rating_obj['value']):.1f}" if rating_obj.get("value") else "",
                                "douban_votes": rating_obj.get("count") or 0,
                                "pubdate": (d.get("pubdate") or [""])[0] if isinstance(d.get("pubdate"), list) else "",
                            }
                        )
                        break
            except Exception:
                continue

        # Try extracting IMDb ID from Douban web page (lightweight regex)
        try:
            html_resp = await client.get(
                f"https://movie.douban.com/subject/{douban_id}/",
                headers=DOUBAN_HEADERS,
            )
            if html_resp.status_code == 200:
                m = IMDB_ID_RE.search(html_resp.text)
                if m:
                    out["imdb_id"] = m.group(1)
        except Exception:
            pass
    return out


async def _fetch_foreign_ratings(
    tmdb: TmdbSettings,
    title: str,
    original_title: str = "",
    imdb_id: str = "",
    year: str = "",
    media_type: str = "tv",
) -> Dict[str, Any]:
    ratings: Dict[str, Any] = {
        "imdb_id": imdb_id,
        "imdb_rating": "",
        "rt_critics": "",
        "rt_audience": "",
        "metacritic": "",
        "rt_url": "",
    }
    raw_query = (original_title or title or "").strip()
    query_name = re.sub(
        r"\s*(?:Season\s*\d+|S\d{1,2}|第[一二三四五六七八九十\d]+季).*$",
        "",
        raw_query,
        flags=re.IGNORECASE,
    ).strip() or raw_query
    ua_headers = {"User-Agent": DOUBAN_HEADERS["User-Agent"]}

    # 1. Resolve IMDb ID via IMDb public suggestion API if missing
    if not ratings["imdb_id"] and query_name:
        try:
            async with _tmdb_client(tmdb) as client:
                r = await client.get(
                    f"https://v3.sg.media-imdb.com/suggestion/x/{quote(query_name)}.json",
                    headers=ua_headers,
                )
                if r.status_code == 200:
                    candidates = [
                        it for it in (r.json().get("d") or [])
                        if str(it.get("id", "")).startswith("tt")
                    ]
                    if candidates:
                        want_tv = media_type == "tv"
                        best = candidates[0]
                        for c in candidates[:6]:
                            qid = (c.get("qid") or "").lower()
                            is_tv = "tv" in qid
                            if is_tv == want_tv:
                                if not year or str(c.get("y") or "") == str(year):
                                    best = c
                                    break
                                best = c
                        ratings["imdb_id"] = best["id"]
        except Exception:
            pass

    # 2. OMDb API (if API key configured - authoritative for RT + IMDb + Metacritic)
    if tmdb.omdb_api_key:
        try:
            params: Dict[str, str] = {"apikey": tmdb.omdb_api_key}
            if ratings["imdb_id"]:
                params["i"] = ratings["imdb_id"]
            else:
                params["t"] = query_name
                if year:
                    params["y"] = year
            async with _tmdb_client(tmdb) as client:
                r = await client.get("https://www.omdbapi.com/", params=params)
                if r.status_code == 200:
                    d = r.json()
                    if d.get("Response") == "True":
                        if d.get("imdbID"):
                            ratings["imdb_id"] = d["imdbID"]
                        if d.get("imdbRating") and d["imdbRating"] != "N/A":
                            ratings["imdb_rating"] = d["imdbRating"]
                        if d.get("Metascore") and d["Metascore"] != "N/A":
                            ratings["metacritic"] = d["Metascore"]
                        for item in d.get("Ratings") or []:
                            src = (item.get("Source") or "").lower()
                            val = item.get("Value") or ""
                            if "rotten tomatoes" in src and val and val != "N/A":
                                ratings["rt_critics"] = val
        except Exception:
            pass

    # 3. IMDb rating fallback via public Cinemeta API (zero-config, fast)
    if not ratings["imdb_rating"]:
        try:
            c_types = ["series", "movie"] if media_type == "tv" else ["movie", "series"]
            candidate_ids: List[str] = []
            if ratings["imdb_id"]:
                candidate_ids.append(ratings["imdb_id"])
            if query_name:
                async with _tmdb_client(tmdb) as client:
                    sr = await client.get(
                        f"https://v3.sg.media-imdb.com/suggestion/x/{quote(query_name)}.json",
                        headers=ua_headers,
                    )
                    if sr.status_code == 200:
                        for it in (sr.json().get("d") or [])[:4]:
                            tid = str(it.get("id", ""))
                            if tid.startswith("tt") and tid not in candidate_ids:
                                candidate_ids.append(tid)
            async with _tmdb_client(tmdb) as client:
                for tid in candidate_ids:
                    for ct in c_types:
                        r = await client.get(
                            f"https://v3-cinemeta.strem.io/meta/{ct}/{tid}.json",
                            headers=ua_headers,
                        )
                        if r.status_code == 200:
                            meta = r.json().get("meta") or {}
                            val = meta.get("imdbRating")
                            if val and str(val) != "N/A":
                                ratings["imdb_id"] = tid
                                ratings["imdb_rating"] = str(val)
                                break
                    if ratings["imdb_rating"]:
                        break
        except Exception:
            pass

    # 4. Rotten Tomatoes public search page HTML fallback (filtered by /tv/ vs /m/)
    if not ratings["rt_critics"] and query_name:
        try:
            async with _tmdb_client(tmdb) as client:
                r = await client.get(
                    "https://www.rottentomatoes.com/search",
                    params={"search": query_name},
                    headers=ua_headers,
                )
                if r.status_code == 200:
                    rows = re.findall(
                        r"<search-page-media-row\b([^>]*)>(.*?)</search-page-media-row>",
                        r.text,
                        re.S,
                    )
                    want_prefix = "https://www.rottentomatoes.com/tv/" if media_type == "tv" else "https://www.rottentomatoes.com/m/"
                    matched_rows = []
                    for attrs, body in rows:
                        hr = re.search(r'href="(https://www\.rottentomatoes\.com/[^"]+)"', body)
                        url = hr.group(1) if hr else ""
                        if not url.startswith(want_prefix):
                            continue
                        sc = re.search(r'tomatometerscore="(\d+)"', attrs)
                        yr = re.search(r'(?:releaseyear|startyear)="(\d+)"', attrs)
                        matched_rows.append(
                            {
                                "url": url,
                                "score": sc.group(1) if sc else "",
                                "year": yr.group(1) if yr else "",
                            }
                        )
                    if matched_rows:
                        best = matched_rows[0]
                        if year:
                            for cand in matched_rows[:6]:
                                if cand["year"] == str(year):
                                    best = cand
                                    break
                        if not best["score"]:
                            for cand in matched_rows[:5]:
                                if cand["score"]:
                                    best = cand
                                    break
                        if best["score"]:
                            ratings["rt_critics"] = f"{best['score']}%"
                        if best["url"]:
                            ratings["rt_url"] = best["url"]
        except Exception:
            pass

    return ratings


async def get_media_detail(
    tmdb: TmdbSettings,
    title: str,
    media_type: str = "tv",
    douban_id: str = "",
    tmdb_id: Optional[int] = None,
) -> Dict[str, Any]:
    resolved_douban_id = douban_id
    if not resolved_douban_id and title:
        try:
            async with httpx.AsyncClient(timeout=10, headers=DOUBAN_HEADERS) as client:
                r = await client.get("https://movie.douban.com/j/subject_suggest", params={"q": title})
                if r.status_code == 200:
                    arr = r.json() or []
                    if arr:
                        resolved_douban_id = str(arr[0].get("id", ""))
        except Exception:
            pass

    db_info = await _fetch_douban_detail(resolved_douban_id, media_type=media_type) if resolved_douban_id else {}
    tmdb_info = await enrich_with_tmdb(tmdb, title=db_info.get("title") or title, media_type=media_type, tmdb_id=tmdb_id)

    final_title = db_info.get("title") or tmdb_info.get("title") or title
    orig_title = db_info.get("original_title") or tmdb_info.get("original_title") or ""
    year = db_info.get("year") or tmdb_info.get("year") or ""
    imdb_id = db_info.get("imdb_id") or tmdb_info.get("imdb_id") or ""

    foreign = await _fetch_foreign_ratings(
        tmdb,
        title=final_title,
        original_title=orig_title,
        imdb_id=imdb_id,
        year=year,
        media_type=media_type,
    )

    return {
        "title": final_title,
        "original_title": orig_title,
        "media_type": media_type,
        "douban_id": resolved_douban_id,
        "tmdb_id": tmdb_info.get("tmdb_id") or tmdb_id,
        "imdb_id": foreign.get("imdb_id") or imdb_id,
        "year": year,
        "pubdate": db_info.get("pubdate") or "",
        "poster": db_info.get("poster") or tmdb_info.get("poster") or "",
        "backdrop": tmdb_info.get("backdrop") or "",
        "overview": db_info.get("overview") or tmdb_info.get("overview") or "暂无剧情简介",
        "genres": db_info.get("genres") or [],
        "countries": db_info.get("countries") or [],
        "directors": db_info.get("directors") or [],
        "actors": db_info.get("actors") or [],
        "episodes_count": db_info.get("episodes_count") or tmdb_info.get("number_of_episodes") or 0,
        "episodes_info": db_info.get("episodes_info") or "",
        "number_of_seasons": tmdb_info.get("number_of_seasons") or 1,
        "next_air_date": tmdb_info.get("next_air_date") or "",
        "ratings": {
            "douban": db_info.get("douban_rating") or "",
            "douban_votes": db_info.get("douban_votes") or 0,
            "tmdb": tmdb_info.get("tmdb_rating") or "",
            "imdb": foreign.get("imdb_rating") or "",
            "rt_critics": foreign.get("rt_critics") or "",
            "rt_audience": foreign.get("rt_audience") or "",
            "metacritic": foreign.get("metacritic") or "",
            "rt_url": foreign.get("rt_url") or "",
        },
    }
