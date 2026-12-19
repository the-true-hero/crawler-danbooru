"""Danbooru v2 public JSON API adapter (`danbooru.donmai.us/posts.json`)."""

from __future__ import annotations

import os
import re
from typing import Any, Optional
from urllib.parse import urlparse

import httpx
from truehero_crawler import (
    CrawlDirection,
    DiscoveredImage,
    PageBatch,
    PlatformAdapter,
    detect_backend_ext,
)
from truehero_crawler.http import PoliteRateLimiter, fetch_with_retry

MIN_SAMPLE_SHORT_EDGE = 420
MAX_FALLBACK_ORIGINAL_BYTES = 28 * 1024 * 1024

_PIXIV_PAGE_RE = re.compile(r"/(\d{4,12})_p(\d+)(?:_[a-zA-Z0-9]+)?\.[a-zA-Z0-9]+$")
_TWITTER_STATUS_RE = re.compile(r"^/([A-Za-z0-9_]{1,32})/status/(\d+)")


def _build_danbooru_sources(base_url: str, post: dict[str, Any]) -> list[str]:
    """Extract source links using Danbooru's own schema (`pixiv_id` + `source`)."""
    post_id = post["id"]
    post_url = f"{base_url}/posts/{post_id}"
    sources: list[str] = []

    raw_source = post.get("source")
    raw_str = (
        raw_source.strip().split()[0]
        if isinstance(raw_source, str) and raw_source.strip()
        else ""
    )

    # Danbooru natively parses `pixiv_id` on the server when the post comes from Pixiv.
    pixiv_id = post.get("pixiv_id")
    if isinstance(pixiv_id, int) and pixiv_id > 0:
        page_frag = ""
        if raw_str:
            m = _PIXIV_PAGE_RE.search(urlparse(raw_str).path)
            if m and int(m.group(2)) > 0:
                page_frag = f"#p{int(m.group(2))}"
        sources.append(f"https://www.pixiv.net/artworks/{pixiv_id}{page_frag}")
    elif raw_str:
        parsed = urlparse(raw_str)
        if parsed.scheme in ("http", "https") and parsed.netloc:
            host = parsed.netloc.lower().removeprefix("www.")
            m_pix = (
                _PIXIV_PAGE_RE.search(parsed.path)
                if host.endswith(("pximg.net", "pixiv.net"))
                else None
            )
            m_tw = (
                _TWITTER_STATUS_RE.match(parsed.path)
                if host
                in (
                    "twitter.com",
                    "mobile.twitter.com",
                    "x.com",
                    "fxtwitter.com",
                    "vxtwitter.com",
                )
                else None
            )
            if m_pix:
                p_num = int(m_pix.group(2))
                frag = f"#p{p_num}" if p_num > 0 else ""
                sources.append(f"https://www.pixiv.net/artworks/{m_pix.group(1)}{frag}")
            elif m_tw:
                sources.append(f"https://x.com/{m_tw.group(1)}/status/{m_tw.group(2)}")
            else:
                sources.append(raw_str)

    if post_url not in sources:
        sources.append(post_url)
    return sources


