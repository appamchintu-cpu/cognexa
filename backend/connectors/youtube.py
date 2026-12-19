from __future__ import annotations
import os
import re
from datetime import datetime
from typing import Any
import httpx
from .. import api_keys
from ..db import connect


def ensure_connections_table() -> None:
    with connect() as db:
        db.execute("""
            CREATE TABLE IF NOT EXISTS social_connections (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                business_id INTEGER NOT NULL,
                product_id INTEGER,
                platform TEXT NOT NULL,
                channel_id TEXT NOT NULL,
                channel_handle TEXT,
                uploads_playlist_id TEXT,
                subscriber_count INTEGER,
                total_views INTEGER,
                last_synced_at TEXT,
                UNIQUE(business_id, product_id, platform, channel_id)
            )
        """)


def _read_env(key: str) -> str:
    return api_keys.get_credential(key)


def _extract_handle(url_or_handle: str) -> str:
    """Extract @handle or channel ID from YouTube URL or handle string."""
    if url_or_handle.startswith("@"):
        return url_or_handle
    
    # youtube.com/@handle
    match = re.search(r'youtube\.com/(@[\w-]+)', url_or_handle)
    if match:
        return match.group(1)
    
    # youtube.com/c/handle
    match = re.search(r'youtube\.com/c/([\w-]+)', url_or_handle)
    if match:
        return f"@{match.group(1)}"
    
    # youtube.com/channel/UC...
    match = re.search(r'youtube\.com/channel/(UC[\w-]+)', url_or_handle)
    if match:
        return match.group(1)
    
    # Already a handle
    if not url_or_handle.startswith("http"):
        return f"@{url_or_handle}" if not url_or_handle.startswith("@") else url_or_handle
    
    return url_or_handle


def _extract_channel_id(url_or_handle: str) -> str | None:
    """Extract channel ID from URL if present."""
    match = re.search(r'youtube\.com/channel/(UC[\w-]+)', url_or_handle)
    return match.group(1) if match else None


def _parse_duration_to_seconds(duration: str) -> int:
    """Convert ISO 8601 duration PT1M30S to seconds."""
    match = re.match(r'PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?', duration)
    if not match:
        return 0
    h, m, s = match.groups()
    return int(h or 0) * 3600 + int(m or 0) * 60 + int(s or 0)


async def _with_youtube_key(fn):
    """Run fn(api_key) over the YOUTUBE_API_KEY pool, rotating away dead keys."""
    keys = api_keys.get_credential_pool("YOUTUBE_API_KEY")
    if not keys:
        raise RuntimeError("YOUTUBE_API_KEY not configured")
    last_err: Exception | None = None
    for key in keys:
        try:
            return await fn(key)
        except httpx.HTTPStatusError as exc:
            code = exc.response.status_code
            if code in (401, 402, 403, 429) or 500 <= code < 600:
                api_keys.mark_key_failed("YOUTUBE_API_KEY", key, code)
                last_err = exc
                continue
            raise
        except (httpx.TimeoutException, httpx.TransportError) as exc:
            api_keys.mark_key_failed("YOUTUBE_API_KEY", key)
            last_err = exc
    raise last_err or RuntimeError("All YOUTUBE_API_KEY keys failed")


async def fetch_channel_data(handle_or_id: str) -> dict[str, Any]:
    """Fetch channel info from YouTube Data API v3 (1 quota unit)."""
    handle = _extract_handle(handle_or_id)

    async def attempt(api_key: str) -> dict[str, Any]:
        async with httpx.AsyncClient(timeout=30.0) as client:
            url = "https://www.googleapis.com/youtube/v3/channels"
            params = {
                "part": "snippet,contentDetails,statistics",
                "key": api_key,
            }
            if handle.startswith("@"):
                params["forHandle"] = handle[1:]  # API wants handle without @
            elif handle.startswith("UC"):
                params["id"] = handle
            else:
                params["forHandle"] = handle

            resp = await client.get(url, params=params)
            resp.raise_for_status()
            data = resp.json()

        if not data.get("items"):
            raise ValueError(f"Channel not found: {handle}")

        item = data["items"][0]
        return {
            "channel_id": item["id"],
            "channel_handle": handle,
            "uploads_playlist_id": item["contentDetails"]["relatedPlaylists"]["uploads"],
            "subscriber_count": int(item["statistics"].get("subscriberCount", 0)),
            "total_views": int(item["statistics"].get("viewCount", 0)),
            "title": item["snippet"]["title"],
        }

    return await _with_youtube_key(attempt)


