# -*- coding: utf-8 -*-
"""cases_stamp.py - writes the cases gallery of the site from site/data/portfolio_cases.json.

One renderer, three callers: publish.py (stamps site/index.html before every push), the QA workflow (stamps copies with
fixtures) and the unit tests.

  python .github/qa/cases_stamp.py --site site                       # stamp in place
  python .github/qa/cases_stamp.py --site /tmp/s --cases fix.json    # stamp a copy with another cases file

Nothing about a case is typed in the HTML. A case is shown when `published` is true. It becomes a player when before_video,
after_video and poster are all filled; until then the card shows a typographic poster with the status label, never a video,
never a blurred placeholder. A published case with third_party_source true and no credit is an error: the publish step refuses it.
"""
from __future__ import annotations

import argparse
import html
import json
import re
import sys
from pathlib import Path

START, END = "<!-- stamp:cases:start -->", "<!-- stamp:cases:end -->"
MEDIA = ("after_video", "poster")          # before_video is optional: without it the card is a single-video player
SIZES = "(min-width: 900px) 360px, (min-width: 600px) 340px, 88vw"
DEFAULT_UI = {
    "play": "Play before and after",
    "play_solo": "Play the film",
    "pending": "In production",
    "raw_audio_label": "Raw mic",
    "studio_audio_label": "Studio −14 LUFS",
}


def esc(s) -> str:
    return html.escape(str(s if s is not None else ""), quote=True)


def has_media(c: dict) -> bool:
    return all(str(c.get(k) or "").strip() for k in MEDIA) and float(c.get("duration_s") or 0) > 0


def published(d: dict) -> list[dict]:
    live = [c for c in d.get("cases", []) if c.get("published") and str(c.get("title") or "").strip()]
    return sorted(live, key=lambda c: (c.get("order", 0), c.get("id", "")))


def check(d: dict) -> list[str]:
    """Problems that must stop a publish. Unpublished cases are never checked."""
    errs, seen = [], set()
    for c in d.get("cases", []):
        if not c.get("published"):
            continue
        cid = c.get("id") or "(no id)"
        if not str(c.get("title") or "").strip():
            errs.append(f"case {cid}: published but 'title' is empty")
        if not str(c.get("summary") or "").strip():
            errs.append(f"case {cid}: published but 'summary' is empty")
        filled = [k for k in MEDIA if str(c.get(k) or "").strip()]
        if filled and len(filled) < len(MEDIA):
            errs.append(f"case {cid}: media half filled ({', '.join(filled)} set, the rest empty)")
        if filled and not float(c.get("duration_s") or 0) > 0:
            errs.append(f"case {cid}: video set but duration_s is not set")
        if c.get("third_party_source") and not str(c.get("credit") or "").strip():
            errs.append(f"case {cid}: third-party source without credit")
        if cid in seen:
            errs.append(f"case {cid}: duplicated id")
        seen.add(cid)
    return errs


def media_refs(d: dict) -> list[str]:
    """Every file a published case points at, relative to site/."""
    out = []
    for c in published(d):
        if not has_media(c):
            continue
        out += [c["after_video"]] + ([c["before_video"]] if str(c.get("before_video") or "").strip() else [])
        for w in c.get("poster_widths") or []:
            out += [f"{c['poster']}-{w}.{e}" for e in ("avif", "webp", "jpg")]
    return out


def _picture(c: dict, alt: str) -> str:
    base, ws = c["poster"], [int(w) for w in c.get("poster_widths") or []]
    if not ws:
        return f'<img class="case__img" src="{esc(base)}" width="720" height="1280" loading="lazy" decoding="async" alt="{esc(alt)}">'
    mid = ws[min(1, len(ws) - 1)]
    ss = lambda ext: ", ".join(f"{base}-{w}.{ext} {w}w" for w in ws)  # noqa: E731
    return (f'<picture><source type="image/avif" srcset="{esc(ss("avif"))}" sizes="{SIZES}">'
            f'<source type="image/webp" srcset="{esc(ss("webp"))}" sizes="{SIZES}">'
            f'<img class="case__img" src="{esc(f"{base}-{mid}.jpg")}" srcset="{esc(ss("jpg"))}" sizes="{SIZES}" width="720" height="1280" '
            f'loading="lazy" decoding="async" alt="{esc(alt)}"></picture>')


