"""Offline unit tests for DanbooruAdapter."""

from __future__ import annotations

import unittest

import httpx
from truehero_crawler.http import PoliteRateLimiter

from crawler_danbooru.adapter import DanbooruAdapter


class DanbooruAdapterTests(unittest.IsolatedAsyncioTestCase):
    async def test_keyset_pagination_variant_selection_and_panorama_fallback(self):
        seen_params = []

        def handler(request: httpx.Request) -> httpx.Response:
            seen_params.append(dict(request.url.params))
            return httpx.Response(
                200,
                json=[
                    {
                        # Normal illustration -> uses Danbooru native `pixiv_id` + 850px sample
                        "id": 8500100,
                        "pixiv_id": 11223344,
                        "file_ext": "png",
                        "file_size": 12_000_000,
                        "image_width": 2400,
                        "image_height": 3200,
                        "large_file_url": "https://cdn.donmai.us/sample/85/00/sample-1.jpg",
                        "file_url": "https://cdn.donmai.us/original/85/00/orig-1.png",
                        "source": "https://i.pximg.net/img-original/img/2026/01/01/00/00/00/11223344_p0.png",
                    },
                    {
                        # Ultra-wide panorama (4000x500 -> 850x106 sample too thin!) -> falls back to file_url
                        "id": 8500099,
                        "file_ext": "jpg",
                        "file_size": 950_000,
                        "image_width": 4000,
                        "image_height": 500,
                        "large_file_url": "https://cdn.donmai.us/sample/85/00/sample-2.jpg",
                        "file_url": "https://cdn.donmai.us/original/85/00/orig-2.jpg",
                        "source": "https://twitter.com/artist_x/status/1900112233",
                    },
                    {
                        # Video post -> skipped
                        "id": 8500098,
                        "file_ext": "mp4",
                        "file_url": "https://cdn.donmai.us/original/85/00/vid.mp4",
                    },
                ],
            )

        adapter = DanbooruAdapter()
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            first = await adapter.fetch_page(
                client, PoliteRateLimiter(6000), "backward", None, 3
            )
            self.assertNotIn("page", seen_params[0])
            self.assertEqual(first.seed_forward_cursor, "8500100")
            self.assertEqual(first.seed_backward_cursor, "8500098")
            self.assertEqual(first.next_cursor, "8500098")
            self.assertEqual(len(first.items), 2)

            self.assertEqual(
                first.items[0].image_url,
                "https://cdn.donmai.us/sample/85/00/sample-1.jpg",
            )
            self.assertEqual(
                first.items[0].sources,
                [
                    "https://www.pixiv.net/artworks/11223344",
                    "https://danbooru.donmai.us/posts/8500100",
                ],
            )
            self.assertEqual(first.items[0].raw_metadata["pixiv_id"], 11223344)
            self.assertEqual(
                first.items[0].build_metadata("danbooru")["crawlers"]["danbooru"][
                    "8500100"
                ]["file_size"],
                12_000_000,
            )
            # Panorama fell back to uncropped original to preserve short-edge resolution
            self.assertEqual(
                first.items[1].image_url,
                "https://cdn.donmai.us/original/85/00/orig-2.jpg",
            )
            self.assertEqual(
                first.items[1].sources,
                [
                    "https://x.com/artist_x/status/1900112233",
                    "https://danbooru.donmai.us/posts/8500099",
                ],
            )

            await adapter.fetch_page(
                client, PoliteRateLimiter(6000), "forward", "8500100", 3
            )
            self.assertEqual(seen_params[1]["page"], "a8500100")

            await adapter.fetch_page(
                client, PoliteRateLimiter(6000), "backward", "8500098", 3
            )
            self.assertEqual(seen_params[2]["page"], "b8500098")
