#!/usr/bin/env python3
"""Pre-render the English version of the dynamic sections into index.html.

Why: the site content lives in data/*.json and is injected by assets/js/app.js.
Crawlers, link scrapers and AI agents that do not run JavaScript would otherwise
see empty sections. This script writes the same markup that app.js produces (EN)
between the `<!-- prerender:NAME -->` ... `<!-- /prerender:NAME -->` markers in
index.html. At runtime app.js replaces it, so users always get the live version.

Usage (from the repository root, after editing data/*.json or the carousel list
in assets/js/app.js):

    python3 scripts/prerender.py

Requires only Python 3. The script is idempotent.
"""
import html
import json
import re
import sys
from datetime import date
from pathlib import Path
from urllib.parse import urlencode

ROOT = Path(__file__).resolve().parent.parent
INDEX = ROOT / "index.html"
APP_JS = ROOT / "assets/js/app.js"
SITE = ROOT / "data/site.json"
CONCERTS = ROOT / "data/concerts.json"

LANG = "en"
MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sept", "Oct", "Nov", "Dec"]
KIND = {"album": "Album", "single": "Single", "featured": "Featured"}


def esc(value):
    return html.escape(str(value), quote=True)


def t(site, key):
    return site["i18n"][LANG].get(key) or site["i18n"]["en"].get(key) or key


def release_kind(kind):
    return KIND.get(kind, kind)


def featured_tracks(site):
    out = []
    for tr in (r for r in site["releases"] if r.get("highlight")):
        album = f'<span class="track-album">{esc(tr["album"])}</span>' if tr.get("album") else ""
        meta = " · ".join(x for x in [release_kind(tr["kind"]), tr.get("year")] if x)
        url = tr.get("spotifyUrl") or site["links"]["spotify"]
        out.append(
            f'<article class="track"><img src="{esc(tr["artwork"])}" alt="{esc(tr["title"])} artwork" loading="lazy">'
            f'<div><h4>{esc(tr["title"])}</h4>{album}<span>{esc(meta)}</span></div>'
            f'<a href="{esc(url)}" target="_blank" rel="noopener">Listen</a></article>'
        )
    return "\n".join(out)


def release_cards(site, kind):
    out = []
    for rel in (r for r in site["releases"] if r["kind"] == kind):
        url = rel.get("spotifyUrl") or site["links"]["spotify"]
        year = f' · {rel["year"]}' if rel.get("year") else ""
        out.append(
            f'<a class="release-card reveal" href="{esc(url)}" target="_blank" rel="noopener" '
            f'aria-label="{esc(t(site, "openSpotify"))}: {esc(rel["title"])}">'
            f'<img src="{esc(rel["artwork"])}" alt="{esc(rel["title"])} artwork" loading="lazy">'
            f'<h4>{esc(rel["title"])}</h4><p>{esc(release_kind(rel["kind"]))}{esc(year)}</p></a>'
        )
    return "\n".join(out)


def videos(site):
    out = []
    for v in site["videos"]:
        thumb = f'https://img.youtube.com/vi/{v["youtubeId"]}/hqdefault.jpg'
        out.append(
            f'<article class="video-card reveal"><div class="video-frame">'
            f'<button type="button" class="video-load" style="--thumb:url(\'{esc(thumb)}\')" '
            f'data-youtube="{esc(v["youtubeId"])}" aria-label="Load {esc(v["title"])} video">▶ {esc(v["title"])}</button></div>'
            f'<div class="video-meta"><h3>{esc(v["title"])}</h3><p>{esc(v["type"][LANG])}</p></div></article>'
        )
    out.append(
        '<article class="video-card video-channel-card reveal"><div class="video-frame video-channel-frame">'
        '<div class="video-channel-content">'
        f'<p class="section-kicker">{esc(t(site, "videoChannelKicker"))}</p>'
        f'<h3>{esc(t(site, "videoChannelTitle"))}</h3>'
        f'<p>{esc(t(site, "videoChannelText"))}</p>'
        f'<a class="btn" href="https://www.youtube.com/c/redlightskyscraper" target="_blank" rel="noopener">{esc(t(site, "videoChannelButton"))}</a>'
        '</div></div>'
        f'<div class="video-meta"><h3>YouTube</h3><p>{esc(t(site, "videoChannelKicker"))}</p></div></article>'
    )
    return "\n".join(out)


def format_date(iso):
    y, m, d = (int(x) for x in iso.split("-"))
    return f"{d:02d} {MONTHS[m - 1]} {y}"


