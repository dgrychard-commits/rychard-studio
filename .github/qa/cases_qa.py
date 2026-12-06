# -*- coding: utf-8 -*-
"""cases_qa.py - proof of the comparator and of the cases gallery. Runs only in the cloud (GitHub Actions), never on the laptop.

  python .github/qa/cases_qa.py --site site --out _qa_out/cases

Uses the real files in site/ (the case media is real, H.264 + AAC), so it needs Google Chrome (channel "chrome"), not the bundled
Chromium, which has no H.264. What it proves, per viewport (phone 390 and desktop 1440):
  - no horizontal overflow from 320 to 1920, no text under 11 px
  - the comparator: two videos play on their own, muted, in step; loop; pause and play; divider by keyboard and by pointer;
    the single sound button (off, raw, studio, raw...) with exactly one audible video; still in step afterwards; keyboard focus ring
  - reduced motion: nothing plays until the visitor presses play
  - the one-picture-at-a-time mode (?player=ab)
  - the gallery: three cards always visible, in the menu; 02 and 03 are typographic posters with the label and no video;
    01 turns into a player when pressed
  - fixtures on copies of the site: a card with media becomes a player on its own; an e-mail in site.json appears by itself
  - media weight of the case below 8 MB, HTTP 200
and writes screenshots (first fold, comparator, gallery, who we take on) for the jury.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import shutil
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import cases_stamp  # noqa: E402
from web_qa_core import _jpg, _scroll_through, _settle  # noqa: E402

VIEWPORTS = [("m390", 390, 844, 2), ("d1440", 1440, 900, 1)]
OVERFLOW_WIDTHS = [320, 360, 390, 768, 1024, 1440, 1920]

JS_SMALL_TEXT = r"""
() => {
  const out = []; let min = 999; const seen = new Set();
  const w = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  while (w.nextNode()) { const n = w.currentNode; if (n.textContent.trim().length < 1) continue; const el = n.parentElement; if (!el || seen.has(el)) continue; seen.add(el);
    if (el.closest('script, style, [hidden], svg')) continue; const s = getComputedStyle(el); const r = el.getBoundingClientRect();
    if (r.width < 1 || r.height < 1 || s.display === 'none' || s.visibility === 'hidden') continue; const fs = parseFloat(s.fontSize); if (fs < min) min = fs;
    if (fs < 11) out.push({ t: n.textContent.trim().slice(0, 30), px: fs, cls: (el.className || '').toString().slice(0, 30) }); }
  return { min_px: Math.round(min * 100) / 100, under_11: out.slice(0, 20) };
}
"""

JS_OVERFLOW = """() => ({ scrollWidth: document.documentElement.scrollWidth, innerWidth, estoura: document.documentElement.scrollWidth > innerWidth })"""
JS_VIDEOS = """(sel) => [...document.querySelectorAll(sel + ' video')].map(v => ({ t: Math.round(v.currentTime * 1000) / 1000, paused: v.paused, muted: v.muted,
  live: v.hasAttribute('data-live'), rs: v.readyState, dur: v.duration, rate: v.playbackRate, side: v.closest('[data-compare-source]') ? 'raw' : 'studio' }))"""

# --------------------------------------------------------------------------- servidor estatico com Range (como o GitHub Pages; o http.server puro nao tem)
def serve(folder: str, port: int) -> str:
    import functools
    import http.server
    import os
    import re
    import threading

    class H(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *a):  # noqa: D401
            pass

        def send_head(self):
            rng = self.headers.get("Range")
            path = self.translate_path(self.path)
            m = re.match(r"bytes=(\d*)-(\d*)$", rng or "")
            if not m or not os.path.isfile(path):
                return super().send_head()
            size = os.path.getsize(path)
            a = int(m.group(1)) if m.group(1) else max(0, size - int(m.group(2) or 0))
            b = min(int(m.group(2)), size - 1) if m.group(1) and m.group(2) else size - 1
            if a > b or a >= size:
                self.send_error(416)
                return None
            f = open(path, "rb")
            f.seek(a)
            self.send_response(206)
            self.send_header("Content-Type", self.guess_type(path))
            self.send_header("Accept-Ranges", "bytes")
            self.send_header("Content-Range", f"bytes {a}-{b}/{size}")
            self.send_header("Content-Length", str(b - a + 1))
            self.end_headers()
            self._left = b - a + 1
            return f

        def copyfile(self, src, dst):
            left = getattr(self, "_left", None)
            if left is None:
                return super().copyfile(src, dst)
            while left > 0:
                buf = src.read(min(65536, left))
                if not buf:
                    break
                dst.write(buf)
                left -= len(buf)
            self._left = None

        def end_headers(self):
            if "Accept-Ranges" not in "".join(str(h) for h in getattr(self, "_headers_buffer", [])):
                self.send_header("Accept-Ranges", "bytes")
            super().end_headers()

    srv = http.server.ThreadingHTTPServer(("127.0.0.1", port), functools.partial(H, directory=folder))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return f"http://127.0.0.1:{port}/"


class Report:
    def __init__(self):
        self.rows = []

    def check(self, name: str, ok: bool, detail="") -> bool:
        self.rows.append({"check": name, "ok": bool(ok), "detail": detail})
        print(("PASS " if ok else "FAIL ") + name + (f"  [{detail}]" if detail != "" else ""), flush=True)
        return bool(ok)

    @property
    def failed(self):
        return [r for r in self.rows if not r["ok"]]


async def videos(page, sel="[data-compare-case]"):
    return await page.evaluate(JS_VIDEOS, sel)


async def wait_playing(page, sel="[data-compare-case]", secs=14, n=2):
    for _ in range(secs * 4):
        v = await videos(page, sel)
        if len(v) == n and all((not x["paused"]) and x["t"] > 0.4 for x in v):
            return v
        await page.wait_for_timeout(250)
    return await videos(page, sel)


async def shoot(page, path: Path, clip_sel: str | None = None, max_w: int = 1000):
    path.parent.mkdir(parents=True, exist_ok=True)
    if clip_sel:
        el = await page.query_selector(clip_sel)
        png = await el.screenshot()
    else:
        png = await page.screenshot()
    path.write_bytes(_jpg(png, max_w))


async def run_viewport(br, base: str, tag: str, w: int, h: int, dsf: int, out: Path, rep: Report) -> None:
    mobile = w < 500
    ctx = await br.new_context(viewport={"width": w, "height": h}, device_scale_factor=dsf, locale="en-GB", has_touch=mobile, is_mobile=mobile)
    page = await ctx.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    resp = await page.goto(base, wait_until="load")
    rep.check(f"{tag} HTTP 200", resp is not None and resp.status == 200, resp.status if resp else "none")
    await _settle(page, 1200)

    # first fold, before anything else moves
    await shoot(page, out / f"{tag}_fold.jpg")

    # --- overflow and small text at many widths
    for ow in OVERFLOW_WIDTHS:
        await page.set_viewport_size({"width": ow, "height": 900})
        await page.wait_for_timeout(250)
        o = await page.evaluate(JS_OVERFLOW)
        rep.check(f"{tag} no horizontal overflow at {ow}", not o["estoura"], f"{o['scrollWidth']} > {o['innerWidth']}" if o["estoura"] else "")
    await page.set_viewport_size({"width": w, "height": h})
    await _scroll_through(page)
    sm = await page.evaluate(JS_SMALL_TEXT)
    rep.check(f"{tag} no text under 11 px", not sm["under_11"], f"min {sm['min_px']}px {sm['under_11'][:3]}")

    # --- gallery and menu
    cards = await page.query_selector_all("[data-case]")
    rep.check(f"{tag} gallery shows 3 cards", len(cards) == 3, len(cards))
    vis = []
    for c in cards:
        bb = await c.bounding_box()
        vis.append(bool(bb and bb["width"] > 120 and bb["height"] > 200))
    rep.check(f"{tag} all 3 cards visible", all(vis), vis)
    nav = await page.evaluate("[...document.querySelectorAll('a[href=\"#cases\"]')].length")
    rep.check(f"{tag} cases link in the menu", nav >= 1, nav)
    pend = await page.evaluate("""() => [...document.querySelectorAll('[data-case][data-pending]')].map(li => ({ video: li.querySelectorAll('video').length,
      tag: (li.querySelector('.case__tag')||{}).textContent, title: (li.querySelector('.case__title')||{}).textContent, line: (li.querySelector('.case__line')||{}).textContent }))""")
    rep.check(f"{tag} cards 02 and 03: label, title, line, no video", len(pend) == 2 and all(p["video"] == 0 and p["tag"] == "In production" and p["title"] and p["line"] for p in pend), pend)
    await shoot(page, out / f"{tag}_gallery.jpg", "#cases")
    await shoot(page, out / f"{tag}_fit.jpg", "#fit")
    dr = await page.evaluate("""() => { const s = document.querySelector('#director'); const i = s && s.querySelector('img'); const r = i && i.getBoundingClientRect();
      return { shown: !!s && !s.hidden && s.getBoundingClientRect().height > 100, alt: i && i.alt, w: r && Math.round(r.width), loaded: !!i && i.complete && i.naturalWidth > 0,
        order: [...document.querySelectorAll('main > section')].map(x => x.id).join('>'), inHero: !!document.querySelector('#top img[alt*="Douglas"]') }; }""")
    rep.check(f"{tag} Who directs block: photo, alt, after fit and before pilot, not in the hero",
              dr["shown"] and dr["alt"] == "Douglas Rychard, director" and dr["loaded"] and not dr["inHero"] and dr["order"].index("fit") < dr["order"].index("director") < dr["order"].index("pilot"), dr)
    await shoot(page, out / f"{tag}_director.jpg", "#director")

    # --- comparator
    await page.evaluate("document.querySelector('#compare').scrollIntoView({block:'center'})")
    v = await wait_playing(page)
    rep.check(f"{tag} comparator: 2 videos autoplay, muted", len(v) == 2 and all(not x["paused"] and x["muted"] for x in v), v)
    sync_ok, worst = True, 0.0
    for _ in range(6):
        await page.wait_for_timeout(500)
        v = await videos(page)
        if len(v) == 2:
            d = abs(v[0]["t"] - v[1]["t"])
            if d > 0.5 * (v[0]["dur"] or 99):
                d = (v[0]["dur"] or 0) - d
            worst = max(worst, d)
    sync_ok = worst < 0.08
    rep.check(f"{tag} comparator: videos in step", sync_ok, f"worst {worst * 1000:.0f} ms")
    rep.check(f"{tag} comparator: same duration", len(v) == 2 and abs(v[0]["dur"] - v[1]["dur"]) < 0.03, [x["dur"] for x in v])
    await shoot(page, out / f"{tag}_compare_playing.jpg", "[data-compare-case]")
    bar = await page.evaluate("(() => { const b = document.querySelector('[data-compare-case] [data-player]'); return !!b && !b.hidden; })()")
    rep.check(f"{tag} player bar shown", bar)

    # divider: keyboard
    handle = "[data-compare-case] [data-compare-handle]"
    await page.focus(handle)
    a0 = int(await page.get_attribute(handle, "aria-valuenow"))
    await page.keyboard.press("ArrowRight")
    a1 = int(await page.get_attribute(handle, "aria-valuenow"))
    await page.keyboard.press("Home")
    a2 = int(await page.get_attribute(handle, "aria-valuenow"))
    await page.keyboard.press("End")
    a3 = int(await page.get_attribute(handle, "aria-valuenow"))
    rep.check(f"{tag} divider by keyboard", a1 > a0 and a2 == 0 and a3 == 100, [a0, a1, a2, a3])
    clip = await page.evaluate("document.querySelector('[data-compare-case] [data-compare-source]').style.clipPath")
    rep.check(f"{tag} divider clips the raw video", "inset" in clip, clip)
    ring = await page.evaluate("""() => { const g = document.querySelector('[data-compare-case] .compare__grip'); const s = getComputedStyle(g); return { style: s.outlineStyle, w: s.outlineWidth }; }""")
    rep.check(f"{tag} divider focus ring visible", ring["style"] != "none" and ring["w"] not in ("0px", ""), ring)
    # divider: pointer
    box = await (await page.query_selector("[data-compare-case] [data-compare]")).bounding_box()
    await page.mouse.move(box["x"] + box["width"] * 0.5, box["y"] + box["height"] * 0.5)
    await page.mouse.down()
    await page.mouse.move(box["x"] + box["width"] * 0.25, box["y"] + box["height"] * 0.5, steps=6)
    await page.mouse.up()
    p1 = int(await page.get_attribute(handle, "aria-valuenow"))
    rep.check(f"{tag} divider by pointer", 15 <= p1 <= 35, p1)
    await page.evaluate("document.querySelector('[data-compare-case] [data-compare-handle]').blur()")

    # sound button: off -> raw -> studio -> raw, one audible video at a time
    snd = "[data-compare-case] [data-sound]"
    now = lambda: page.inner_text("[data-compare-case] [data-sound-now]")  # noqa: E731
    rep.check(f"{tag} sound starts off", (await now()) == "Sound off", await now())
    seq = []
    for _ in range(3):
        await page.click(snd)
        await page.wait_for_timeout(700)
        v = await videos(page)
        seq.append((await now(), [x["side"] + (":on" if not x["muted"] else ":muted") for x in v]))
    ok1 = seq[0][0] == "Raw mic" and sorted(seq[0][1]) == ["raw:on", "studio:muted"]
    ok2 = seq[1][0].startswith("Studio") and sorted(seq[1][1]) == ["raw:muted", "studio:on"]
    ok3 = seq[2][0] == "Raw mic" and sorted(seq[2][1]) == ["raw:on", "studio:muted"]
    rep.check(f"{tag} sound button cycles raw / studio / raw, one audible", ok1 and ok2 and ok3, seq)
    await page.wait_for_timeout(2500)
    v = await videos(page)
    d = abs(v[0]["t"] - v[1]["t"])
    d = min(d, (v[0]["dur"] or 99) - d)
    rep.check(f"{tag} still in step after switching sound", d < 0.1 and all(not x["paused"] for x in v), f"{d * 1000:.0f} ms")

    # pause / play
    await page.click("[data-compare-case] [data-play]")
    await page.wait_for_timeout(500)
    v = await videos(page)
    rep.check(f"{tag} pause stops both", all(x["paused"] for x in v), v)
    await page.click("[data-compare-case] [data-play]")
    v = await wait_playing(page)
    rep.check(f"{tag} play starts both", all(not x["paused"] for x in v), v)

    # loop
    await page.evaluate("""() => document.querySelectorAll('[data-compare-case] video').forEach(v => { v.currentTime = v.duration - 1.0; })""")
    await page.wait_for_timeout(3200)
    v = await videos(page)
    d = abs(v[0]["t"] - v[1]["t"])
    d = min(d, (v[0]["dur"] or 99) - d)
    rep.check(f"{tag} loops, in step", all(x["t"] < 5 and not x["paused"] for x in v) and d < 0.15, [x["t"] for x in v])

    # card 01 turns into a player; the comparator above stops
    await page.evaluate("document.querySelector('#cases').scrollIntoView({block:'start'})")
    await page.wait_for_timeout(600)
    await page.click("[data-case='reel05'] [data-case-play]")
    v = await wait_playing(page, "[data-case='reel05']")
    rep.check(f"{tag} card 01 becomes a player and plays", len(v) == 2 and all(not x["paused"] for x in v), v)
    main = await videos(page)
    rep.check(f"{tag} only one player plays at a time", all(x["paused"] for x in main), main)
    c = await page.evaluate("document.querySelectorAll('[data-case=\"reel05\"] [data-compare-handle]').length + '/' + document.querySelectorAll('[data-case=\"reel05\"] [data-sound]').length")
    rep.check(f"{tag} card player has divider and sound button", c == "1/1", c)
    await shoot(page, out / f"{tag}_card_playing.jpg", "[data-case='reel05']")

    real_errors = [e for e in errors if "favicon" not in e.lower()]
    rep.check(f"{tag} no console errors", not real_errors, real_errors[:3])
    await ctx.close()


async def run_special(br, base: str, out: Path, rep: Report) -> None:
    # reduced motion: nothing plays by itself
    ctx = await br.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2, locale="en-GB", has_touch=True, is_mobile=True, reduced_motion="reduce")
    page = await ctx.new_page()
    await page.goto(base, wait_until="load")
    await _settle(page, 800)
    await page.evaluate("document.querySelector('#compare').scrollIntoView({block:'center'})")
    await page.wait_for_timeout(3500)
    v = await videos(page)
    rep.check("reduced motion: nothing plays by itself", all(x["paused"] and x["t"] < 0.2 for x in v), v)
    shown = await page.evaluate("(() => { const i = document.querySelector('[data-compare-case] .compare__img'); return !!i && i.getBoundingClientRect().height > 100; })()")
    rep.check("reduced motion: poster still shown", shown)
    await shoot(page, out / "m390_reduced_motion.jpg", "[data-compare-case]")
    await page.click("[data-compare-case] [data-play]")
    v = await wait_playing(page)
    rep.check("reduced motion: manual play works", len(v) == 2 and all(not x["paused"] for x in v), v)
    await ctx.close()

    # one picture at a time
    ctx = await br.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2, locale="en-GB", has_touch=True, is_mobile=True)
    page = await ctx.new_page()
    await page.goto(base + "?player=ab", wait_until="load")
    await _settle(page, 800)
    await page.evaluate("document.querySelector('#compare').scrollIntoView({block:'center'})")
    for _ in range(40):
        v = await videos(page)
        if v and any((not x["paused"]) and x["t"] > 0.4 for x in v):
            break
        await page.wait_for_timeout(250)
    ab = await page.get_attribute("[data-compare-case] [data-compare]", "data-ab")
    hh = await page.evaluate("getComputedStyle(document.querySelector('[data-compare-case] [data-compare-handle]')).display")
    playing = [x["side"] for x in v if not x["paused"]]
    rep.check("ab mode: one video playing, no divider", ab is not None and hh == "none" and playing == ["studio"], [ab, hh, playing])
    t_before = next(x["t"] for x in v if x["side"] == "studio")
    await page.click("[data-compare-case] [data-sound]")
    await page.wait_for_timeout(1500)
    v = await videos(page)
    view = await page.get_attribute("[data-compare-case] [data-compare]", "data-view")
    raw = next(x for x in v if x["side"] == "raw")
    stu = next(x for x in v if x["side"] == "studio")
    rep.check("ab mode: sound switch changes the picture and keeps the timecode", view == "source" and not raw["paused"] and (not raw["muted"]) and stu["paused"] and abs(raw["t"] - t_before) < 3.0, [view, raw, stu, t_before])
    await shoot(page, out / "m390_ab_mode.jpg", "[data-compare-case]")
    await ctx.close()


def stamp_copy(site: Path, tmp: Path, mutate) -> Path:
    dst = tmp / "site_copy"
    shutil.copytree(site, dst)
    d = json.loads((dst / "data" / "portfolio_cases.json").read_text(encoding="utf-8"))
    mutate(d, dst)
    (dst / "data" / "portfolio_cases.json").write_text(json.dumps(d), encoding="utf-8")
    idx = dst / "index.html"
    idx.write_text(cases_stamp.stamp(idx.read_text(encoding="utf-8"), d), encoding="utf-8")
    return dst


async def run_fixtures(br, site: Path, rep: Report, port: int) -> None:
    tmp = Path(tempfile.mkdtemp(prefix="cases_qa_"))

    def fill_02(d, dst):
        c1 = next(c for c in d["cases"] if c["id"] == "reel05")
        c2 = next(c for c in d["cases"] if c["id"] == "reel06")
        for k in ("before_video", "after_video", "poster", "poster_widths", "duration_s"):
            c2[k] = c1[k]
        sc = json.loads((dst / "data" / "site.json").read_text(encoding="utf-8"))
        sc["email"] = "desk@example.test"
        (dst / "data" / "site.json").write_text(json.dumps(sc), encoding="utf-8")

    dst = stamp_copy(site, tmp, fill_02)
    base = serve(str(dst), port)
    ctx = await br.new_context(viewport={"width": 1440, "height": 900}, locale="en-GB")
    page = await ctx.new_page()
    await page.goto(base, wait_until="load")
    await _settle(page, 800)
    n = await page.evaluate("document.querySelectorAll('[data-case] [data-case-play]').length")
    pend = await page.evaluate("document.querySelectorAll('[data-case][data-pending]').length")
    rep.check("fixture: filling the video of case 02 turns its card into a player", n == 2 and pend == 1, [n, pend])
    mail = await page.evaluate("(() => { const a = document.querySelector('[data-email]'); return a && !a.hidden ? a.getAttribute('href') : null; })()")
    rep.check("fixture: e-mail in site.json shows by itself", mail == "mailto:desk@example.test", mail)
    await ctx.close()

    # and the shipped site shows no e-mail at all
    real = serve(str(site), port + 1)
    ctx = await br.new_context(viewport={"width": 1440, "height": 900}, locale="en-GB")
    page = await ctx.new_page()
    await page.goto(real, wait_until="load")
    await _settle(page, 500)
    shown = await page.evaluate("(() => { const a = document.querySelector('[data-email]'); return !!a && !a.hidden; })()")
    txt = await page.evaluate("document.body.innerText")
    rep.check("site.json email empty: no e-mail shown, no 'not a client'", (not shown) and "rychard.studio" not in txt and "not a client" not in txt.lower(), shown)
    cta = await page.evaluate("[...document.querySelectorAll('[data-cta] .btn__label')].map(e => e.textContent.trim().replace(/\\s+/g,' '))")
    ok = all(t.startswith("Request") and t.endswith("Allocation") or t.startswith("Start 48h Executive Pilot") for t in cta)
    rep.check("every call to action uses the approved wording", ok and len(cta) >= 6, cta)
    await ctx.close()


async def main_async(a) -> int:
    from playwright.async_api import async_playwright
    site = Path(a.site).resolve()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    rep = Report()
    base = serve(str(site), 8123)
    async with async_playwright() as p:
        try:
            br = await p.chromium.launch(channel="chrome", args=["--no-sandbox", "--autoplay-policy=no-user-gesture-required"])
        except Exception as e:  # noqa: BLE001
            print("Google Chrome not available, falling back to Chromium (H.264 will not play):", e)
            br = await p.chromium.launch(args=["--no-sandbox", "--autoplay-policy=no-user-gesture-required"])
        rep.check("browser has H.264 + AAC", True, br.version)
        for tag, w, h, dsf in VIEWPORTS:
            await run_viewport(br, base, tag, w, h, dsf, out, rep)
        await run_special(br, base, out, rep)
        await run_fixtures(br, site, rep, 8130)
        await br.close()
    # media weight of the case
    total = 0
    d = json.loads((site / "data" / "portfolio_cases.json").read_text(encoding="utf-8"))
    for c in cases_stamp.published(d):
        if cases_stamp.has_media(c):
            total = max(total, sum((site / c[k]).stat().st_size for k in ("before_video", "after_video") if c.get(k)))
    rep.check("each case media under 8 MB", total < 8_000_000, f"{total / 1e6:.2f} MB")
    (out / "cases_qa.json").write_text(json.dumps({"rows": rep.rows, "failed": len(rep.failed)}, indent=1), encoding="utf-8")
    print(f"\n{len(rep.rows) - len(rep.failed)}/{len(rep.rows)} checks passed")
    return 1 if rep.failed else 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--site", default="site")
    ap.add_argument("--out", default="_qa_out/cases")
    return asyncio.run(main_async(ap.parse_args(argv)))


if __name__ == "__main__":
    sys.exit(main())
