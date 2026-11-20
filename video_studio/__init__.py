"""TaxClean ZA Fast Incremental Video Studio.

Hardware-accelerated (AMD h264_amf + lossless concat) and content-addressed
scene-cached video production suite for YouTube intros and tutorials.
"""

from pathlib import Path

STUDIO_DIR = Path(__file__).resolve().parent
ROOT_DIR = STUDIO_DIR.parent
CACHE_DIR = STUDIO_DIR / ".cache"
OUTPUT_DIR = ROOT_DIR / "youtube_videos"
ASSETS_DIR = ROOT_DIR / "store_assets"
WEBSITE_DIR = ROOT_DIR / "website"