async def fetch_recent_videos(uploads_playlist_id: str, max_results: int = 50) -> list[dict[str, Any]]:
    """Fetch recent videos from uploads playlist (1 quota unit for playlist + 1 for video stats)."""

    async def attempt(api_key: str) -> list[dict[str, Any]]:
        async with httpx.AsyncClient(timeout=30.0) as client:
            # Get video IDs from playlist
            url = "https://www.googleapis.com/youtube/v3/playlistItems"
            params = {
                "part": "snippet,contentDetails",
                "playlistId": uploads_playlist_id,
                "maxResults": min(max_results, 50),
                "key": api_key,
            }

            resp = await client.get(url, params=params)
            resp.raise_for_status()
            playlist_data = resp.json()

            video_ids = [item["contentDetails"]["videoId"] for item in playlist_data.get("items", [])]

            if not video_ids:
                return []

            # Get video statistics
            video_url = "https://www.googleapis.com/youtube/v3/videos"
            video_params = {
                "part": "snippet,contentDetails,statistics",
                "id": ",".join(video_ids),
                "key": api_key,
            }

            video_resp = await client.get(video_url, params=video_params)
            video_resp.raise_for_status()
            video_data = video_resp.json()

        videos = []
        for item in video_data.get("items", []):
            duration_sec = _parse_duration_to_seconds(item["contentDetails"]["duration"])
            post_type = "short" if duration_sec <= 60 else "video"

            videos.append({
                "external_id": item["id"],
                "title": item["snippet"]["title"],
                "description": item["snippet"]["description"],
                "published_at": item["snippet"]["publishedAt"][:10],  # YYYY-MM-DD
                "views": int(item["statistics"].get("viewCount", 0)),
                "likes": int(item["statistics"].get("likeCount", 0)),
                "comments": int(item["statistics"].get("commentCount", 0)),
                "post_type": post_type,
                "duration_seconds": duration_sec,
            })

        return videos

    return await _with_youtube_key(attempt)


def save_connection(business_id: int, product_id: int | None, channel_data: dict[str, Any]) -> None:
    """Save or update YouTube channel connection."""
    ensure_connections_table()
    with connect() as db:
        # Check if connection exists
        existing = db.execute(
            "SELECT id FROM social_connections WHERE business_id = ? AND (product_id IS ? OR (product_id IS NULL AND ? IS NULL)) AND platform = 'youtube' AND channel_id = ?",
            (business_id, product_id, product_id, channel_data["channel_id"])
        ).fetchone()
        
        if existing:
            db.execute("""
                UPDATE social_connections SET
                    channel_handle = ?,
                    uploads_playlist_id = ?,
                    subscriber_count = ?,
                    total_views = ?,
                    last_synced_at = ?
                WHERE id = ?
            """, (
                channel_data["channel_handle"],
                channel_data["uploads_playlist_id"],
                channel_data["subscriber_count"],
                channel_data["total_views"],
                datetime.utcnow().isoformat(),
                existing["id"],
            ))
        else:
            db.execute("""
                INSERT INTO social_connections (business_id, product_id, platform, channel_id, channel_handle, uploads_playlist_id, subscriber_count, total_views, last_synced_at)
                VALUES (?, ?, 'youtube', ?, ?, ?, ?, ?, ?)
            """, (
                business_id,
                product_id,
                channel_data["channel_id"],
                channel_data["channel_handle"],
                channel_data["uploads_playlist_id"],
                channel_data["subscriber_count"],
                channel_data["total_views"],
                datetime.utcnow().isoformat(),
            ))


def get_connection(business_id: int, product_id: int | None) -> dict[str, Any] | None:
    """Get YouTube connection for business/product."""
    ensure_connections_table()
    with connect() as db:
        row = db.execute(
            "SELECT * FROM social_connections WHERE business_id = ? AND product_id IS ? AND platform = 'youtube'",
            (business_id, product_id)
        ).fetchone()
        return dict(row) if row else None


def upsert_videos_as_posts(business_id: int, product_id: int | None, videos: list[dict[str, Any]]) -> int:
    """Insert or update YouTube videos as posts. Returns count of upserted posts."""
    from ..posts import ensure_table
    ensure_table()
    
    count = 0
    with connect() as db:
        for video in videos:
            # Engagement = likes + comments
            engagement = video["likes"] + video["comments"]
            
            # Check if post exists (handle NULL product_id correctly)
            existing = db.execute("""
                SELECT id FROM posts 
                WHERE business_id = ? 
                  AND (product_id IS ? OR (product_id IS NULL AND ? IS NULL))
                  AND platform = 'youtube' 
                  AND external_id = ?
            """, (business_id, product_id, product_id, video["external_id"])).fetchone()
            
            if existing:
                db.execute("""
                    UPDATE posts SET
                        likes = ?,
                        comments = ?,
                        engagement = ?,
                        views = ?
                    WHERE id = ?
                """, (
                    video["likes"],
                    video["comments"],
                    engagement,
                    video["views"],
                    existing["id"],
                ))
            else:
                db.execute("""
                    INSERT INTO posts (business_id, product_id, platform, external_id, post_type, topic, likes, comments, engagement, date, views)
                    VALUES (?, ?, 'youtube', ?, ?, ?, ?, ?, ?, ?, ?)
                """, (
                    business_id,
                    product_id,
                    video["external_id"],
                    video["post_type"],
                    video["title"][:100],  # Truncate topic to reasonable length
                    video["likes"],
                    video["comments"],
                    engagement,
                    video["published_at"],
                    video["views"],
                ))
            
            count += 1
    
    return count