def _pick_danbooru_image_url(post: dict[str, Any]) -> Optional[tuple[str, str]]:
    """Choose the smallest uncropped image URL whose short edge is >= 420px."""
    orig_w = int(post.get("image_width") or 0)
    orig_h = int(post.get("image_height") or 0)
    file_size = int(post.get("file_size") or 0)

    # Check explicit media_asset.variants first (also covers Ugoira static WebP/JPG frames).
    variants = (post.get("media_asset") or {}).get("variants") or []
    uncropped_candidates: list[tuple[int, str, str]] = []
    for var in variants:
        vtype = var.get("type")
        if vtype not in ("720x720", "sample", "original"):
            continue
        url = var.get("url")
        ext = detect_backend_ext(url)
        if not url or ext is None:
            continue
        vw = int(var.get("width") or 0)
        vh = int(var.get("height") or 0)
        short_edge = min(vw, vh) if (vw > 0 and vh > 0) else 0
        if vtype == "original" and file_size > MAX_FALLBACK_ORIGINAL_BYTES:
            continue
        if short_edge >= MIN_SAMPLE_SHORT_EDGE or (
            orig_w > 0 and orig_h > 0 and short_edge >= min(orig_w, orig_h)
        ):
            uncropped_candidates.append((max(vw, vh) or 999999, url, ext))

    if uncropped_candidates:
        uncropped_candidates.sort(key=lambda x: x[0])
        _, chosen_url, chosen_ext = uncropped_candidates[0]
        return chosen_url, chosen_ext

    file_ext = (post.get("file_ext") or "").lower()
    if file_ext and f".{file_ext}" not in {
        ".jpg",
        ".jpeg",
        ".png",
        ".webp",
        ".gif",
        ".bmp",
    }:
        return None

    large_url = post.get("large_file_url")
    large_ext = detect_backend_ext(large_url)
    file_url = post.get("file_url")
    orig_ext = detect_backend_ext(file_url)

    if large_url and large_ext is not None:
        if orig_w > 850 and orig_h > 0:
            est_h = int(orig_h * (850.0 / orig_w))
            if (
                min(850, est_h) < MIN_SAMPLE_SHORT_EDGE
                and file_url
                and orig_ext is not None
                and file_size <= MAX_FALLBACK_ORIGINAL_BYTES
            ):
                return file_url, orig_ext
        return large_url, large_ext

    if file_url and orig_ext is not None and file_size <= MAX_FALLBACK_ORIGINAL_BYTES:
        return file_url, orig_ext
    return None


class DanbooruAdapter(PlatformAdapter):
    platform = "danbooru"
    display_name = "Danbooru"
    default_rpm = 30.0
    default_page_size = 100
    probe_url = "https://danbooru.donmai.us/posts.json?limit=1"

    def __init__(
        self,
        base_url: str = "https://danbooru.donmai.us",
        tags: str = "",
        username: Optional[str] = None,
        api_key: Optional[str] = None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.tags = tags.strip()
        self.username = username or os.environ.get("DANBOORU_USERNAME")
        self.api_key = api_key or os.environ.get("DANBOORU_API_KEY")
        self.probe_url = f"{self.base_url}/posts.json?limit=1"

    async def fetch_page(
        self,
        client: httpx.AsyncClient,
        limiter: PoliteRateLimiter,
        direction: CrawlDirection,
        cursor: Optional[str],
        page_size: int,
    ) -> PageBatch:
        limit = max(1, min(200, page_size))
        params: dict[str, Any] = {"limit": limit}
        if self.tags:
            params["tags"] = self.tags
        if self.username and self.api_key:
            params["login"] = self.username
            params["api_key"] = self.api_key

        if cursor is not None:
            clean_id = cursor.lstrip("ab")
            prefix = "a" if direction == "forward" else "b"
            params["page"] = f"{prefix}{clean_id}"

        resp = await fetch_with_retry(
            client,
            "GET",
            f"{self.base_url}/posts.json",
            limiter=limiter,
            params=params,
        )
        resp.raise_for_status()
        raw_posts = resp.json()
        if not isinstance(raw_posts, list) or not raw_posts:
            return PageBatch(items=[], next_cursor=cursor, has_more=False)

        items: list[DiscoveredImage] = []
        ids: list[int] = []
        for post in raw_posts:
            if not isinstance(post, dict):
                continue
            post_id = post.get("id")
            if not isinstance(post_id, int):
                continue
            ids.append(post_id)
            if post.get("is_banned"):
                continue

            picked = _pick_danbooru_image_url(post)
            if picked is None:
                continue
            img_url, ext = picked
            sources = _build_danbooru_sources(self.base_url, post)
            items.append(
                DiscoveredImage(
                    item_id=str(post_id),
                    image_url=img_url,
                    sources=sources,
                    ext=ext,
                    headers={"Referer": f"{self.base_url}/"},
                    raw_metadata=post,
                )
            )

        if not ids:
            return PageBatch(items=[], next_cursor=cursor, has_more=False)

        if direction == "forward":
            items.sort(key=lambda x: int(x.item_id))

        next_cursor = str(max(ids) if direction == "forward" else min(ids))
        return PageBatch(
            items=items,
            next_cursor=next_cursor,
            has_more=len(raw_posts) >= limit,
            seed_forward_cursor=str(max(ids)) if cursor is None else None,
            seed_backward_cursor=str(min(ids)) if cursor is None else None,
        )