def concert_rows(site, concerts):
    base = site["links"]["photoFormEn"]
    out = []
    for c in sorted(concerts, key=lambda c: c["date"], reverse=True):
        query = urlencode({"date": c.get("date", ""), "city": c.get("city", ""),
                           "event": c.get("venue", ""), "region": c.get("region", "")})
        out.append(
            f'<tr><td>{esc(format_date(c["date"]))}</td><td>{esc(c["venue"])}</td><td>{esc(c["city"])}</td>'
            f'<td>{esc(c["region"])}</td><td><a class="archive-action" href="{esc(base + "?" + query)}" '
            f'target="_blank" rel="noopener">{esc(t(site, "sharePhotos"))}</a></td></tr>'
        )
    return "\n".join(out)


def parse_carousel():
    """Read the image list, per-photo metadata and portrait set from app.js (single source of truth)."""
    js = APP_JS.read_text(encoding="utf-8")
    images = re.findall(r'"(assets/images/[^"]+)"', re.search(r"const liveCarouselImages = \[(.*?)\];", js, re.S).group(1))
    meta = {}
    block = re.search(r"const livePhotoMeta = \{(.*?)\n\};", js, re.S).group(1)
    for m in re.finditer(r'"([^"]+)":\s*\{\s*year:\s*"([^"]*)",\s*event:\s*"([^"]*)",\s*place:\s*"([^"]*)"', block):
        meta[m.group(1)] = {"year": m.group(2), "event": m.group(3), "place": m.group(4)}
    portrait = set(re.findall(r'"([^"]+)"', re.search(r"const portraitLivePhotoStems = new Set\(\[(.*?)\]\);", js, re.S).group(1)))
    return images, meta, portrait


def stem(path):
    name = path.split("/")[-1]
    for _ in range(2):
        name = re.sub(r"\.(jpg|jpeg|png|webp)$", "", name, flags=re.I)
    return name


def carousel(images, meta, portrait):
    slides, dots = [], []
    for i, src in enumerate(images):
        s = stem(src)
        if s not in meta:
            sys.exit(f"prerender: missing livePhotoMeta entry for '{s}' in app.js")
        m = meta[s]
        cls = "live-carousel-slide" + (" is-portrait" if s in portrait else "") + (" active" if i == 0 else "")
        place_year = " · ".join(x for x in [m["place"], m["year"]] if x)
        slides.append(
            f'<figure class="{cls}" aria-hidden="{"false" if i == 0 else "true"}">'
            f'<img src="{esc(src)}" alt="{esc(m["event"])} live performance, {esc(m["place"])}, {esc(m["year"])}" '
            f'loading="{"eager" if i == 0 else "lazy"}">'
            f'<figcaption class="live-carousel-overlay"><strong>{esc(m["event"])}</strong><span>{esc(place_year)}</span></figcaption></figure>'
        )
        dots.append(f'<button class="live-carousel-dot{" active" if i == 0 else ""}" type="button" aria-label="Show live photo {i + 1}"></button>')
    return "\n".join(slides), "\n".join(dots)


def inject(doc, name, content):
    pattern = re.compile(rf"(<!-- prerender:{re.escape(name)} -->)(.*?)(<!-- /prerender:{re.escape(name)} -->)", re.S)
    if not pattern.search(doc):
        sys.exit(f"prerender: marker '{name}' not found in index.html")
    return pattern.sub(lambda m: f"{m.group(1)}\n{content}\n{m.group(3)}", doc, count=1)


def main():
    site = json.loads(SITE.read_text(encoding="utf-8"))
    concerts = json.loads(CONCERTS.read_text(encoding="utf-8"))
    images, meta, portrait = parse_carousel()
    slides, dots = carousel(images, meta, portrait)

    doc = INDEX.read_text(encoding="utf-8")
    sections = {
        "featured-tracks": featured_tracks(site),
        "album-grid": release_cards(site, "album"),
        "singles-grid": release_cards(site, "single"),
        "video-grid": videos(site),
        "live-carousel-track": slides,
        "live-carousel-dots": dots,
        "concert-table": concert_rows(site, concerts),
    }
    for name, content in sections.items():
        doc = inject(doc, name, content)
    INDEX.write_text(doc, encoding="utf-8")
    print(f"prerender: OK ({len(site['releases'])} releases, {len(site['videos'])} videos, "
          f"{len(concerts)} concerts, {len(images)} carousel photos) — {date.today().isoformat()}")


if __name__ == "__main__":
    main()
