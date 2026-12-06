# -*- coding: utf-8 -*-
"""gate_qa.py - capturas do portao de quadros e prova do player do Case Vault. Roda so na nuvem (GitHub Actions), nunca no notebook.

  python .github/qa/gate_qa.py --site site --out _qa_out/gate

O que faz:
  1. gera dois clipes sinteticos curtos (WebM VP9 + Opus, feitos de quadros que ja estao no site) com ffmpeg, DENTRO da maquina de QA;
  2. monta copias do site em /tmp com 0, 1 e 3 cases publicados (mais uma com midia quebrada), carimbadas pelo mesmo vault_stamp.py que
     o publish.py usa. Os clipes e os cases de teste vivem so nessas copias: nada disso entra em site/ nem vai para a producao;
  3. fotografa TODAS as secoes em 390 e 1440 px, as candidatas de fonte display (A, B, C) e o player em repouso, tocando, com erro,
     no plano B (um video por vez) e com 3 cases;
  4. prova o player: sincronia entre os dois videos, divisor por teclado e arrasto, troca de som por teclado com um unico lado audivel,
     toque no quadro, barra de tempo, fim e repeticao, troca de case, plano B mantendo o tempo, estado de erro e texto abaixo de 11 px.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import vault_stamp  # noqa: E402
from web_qa_core import _jpg, _scroll_through, _settle  # noqa: E402

CLIP_S = 8
VIEWPORTS = [("m390", 390, 844, 2), ("d1440", 1440, 900, 1)]
SECTIONS = ["#vault", "#process", "#work", "#fit", "#pilot", "#core", "#start", "footer.site-footer"]
FONTS = []          # a fonte display foi escolhida na rodada 1 (Newsreader Display); sem variantes
FONT_SNIPPET = """<style>
@font-face { font-family: "Newsreader Display"; src: url("fonts/qa/Newsreader-Display.woff2") format("woff2"); font-weight: 400; font-style: normal; font-display: block; }
@font-face { font-family: "Newsreader Display"; src: url("fonts/qa/Newsreader-DisplayItalic.woff2") format("woff2"); font-weight: 400; font-style: italic; font-display: block; }
@font-face { font-family: "Gloock"; src: url("fonts/qa/Gloock-Regular.woff2") format("woff2"); font-weight: 400; font-style: normal; font-display: block; }
html.font-newsreader { --display: "Newsreader Display", Georgia, serif; --display-track: -0.03em; --display-k: 0.92; }
html.font-gloock { --display: "Gloock", Georgia, serif; --display-track: -0.022em; --display-k: 0.84; }
</style>
<script>(function () { var f = new URLSearchParams(location.search).get("font"); if (f) document.documentElement.classList.add("font-" + f); })();</script>
"""
FIXTURE_CASES = [
    ("qa-case-1", "Podcast answer, rebuilt", "authority",
     "One answer from a long-form podcast, recut for vertical, placed in a built 3D set, captioned and mastered.", "Studio demo. Source: Mind Pump Show (CC BY).", True),
    ("qa-case-2", "Founder update, directed", "authority",
     "Placeholder entry used only by the QA run. It shows how a second case sits in the index.", "", False),
    ("qa-case-3", "Product ad, two hooks", "direct-response",
     "Placeholder entry used only by the QA run. It shows how a third case sits in the index.", "", False),
]

JS_PROBE = r"""
() => {
  const root = document.querySelector('[data-player]');
  if (!root) return null;
  const vs = [...root.querySelectorAll('[data-media] video')];
  const q = (s) => root.querySelector(s);
  const on = (g) => { const b = q(g + ' [aria-checked="true"]'); return b ? (b.getAttribute('data-sound-opt') || b.getAttribute('data-view-opt')) : null; };
  return { state: root.getAttribute('data-state'), mode: root.getAttribute('data-mode'), ready: root.hasAttribute('data-ready'), n: vs.length,
    side: vs.map(v => v.getAttribute('data-side')), t: vs.map(v => Math.round(v.currentTime * 1000) / 1000), paused: vs.map(v => v.paused),
    muted: vs.map(v => v.muted), clip: vs.map(v => v.style.clipPath), opacity: vs.map(v => v.style.opacity), preload: vs.map(v => v.preload),
    playsinline: vs.map(v => v.playsInline), handle: q('[data-handle]').getAttribute('aria-valuenow'), handle_hidden: q('[data-handle]').hidden,
    handle_text: q('[data-handle]').getAttribute('aria-valuetext'), time: q('[data-time]').textContent, sound: on('[data-sound]'), view: on('[data-view]'),
    view_row_hidden: q('[data-view-row]').hidden, note_hidden: q('[data-note]').hidden, notice_hidden: q('[data-notice]').hidden, msg: q('[data-msg]').textContent,
    retry_hidden: q('[data-retry]').hidden, title: q('[data-case-title]').textContent, credit: q('[data-case-credit]').hidden ? '' : q('[data-case-credit]').textContent,
    pressed: [...root.querySelectorAll('[data-case]')].map(b => b.getAttribute('aria-pressed')), toggle: q('[data-toggle]').getAttribute('aria-label'),
    scrub_disabled: q('[data-scrub]').disabled, audio_elements: document.querySelectorAll('audio').length,
    all_videos_on_page: document.querySelectorAll('video').length };
}
"""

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


# --------------------------------------------------------------------------- montagem das copias
def make_clips(site: Path, out: Path) -> dict:
    """Dois clipes sinteticos: o quadro bruto e o quadro final que ja estao no site, com um leve deslocamento e um tom diferente em cada um."""
    out.mkdir(parents=True, exist_ok=True)
    jobs = [("before", site / "media" / "process-source-540.jpg", 196), ("after", site / "media" / "hero-still-720.jpg", 392)]
    rep = {}
    for name, still, hz in jobs:
        dst = out / f"{name}.webm"
        cmd = ["ffmpeg", "-y", "-v", "error", "-loop", "1", "-framerate", "30", "-i", str(still), "-f", "lavfi", "-i", f"sine=frequency={hz}:sample_rate=48000",
               "-t", str(CLIP_S), "-vf", "scale=594:1056:flags=lanczos,crop=540:960:x='27+3*t':y=48,format=yuv420p",
               "-c:v", "libvpx-vp9", "-b:v", "700k", "-g", "15", "-deadline", "good", "-cpu-used", "4", "-row-mt", "1",
               "-c:a", "libopus", "-b:a", "64k", "-af", "volume=0.2", "-shortest", str(dst)]
        p = subprocess.run(cmd, capture_output=True, text=True)
        if p.returncode != 0 or not dst.exists():
            raise SystemExit(f"ffmpeg falhou em {name}: {p.stderr[-600:]}")
        rep[name] = {"bytes": dst.stat().st_size, "tom_hz": hz, "dur_s": CLIP_S}
    return rep


def fixture(real: dict, n: int, broken: bool = False) -> dict:
    d = json.loads(json.dumps(real))
    cases = []
    for i, (cid, title, mode, summary, credit, third) in enumerate(FIXTURE_CASES[:n], 1):
        cases.append({"id": cid, "title": title, "summary": summary, "mode": mode,
                      "before_video": "media/qa/missing-before.webm" if broken else "media/qa/before.webm",
                      "after_video": "media/qa/missing-after.webm" if broken else "media/qa/after.webm",
                      "poster": "media/hero-still", "poster_widths": [480, 720, 1080], "poster_alt": "Poster frame of the test case.",
                      "raw_audio": "", "studio_audio": "", "raw_audio_label": "RAW MIC", "studio_audio_label": "STUDIO −14 LUFS",
                      "duration_s": float(CLIP_S), "third_party_source": third, "credit": credit, "published": True, "order": i})
    d["cases"] = cases
    return d


def build_variants(site: Path, work: Path) -> dict:
    real = json.loads((site / "data" / "portfolio_cases.json").read_text(encoding="utf-8"))
    clips = work / "clips"
    rep = {"clipes": make_clips(site, clips), "variantes": {}}
    plan = {"v0": real, "v1": fixture(real, 1), "v3": fixture(real, 3), "verr": fixture(real, 1, broken=True)}
    for name, data in plan.items():
        dst = work / name
        shutil.rmtree(dst, ignore_errors=True)
        shutil.copytree(site, dst)
        (dst / "fonts" / "qa").mkdir(parents=True, exist_ok=True)
        for f in (HERE / "fonts").glob("*.woff2"):
            shutil.copyfile(f, dst / "fonts" / "qa" / f.name)
        if name != "v0":
            (dst / "media" / "qa").mkdir(parents=True, exist_ok=True)
            for f in clips.glob("*.webm"):
                shutil.copyfile(f, dst / "media" / "qa" / f.name)
            errs = vault_stamp.check(data)
            if errs:
                raise SystemExit(f"fixture {name} invalida: {errs}")
            (dst / "data" / "portfolio_cases.json").write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        idx = dst / "index.html"
        page = vault_stamp.stamp(idx.read_text(encoding="utf-8"), data)
        idx.write_text(page.replace("</head>", FONT_SNIPPET + "</head>", 1), encoding="utf-8")
        rep["variantes"][name] = {"cases_publicados": len(vault_stamp.published(data))}
    return rep


# --------------------------------------------------------------------------- navegador
async def open_page(br, url: str, vp, log: list, **extra):
    name, w, h, dsf = vp
    ctx = await br.new_context(viewport={"width": w, "height": h}, device_scale_factor=dsf, locale="en-GB", has_touch=w < 500, is_mobile=w < 500, **extra)
    page = await ctx.new_page()
    page.on("console", lambda m: log.append(f"[{name}] {m.type}: {m.text[:200]}") if m.type in ("error", "warning") else None)
    page.on("pageerror", lambda e: log.append(f"[{name}] pageerror: {str(e)[:200]}"))
    await page.goto(url, wait_until="load", timeout=45000)
    await _settle(page, 700)
    return ctx, page


async def flat_header(page):
    await page.add_style_tag(content=".site-header { position: absolute !important; } .skip { display: none !important; }")


async def shot(loc, max_w: int = 1440) -> bytes:
    return _jpg(await loc.screenshot(type="png", animations="disabled"), max_w=max_w)


async def probe(page) -> dict:
    return await page.evaluate(JS_PROBE)


async def wait_state(page, state: str, timeout: int = 20000) -> bool:
    try:
        await page.wait_for_function("s => { const r = document.querySelector('[data-player]'); return r && r.getAttribute('data-state') === s; }", arg=state, timeout=timeout)
        return True
    except Exception:  # noqa: BLE001
        return False


async def to_vault(page):
    await page.locator("#vault").scroll_into_view_if_needed()
    try:
        await page.wait_for_function("() => { const r = document.querySelector('[data-player]'); return !r || r.hasAttribute('data-ready'); }", timeout=15000)
    except Exception:  # noqa: BLE001
        pass
    await page.evaluate("() => { const s = document.querySelector('[data-stage]') || document.querySelector('.stage'); if (s) s.scrollIntoView({ block: 'center' }); }")
    await page.wait_for_timeout(500)


async def start_playing(page) -> bool:
    await to_vault(page)
    await page.locator("[data-play]").click()
    return await wait_state(page, "playing")


# --------------------------------------------------------------------------- capturas
async def capture_sections(br, base: str, files: dict, rep: dict, log: list):
    for vp in VIEWPORTS:
        ctx, page = await open_page(br, base, vp, log)
        files[f"sec_{vp[0]}_00_hero.jpg"] = _jpg(await page.screenshot(type="png", animations="disabled"))
        rep.setdefault("texto_pequeno", {})[vp[0]] = await page.evaluate(JS_SMALL_TEXT)
        await _scroll_through(page)
        await flat_header(page)
        for i, sel in enumerate(SECTIONS, 1):
            loc = page.locator(sel).first
            await loc.scroll_into_view_if_needed()
            await page.wait_for_timeout(300)
            files[f"sec_{vp[0]}_{i:02d}_{sel.strip('#').split('.')[0]}.jpg"] = await shot(loc)
        await ctx.close()
        ctx, page = await open_page(br, base + "privacy.html", vp, log)
        files[f"sec_{vp[0]}_09_privacy.jpg"] = _jpg(await page.screenshot(type="png", animations="disabled"))
        await ctx.close()


async def capture_fonts(br, base: str, files: dict, log: list):
    for letter, key in FONTS:
        q = f"?font={key}" if key else ""
        for vp in VIEWPORTS:
            ctx, page = await open_page(br, base + q, vp, log)
            files[f"font_{letter}_{vp[0]}_hero.jpg"] = _jpg(await page.screenshot(type="png", animations="disabled"))
            if vp[0] == "d1440":
                await _scroll_through(page)
                await flat_header(page)
                for sel in ("#work", "#fit"):
                    loc = page.locator(sel).first
                    await loc.scroll_into_view_if_needed()
                    await page.wait_for_timeout(300)
                    files[f"font_{letter}_{vp[0]}_{sel.strip('#')}.jpg"] = await shot(loc)
            await ctx.close()


async def capture_player(br, bases: dict, files: dict, rep: dict, log: list):
    for vp in VIEWPORTS:
        tag = vp[0]
        # repouso (1 case)
        ctx, page = await open_page(br, bases["v1"], vp, log)
        await _scroll_through(page)
        await flat_header(page)
        await to_vault(page)
        files[f"player_{tag}_1_idle.jpg"] = await shot(page.locator("#vault"))
        rep.setdefault("texto_pequeno", {})[f"v1_{tag}"] = await page.evaluate(JS_SMALL_TEXT)
        # tocando: divisor em 36 e som no master
        ok = await start_playing(page)
        if ok:
            h = page.locator("[data-handle]")
            await h.focus()
            for _ in range(7):
                await page.keyboard.press("ArrowLeft")
            await page.locator('[data-sound-opt="off"]').focus()
            await page.keyboard.press("ArrowRight")
            await page.keyboard.press("ArrowRight")
            await page.wait_for_timeout(400)
            await page.evaluate("() => document.activeElement && document.activeElement.blur()")
        rep.setdefault("capturas", {})[f"player_{tag}_2_playing"] = await probe(page)
        await page.evaluate("() => { const p = document.querySelector('.vault__player'); if (!p) return; const r = p.getBoundingClientRect(); const top = r.height + 24 > innerHeight ? r.top - 12 : r.top - (innerHeight - r.height) / 2; scrollBy(0, top); }")
        await page.wait_for_timeout(250)
        files[f"player_{tag}_2_playing.jpg"] = _jpg(await page.screenshot(type="png"))            # a janela, sem rolar: o player segue tocando
        rep["capturas"][f"player_{tag}_2_playing"]["estado_na_foto"] = (await probe(page))["state"]
        await ctx.close()
        # erro
        ctx, page = await open_page(br, bases["verr"], vp, log)
        await _scroll_through(page)
        await flat_header(page)
        await to_vault(page)
        await page.locator("[data-play]").click()
        await wait_state(page, "error")
        rep["capturas"][f"player_{tag}_3_error"] = await probe(page)
        files[f"player_{tag}_3_error.jpg"] = await shot(page.locator("#vault"))
        await ctx.close()
        # tres cases
        ctx, page = await open_page(br, bases["v3"], vp, log)
        await _scroll_through(page)
        await flat_header(page)
        await to_vault(page)
        files[f"player_{tag}_4_three_cases.jpg"] = await shot(page.locator("#vault"))
        await ctx.close()
    # plano B no celular: um video por vez, quadro SOURCE na tela
    ctx, page = await open_page(br, bases["v1"] + "?player=ab", VIEWPORTS[0], log)
    await _scroll_through(page)
    await flat_header(page)
    if await start_playing(page):
        await page.locator('[data-view-opt="source"]').click()
        await page.wait_for_timeout(900)
        await page.evaluate("() => document.activeElement && document.activeElement.blur()")
    rep["capturas"]["player_m390_5_plan_b"] = await probe(page)
    await page.evaluate("() => { const p = document.querySelector('.vault__player'); if (!p) return; const r = p.getBoundingClientRect(); const top = r.height + 24 > innerHeight ? r.top - 12 : r.top - (innerHeight - r.height) / 2; scrollBy(0, top); }")
    await page.wait_for_timeout(250)
    files["player_m390_5_plan_b.jpg"] = _jpg(await page.screenshot(type="png"))
    rep["capturas"]["player_m390_5_plan_b"]["estado_na_foto"] = (await probe(page))["state"]
    await ctx.close()


# --------------------------------------------------------------------------- provas
async def test_dual(br, base: str, rep: dict, log: list):
    T = {}
    ctx, page = await open_page(br, base, VIEWPORTS[1], log)
    T["antes_do_play"] = await probe(page)                    # nenhum video no DOM, poster apenas
    net = []
    page.on("request", lambda r: net.append(r.url.split("/")[-1]) if r.url.endswith(".webm") else None)
    ok = await start_playing(page)
    T["tocou"] = ok
    p0 = await probe(page)
    T["ao_tocar"] = p0
    T["mudo_por_padrao"] = bool(p0 and all(p0["muted"]) and p0["sound"] == "off")
    # sincronia
    deltas = []
    for _ in range(14):
        p = await probe(page)
        if p and len(p["t"]) == 2 and p["state"] == "playing":
            deltas.append(abs(p["t"][0] - p["t"][1]))
        await page.wait_for_timeout(150)
    T["sincronia"] = {"amostras": len(deltas), "max_s": round(max(deltas), 3) if deltas else None, "media_s": round(sum(deltas) / len(deltas), 4) if deltas else None,
                      "ok": bool(deltas) and max(deltas) <= 0.08}
    await page.locator("[data-toggle]").click()              # pausa: o resto da prova nao depende do relogio
    await wait_state(page, "paused")
    T["pausa_pelo_botao"] = (await probe(page))["state"] == "paused"
    # divisor por teclado
    h = page.locator("[data-handle]")
    await h.focus()
    v0 = await h.get_attribute("aria-valuenow")
    for _ in range(4):
        await page.keyboard.press("ArrowRight")
    v1 = await h.get_attribute("aria-valuenow")
    await page.keyboard.press("Home")
    vh = await h.get_attribute("aria-valuenow")
    ph = await probe(page)
    await page.keyboard.press("End")
    ve = await h.get_attribute("aria-valuenow")
    pe = await probe(page)
    clip = lambda p: p["clip"][p["side"].index("source")]  # noqa: E731
    T["divisor_teclado"] = {"inicial": v0, "apos_4_setas": v1, "home": vh, "end": ve, "clip_home": clip(ph), "clip_end": clip(pe), "texto": pe["handle_text"],
                            "ok": v0 == "50" and v1 == "58" and vh == "0" and ve == "100" and "100%" in clip(ph) and "100%" not in clip(pe)}
    # divisor por arrasto (a partir do proprio divisor, 1:1)
    await page.keyboard.press("Home")
    for _ in range(25):
        await page.keyboard.press("ArrowRight")                # 50
    box = await page.locator("[data-stage]").bounding_box()
    y = box["y"] + box["height"] * 0.7
    await page.mouse.move(box["x"] + box["width"] * 0.5, y)
    await page.mouse.down()
    await page.mouse.move(box["x"] + box["width"] * 0.25, y, steps=8)
    await page.mouse.up()
    vd = await h.get_attribute("aria-valuenow")
    T["divisor_arrasto"] = {"apos_arrasto_para_25pct": vd, "estado_depois": (await probe(page))["state"], "ok": vd is not None and abs(float(vd) - 25) <= 2}
    # toque no quadro: tocar e pausar
    await page.mouse.click(box["x"] + box["width"] * 0.8, box["y"] + box["height"] * 0.3)
    t1 = await wait_state(page, "playing", 6000)
    await page.mouse.click(box["x"] + box["width"] * 0.8, box["y"] + box["height"] * 0.3)
    t2 = await wait_state(page, "paused", 6000)
    T["toque_no_quadro"] = {"toca": t1, "pausa": t2, "ok": t1 and t2}
    # som por teclado: um lado audivel por vez
    await page.locator('[data-sound-opt="off"]').focus()
    seq = []
    for key in ("ArrowRight", "ArrowRight", "ArrowLeft", "ArrowLeft"):
        await page.keyboard.press(key)
        await page.wait_for_timeout(120)
        p = await probe(page)
        aud = [s for s, m in zip(p["side"], p["muted"]) if not m]
        seq.append({"tecla": key, "som": p["sound"], "audiveis": aud})
    T["som_teclado"] = {"passos": seq, "ok": [s["audiveis"] for s in seq] == [["source"], ["studio"], ["source"], []] and [s["som"] for s in seq] == ["raw", "studio", "raw", "off"]}
    # som ligado durante a reproducao: continua tocando, um unico lado audivel, os dois em sincronia
    await page.locator("[data-toggle]").click()
    await wait_state(page, "playing", 6000)
    await page.locator('[data-sound-opt="off"]').focus()
    await page.keyboard.press("ArrowRight")
    await page.wait_for_timeout(700)
    pa = await probe(page)
    await page.keyboard.press("ArrowRight")
    await page.wait_for_timeout(700)
    pb = await probe(page)
    depois = []
    for _ in range(6):
        await page.wait_for_timeout(150)
        px = await probe(page)
        if px["state"] == "playing":
            depois.append(round(abs(px["t"][0] - px["t"][1]), 3))
    T["sincronia_apos_trocar_o_som"] = {"deltas_s": depois, "ok": bool(depois) and depois[-1] <= 0.05}
    T["som_tocando"] = {"raw": {"state": pa["state"], "muted": dict(zip(pa["side"], pa["muted"])), "delta_s": round(abs(pa["t"][0] - pa["t"][1]), 3)},
                        "studio": {"state": pb["state"], "muted": dict(zip(pb["side"], pb["muted"])), "delta_s": round(abs(pb["t"][0] - pb["t"][1]), 3)},
                        "ok": pa["state"] in ("playing", "ended") and pb["state"] in ("playing", "ended") and sum(not m for m in pa["muted"]) == 1 and sum(not m for m in pb["muted"]) == 1}
    # fim e repeticao
    fim = await wait_state(page, "ended", 15000)
    pf = await probe(page)
    await page.locator("[data-toggle]").click()
    rep_ok = await wait_state(page, "playing", 8000)
    pr = await probe(page)
    T["fim_e_repeticao"] = {"chegou_ao_fim": fim, "rotulo_no_fim": pf["toggle"], "repetiu": rep_ok, "tempo_ao_repetir": pr["t"], "ok": fim and rep_ok and max(pr["t"]) < 2.5}
    # barra de tempo
    await page.locator("[data-toggle]").click()
    await wait_state(page, "paused", 6000)
    await page.evaluate("() => { const s = document.querySelector('[data-scrub]'); s.value = '500'; s.dispatchEvent(new Event('input', { bubbles: true })); s.dispatchEvent(new Event('change', { bubbles: true })); }")
    await page.wait_for_timeout(500)
    ps = await probe(page)
    T["barra_de_tempo"] = {"t": ps["t"], "leitura": ps["time"], "ok": all(abs(t - CLIP_S / 2) < 0.4 for t in ps["t"])}
    T["pedidos_de_video"] = sorted(set(net))
    T["um_player"] = {"videos_na_pagina": ps["all_videos_on_page"], "audios": ps["audio_elements"], "ok": ps["all_videos_on_page"] == 2}
    await ctx.close()
    rep["dual"] = T


async def test_keyboard_only(br, base: str, rep: dict, files: dict, log: list):
    """Tudo pelo teclado, do topo da pagina: chegar ao play, tocar, mover o divisor, trocar o som."""
    ctx, page = await open_page(br, base, VIEWPORTS[1], log)
    await to_vault(page)
    await page.evaluate("() => document.querySelector('#vault-title').scrollIntoView()")
    order, reached = [], False
    await page.evaluate("() => { const a = document.querySelector('.hero__actions a:last-child'); a && a.focus(); }")
    for _ in range(12):
        await page.keyboard.press("Tab")
        info = await page.evaluate("() => { const e = document.activeElement; return e ? ((e.getAttribute('data-play') !== null || e.hasAttribute('data-toggle')) ? 'PLAY' : (e.getAttribute('aria-label') || e.innerText || e.tagName).trim().slice(0, 30)) : null; }")
        order.append(info)
        if info == "PLAY":
            reached = True
            break
    T = {"chegou_ao_play_por_tab": reached, "ordem": order}
    who = "() => { const e = document.activeElement; return e.getAttribute('role') === 'slider' ? 'DIVIDER' : e.hasAttribute('data-toggle') ? 'TOGGLE' : e.hasAttribute('data-scrub') ? 'SCRUB' : e.hasAttribute('data-sound-opt') ? 'SOUND' : e.hasAttribute('data-play') ? 'PLAY' : (e.innerText || e.tagName).trim().slice(0, 20); }"
    if reached:
        await page.keyboard.press("Enter")
        T["tocou_com_enter"] = await wait_state(page, "playing")
        await page.wait_for_timeout(150)
        T["foco_apos_play"] = await page.evaluate(who)             # o play grande some: o foco tem de cair no botao de pausa, nunca num botao invisivel
        seq = []
        await page.keyboard.press("Shift+Tab")
        seq.append(await page.evaluate(who))
        for _ in range(3):
            await page.keyboard.press("ArrowLeft")
        await page.wait_for_timeout(150)
        files["player_d1440_7_focus_divider.jpg"] = await shot(page.locator(".vault__player"), max_w=900)
        for _ in range(3):
            await page.keyboard.press("Tab")
            seq.append(await page.evaluate(who))
        await page.keyboard.press("ArrowRight")
        await page.wait_for_timeout(200)
        p = await probe(page)
        files["player_d1440_6_focus_sound.jpg"] = await shot(page.locator(".vault__player"), max_w=900)
        T["ordem_no_player"] = seq
        T["som_apos_seta"] = p["sound"]
        T["ok"] = bool(T["tocou_com_enter"]) and T["foco_apos_play"] == "TOGGLE" and seq == ["DIVIDER", "TOGGLE", "SCRUB", "SOUND"] and p["sound"] == "raw"
    else:
        T["ok"] = False
    await ctx.close()
    rep["so_teclado"] = T


async def test_cases(br, base: str, rep: dict, log: list):
    ctx, page = await open_page(br, base, VIEWPORTS[1], log)
    T = {"linhas": await page.locator("[data-case]").count()}
    await start_playing(page)
    a = await probe(page)
    await page.locator("[data-case]").nth(1).click()
    await page.wait_for_timeout(400)
    b = await probe(page)
    ok2 = await start_playing(page)
    c = await probe(page)
    T.update({"antes": {"title": a["title"], "n": a["n"], "credit": a["credit"]}, "apos_trocar": {"title": b["title"], "n": b["n"], "state": b["state"], "pressed": b["pressed"], "credit": b["credit"], "time": b["time"]},
              "tocou_o_segundo": ok2, "videos_depois": c["all_videos_on_page"],
              "ok": T["linhas"] == 3 and b["n"] == 0 and b["state"] == "idle" and b["title"] != a["title"] and b["pressed"] == ["false", "true", "false"] and ok2 and c["all_videos_on_page"] == 2 and b["credit"] == ""})
    await ctx.close()
    rep["troca_de_case"] = T


async def test_plan_b(br, base: str, rep: dict, log: list):
    ctx, page = await open_page(br, base + "?player=ab", VIEWPORTS[0], log)
    T = {}
    ok = await start_playing(page)
    a = await probe(page)
    T["ao_tocar"] = {"mode": a["mode"], "tocando": [s for s, p in zip(a["side"], a["paused"]) if not p], "view_row_hidden": a["view_row_hidden"], "handle_hidden": a["handle_hidden"], "note_hidden": a["note_hidden"]}
    await page.wait_for_timeout(1200)
    before = await probe(page)
    t_before = before["t"][before["side"].index("studio")]
    await page.locator('[data-view-opt="studio"]').focus()
    await page.keyboard.press("ArrowLeft")                    # Picture: SOURCE, pelo teclado
    await page.wait_for_timeout(900)
    after = await probe(page)
    t_after = after["t"][after["side"].index("source")]
    T["troca_de_quadro"] = {"t_antes": t_before, "t_depois": t_after, "view": after["view"], "tocando": [s for s, p in zip(after["side"], after["paused"]) if not p], "state": after["state"]}
    await page.locator('[data-sound-opt="off"]').focus()
    await page.keyboard.press("ArrowRight")                   # RAW MIC: som e quadro do bruto
    await page.wait_for_timeout(500)
    s1 = await probe(page)
    await page.keyboard.press("ArrowRight")                   # STUDIO: troca o quadro e o som juntos
    await page.wait_for_timeout(900)
    s2 = await probe(page)
    aud = lambda p: [s for s, m, pa in zip(p["side"], p["muted"], p["paused"]) if not m and not pa]  # noqa: E731
    T["som"] = {"raw": {"view": s1["view"], "audiveis": aud(s1)}, "studio": {"view": s2["view"], "audiveis": aud(s2), "state": s2["state"]}}
    T["ok"] = (ok and a["mode"] == "ab" and T["ao_tocar"]["tocando"] == ["studio"] and not a["view_row_hidden"] and a["handle_hidden"]
               and after["view"] == "source" and T["troca_de_quadro"]["tocando"] == ["source"] and 0 <= t_after - t_before <= 1.6
               and aud(s1) == ["source"] and s2["view"] == "studio" and aud(s2) == ["studio"])
    await ctx.close()
    rep["plano_b"] = T


async def test_error(br, base: str, rep: dict, log: list):
    quiet = []
    ctx, page = await open_page(br, base, VIEWPORTS[1], quiet)
    await to_vault(page)
    await page.locator("[data-play]").click()
    ok = await wait_state(page, "error")
    p = await probe(page)
    rep["erro"] = {"state": p["state"], "msg": p["msg"], "notice_hidden": p["notice_hidden"], "retry_hidden": p["retry_hidden"], "videos": p["n"],
                   "ok": ok and p["msg"] != "" and not p["notice_hidden"] and not p["retry_hidden"] and p["n"] == 0}
    await ctx.close()


async def test_structure(br, bases: dict, rep: dict, log: list):
    T = {}
    for name in ("v0", "v1", "v3"):
        ctx, page = await open_page(br, bases[name], VIEWPORTS[1], log)
        T[name] = await page.evaluate("""() => ({ count: document.querySelector('#vault').getAttribute('data-count'), players: document.querySelectorAll('[data-player]').length,
            rows: document.querySelectorAll('[data-case]').length, empty_state: (document.querySelector('.vault__state') || {}).innerText || '', videos: document.querySelectorAll('video').length,
            title: document.querySelector('#vault-title').innerText, nav: document.querySelector('[data-vault-nav]').innerText, portrait_hidden: document.querySelector('[data-block="portrait"]').hidden,
            caption: document.querySelector('[data-hero-caption]').innerText, not_a_client: /not a client/i.test(document.body.innerText),
            hidden_blocks: [...document.querySelectorAll('[data-block]')].filter(e => e.hidden).map(e => e.getAttribute('data-block')) })""")
        ov = {}
        for w in (320, 360, 390, 768, 1024, 1440, 1920):
            await page.set_viewport_size({"width": w, "height": 900})
            await page.wait_for_timeout(120)
            ov[str(w)] = await page.evaluate(JS_OVERFLOW)
        T[name]["estouro_horizontal"] = {k: v["estoura"] for k, v in ov.items()}
        await ctx.close()
    T["ok"] = (T["v0"]["players"] == 0 and T["v0"]["empty_state"] != "" and T["v0"]["videos"] == 0 and T["v1"]["players"] == 1 and T["v1"]["rows"] == 0
               and T["v3"]["players"] == 1 and T["v3"]["rows"] == 3 and not any(any(T[n]["estouro_horizontal"].values()) for n in ("v0", "v1", "v3")))
    rep["estrutura"] = T


async def run(site: Path, work: Path) -> dict:
    from playwright.async_api import async_playwright
    rep = {"montagem": build_variants(site, work)}
    bases = {name: serve(str(work / name), 8090 + i) for i, name in enumerate(("v0", "v1", "v3", "verr"))}
    files, log = {}, []
    async with async_playwright() as p:
        br = await p.chromium.launch(args=["--no-sandbox", "--font-render-hinting=none"])
        steps = [("secoes", capture_sections(br, bases["v0"], files, rep, log)), ("fontes", capture_fonts(br, bases["v0"], files, log)),
                 ("estrutura", test_structure(br, bases, rep, log)), ("player_fotos", capture_player(br, bases, files, rep, log)),
                 ("dual", test_dual(br, bases["v1"], rep, log)), ("teclado", test_keyboard_only(br, bases["v1"], rep, files, log)),
                 ("cases", test_cases(br, bases["v3"], rep, log)), ("plano_b", test_plan_b(br, bases["v1"], rep, log)), ("erro", test_error(br, bases["verr"], rep, log))]
        for name, coro in steps:
            try:
                await asyncio.wait_for(coro, 420)
            except Exception as e:  # noqa: BLE001
                rep.setdefault("falhas_do_roteiro", {})[name] = f"{type(e).__name__}: {str(e)[:500]}"
        await br.close()
    rep["console"] = log[:60]
    rep["resumo"] = {k: (rep.get(k) or {}).get("ok") for k in ("estrutura", "so_teclado", "troca_de_case", "plano_b", "erro")}
    d = rep.get("dual") or {}
    rep["resumo"].update({f"dual.{k}": (d.get(k) or {}).get("ok") if isinstance(d.get(k), dict) else d.get(k)
                          for k in ("tocou", "mudo_por_padrao", "sincronia", "sincronia_apos_trocar_o_som", "divisor_teclado", "divisor_arrasto", "toque_no_quadro", "som_teclado", "som_tocando", "fim_e_repeticao", "barra_de_tempo", "um_player")})
    files["gate_report.json"] = json.dumps(rep, indent=1, ensure_ascii=False).encode("utf-8")
    return files


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--site", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--work", default="/tmp/gate")
    a = ap.parse_args(argv)
    files = asyncio.run(run(Path(a.site).resolve(), Path(a.work)))
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    for k, v in sorted(files.items()):
        (out / k).write_bytes(v)
        print(f"  {k:44s} {len(v) / 1024:8.1f} KB")
    print(json.dumps(json.loads(files["gate_report.json"])["resumo"], indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
