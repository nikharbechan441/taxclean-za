import datetime
import glob
import os
import xml.sax.saxutils as xmlutils

SITE_ROOT = "https://taxcleanza.com"
WEBSITE_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "website")
OUT_PATH = os.path.join(WEBSITE_DIR, "sitemap.xml")

EXCLUDED_BASENAMES = {"404.html", "utility-demo.html", "previews.html", "guides.html"}

PRIORITY_SLUGS = [
    "",
    "fnb-pdf-to-excel.html",
    "capitec-pdf-to-excel.html",
    "standard-bank-pdf-to-csv.html",
    "absa-pdf-to-excel.html",
    "nedbank-pdf-to-pastel.html",
    "investec-pdf-to-excel.html",
    "discovery-bank-pdf-to-excel.html",
    "tymebank-pdf-to-excel.html",
    "bidvest-bank-pdf-to-excel.html",
    "sasfin-bank-pdf-to-excel.html",
    "sars-vat201-excel-calculator.html",
    "popia-sec21-operator-addendum.html",
    "irs-pub-4557-wisp-security-sheet.html",
]


def file_lastmod(path: str) -> str:
    ts = os.path.getmtime(path)
    return datetime.datetime.fromtimestamp(ts, datetime.timezone.utc).strftime("%Y-%m-%d")


def build_entries():
    entries = []
    seen = set()

    def add_file(rel_path: str, loc: str):
        if loc in seen:
            return
        seen.add(loc)
        full = os.path.join(WEBSITE_DIR, rel_path)
        if os.path.exists(full):
            entries.append((loc, file_lastmod(full)))

    for slug in PRIORITY_SLUGS:
        rel = "index.html" if slug == "" else slug
        loc = f"{SITE_ROOT}/" if slug == "" else f"{SITE_ROOT}/{slug}"
        add_file(rel, loc)

    for p in sorted(glob.glob(os.path.join(WEBSITE_DIR, "*.html"))):
        bn = os.path.basename(p)
        if bn in EXCLUDED_BASENAMES or bn == "index.html":
            continue
        add_file(bn, f"{SITE_ROOT}/{bn}")

    guides_index = os.path.join(WEBSITE_DIR, "guides", "index.html")
    if os.path.exists(guides_index):
        add_file(os.path.join("guides", "index.html"), f"{SITE_ROOT}/guides/")

    for p in sorted(glob.glob(os.path.join(WEBSITE_DIR, "guides", "*.html"))):
        bn = os.path.basename(p)
        if bn == "index.html":
            continue
        add_file(os.path.join("guides", bn), f"{SITE_ROOT}/guides/{bn}")

    return entries


def main():
    entries = build_entries()
    lines = [
        "<?xml version='1.0' encoding='UTF-8'?>",
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">',
    ]
    for loc, lastmod in entries:
        lines.append("  <url>")
        lines.append(f"    <loc>{xmlutils.escape(loc)}</loc>")
        lines.append(f"    <lastmod>{lastmod}</lastmod>")
        lines.append("  </url>")
    lines.append("</urlset>")
    with open(OUT_PATH, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines) + "\n")
    print(f"Generated {OUT_PATH} with {len(entries)} canonical URLs (no <priority>/<changefreq>).")


if __name__ == "__main__":
    main()
