"""CLI entry point for TaxClean fast incremental video studio."""

from __future__ import annotations

import argparse
import shutil
import time

from . import CACHE_DIR, OUTPUT_DIR
from .capture_site_ui import capture_all_site_screenshots
from .catalog import VIDEOS
from .engine import has_h264_amf, render_video


def main() -> None:
    parser = argparse.ArgumentParser(description="TaxClean Fast Incremental Video Studio")
    parser.add_argument("--preset", choices=["draft", "master"], default="master", help="draft=720p fast review, master=1080p YouTube HD")
    parser.add_argument("--video", type=str, default=None, help="Render a single video by id (e.g. intro_01_channel_trailer)")
    parser.add_argument("--all", action="store_true", help="Render all videos in catalog")
    parser.add_argument("--force", action="store_true", help="Ignore scene cache and force full re-render")
    parser.add_argument("--refresh-shots", action="store_true", help="Re-capture website UI screenshots via Playwright")
    parser.add_argument("--clean-cache", action="store_true", help="Delete cached scenes/mixes before rendering")
    parser.add_argument("--list", action="store_true", help="List available video IDs and exit")
    args = parser.parse_args()

    if args.list:
        for v in VIDEOS:
            print(f"{v['id']:42s} [{v['category']}] {v['youtube']['title']}")
        return

    if args.clean_cache:
        # keep tts/ (edge-tts is network-flaky and slow) and site_shots/; drop rendered scenes + audio mixes
        for sub in ("scenes", "mix"):
            d = CACHE_DIR / sub
            if d.exists():
                shutil.rmtree(d)
        print("Cleared video_studio/.cache/scenes and /mix (kept tts + site_shots)")

    print(f"Hardware Encoder: {'AMD Radeon h264_amf (GPU)' if has_h264_amf() else 'libx264 (CPU)'}")
    capture_all_site_screenshots(force=args.refresh_shots)

    targets = VIDEOS if (args.all or not args.video) else [v for v in VIDEOS if v["id"] == args.video]
    if not targets:
        raise SystemExit(f"Unknown video id: {args.video}. Run with --list to see IDs.")

    t_all = time.perf_counter()
    results = []
    for v in targets:
        print(f"\n=== Rendering {v['id']} ({args.preset}) ===")
        res = render_video(v, preset_name=args.preset, force=args.force)
        results.append(res)
        print(
            f"  DONE: {res['mp4'].name} | {res['duration_s']:.1f}s video | "
            f"cache hits={res['cache_hits']}, rendered={res['rendered_scenes']} | "
            f"elapsed={res['elapsed_s']:.2f}s"
        )

    print(f"\nAll {len(results)} video(s) complete in {time.perf_counter() - t_all:.2f}s -> {OUTPUT_DIR}")


if __name__ == "__main__":
    main()