def card(c: dict, n: int, ui: dict) -> str:
    num = f"{n:02d}"
    title, line = esc(c["title"]), esc(c["summary"])
    pending = str(c.get("status_label") or ui.get("pending") or DEFAULT_UI["pending"])
    if has_media(c):
        solo = not str(c.get("before_video") or "").strip()
        label = ui.get("play_solo", DEFAULT_UI["play_solo"]) if solo else ui.get("play", DEFAULT_UI["play"])
        alt = f"Poster frame of {c['title']}: the studio master, with a " + ("video player." if solo else "before and after player.")
        stage = (f'<div class="case__stage" data-case-stage>{_picture(c, alt)}'
                 f'<button type="button" class="case__play" data-case-play aria-label="{esc(label)}: {title}">'
                 f'<svg width="16" height="16" aria-hidden="true"><use href="#i-play"/></svg>'
                 f'<span>{esc(label)}</span></button></div>')
        attrs = (f' data-has-video{"" if solo else " data-before=" + chr(34) + esc(c["before_video"]) + chr(34)} data-after="{esc(c["after_video"])}" data-poster="{esc(c["poster"])}"'
                 f' data-raw-label="{esc(c.get("raw_audio_label") or ui.get("raw_audio_label") or DEFAULT_UI["raw_audio_label"])}"'
                 f' data-studio-label="{esc(c.get("studio_audio_label") or ui.get("studio_audio_label") or DEFAULT_UI["studio_audio_label"])}"')
    else:
        stage = (f'<div class="case__stage case__stage--type" data-case-stage><span class="case__big" aria-hidden="true">{num}</span>'
                 f'<div class="case__foot"><h3 class="case__title">{title}</h3><p class="case__line">{line}</p><span class="case__tag">{esc(pending)}</span></div></div>')
        attrs = " data-pending"
    no = "" if "data-pending" in attrs else f'<p class="case__no num">{num}</p>'
    credit = f'<p class="credit case__credit">{esc(c["credit"])}</p>' if str(c.get("credit") or "").strip() and has_media(c) else ""
    open_li = f'    <li class="case" data-reveal data-case="{esc(c["id"])}"{attrs}>'
    if "data-pending" in attrs:
        return open_li + "\n      " + stage + "\n    </li>"
    meta = f'<div class="case__meta">{no}<h3 class="case__title">{title}</h3><p class="case__line">{line}</p>{credit}</div>'
    return open_li + "\n      " + stage + "\n      " + meta + "\n    </li>"


def render(d: dict) -> str:
    ui = {**DEFAULT_UI, **(d.get("ui") or {})}
    items = [card(c, i + 1, ui) for i, c in enumerate(published(d))]
    return '  <ol class="cases" data-cases>\n' + "\n".join(items) + "\n  </ol>"


def stamp(t: str, d: dict) -> str:
    """Gallery list, section title, nav label and the credit lines tied to a case id."""
    if START in t and END in t:
        i, j = t.index(START) + len(START), t.index(END)
        t = t[:i] + "\n" + render(d) + "\n  " + t[j:]
    sec = d.get("section") or {}
    if sec.get("title"):
        t = re.sub(r'(<h2 class="title title--wide" id="cases-title"[^>]*>)[^<]*(</h2>)', lambda m: m.group(1) + esc(sec["title"]) + m.group(2), t)
    if sec.get("nav_label"):
        t = re.sub(r'(<a href="#cases" data-nav-cases>)[^<]*(</a>)', lambda m: m.group(1) + esc(sec["nav_label"]) + m.group(2), t)
    for c in d.get("cases", []):
        cr = str(c.get("credit") or "").strip()
        t = re.sub(rf'(<p class="credit" data-case-credit="{re.escape(str(c.get("id")))}"[^>]*>)[^<]*(</p>)', lambda m: m.group(1) + esc(cr) + m.group(2), t)
    return t


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--site", required=True)
    ap.add_argument("--cases")
    a = ap.parse_args(argv)
    site = Path(a.site)
    d = json.loads(Path(a.cases or site / "data" / "portfolio_cases.json").read_text(encoding="utf-8"))
    errs = check(d)
    if errs:
        print("\n".join(errs))
        return 2
    idx = site / "index.html"
    idx.write_text(stamp(idx.read_text(encoding="utf-8"), d), encoding="utf-8", newline="\n")
    print(f"stamped {len(published(d))} case(s), {sum(1 for c in published(d) if has_media(c))} with video")
    return 0


if __name__ == "__main__":
    sys.exit(main())
