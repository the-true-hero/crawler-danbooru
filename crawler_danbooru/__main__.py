"""CLI entrypoint for crawler-danbooru."""

from __future__ import annotations

import argparse
import os
from typing import Optional

from truehero_crawler import run_cli

from crawler_danbooru.adapter import DanbooruAdapter


def _add_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--base-url",
        default=os.environ.get("DANBOORU_BASE_URL", "https://danbooru.donmai.us"),
        help="Danbooru base URL (default: https://danbooru.donmai.us)",
    )
    parser.add_argument(
        "--tags",
        default=os.environ.get("DANBOORU_TAGS", ""),
        help="Optional Danbooru tag filter (max 2 tags without an account)",
    )


def main(argv: Optional[list[str]] = None) -> int:
    return run_cli(
        lambda args: DanbooruAdapter(
            base_url=getattr(args, "base_url", "https://danbooru.donmai.us"),
            tags=getattr(args, "tags", ""),
        ),
        prog="crawler-danbooru",
        default_adapter=DanbooruAdapter(),
        extra_args_fn=_add_args,
        argv=argv,
    )


if __name__ == "__main__":
    raise SystemExit(main())
