# -*- coding: utf-8 -*-
"""web_qa_core.py - QA visual e medicao de sites com Playwright + Lighthouse. Nucleo unico, dois lugares para rodar (nunca no notebook):

  1. GitHub Actions (.github/workflows/qa.yml): `python .github/qa/web_qa_core.py qa|refs|render ...`
  2. Modal (modal_web_qa.py, app `gojo-web-qa`), que importa este arquivo.

qa     : fold e pagina inteira em 390x844, 768x1024 e 1440x900 (em tiras JPG < 400 KB), estouro horizontal de 320 a 1920 px, teclado e
         arrasto no slider, troca de moeda, foco visivel, contraste medido, LCP/CLS com 4G lento e Lighthouse mobile.
refs   : mede sites de referencia (estilo computado: escala tipografica, grade, ritmo vertical, tratamento de video).
render : fotografa paginas HTML em PNG/JPG (imagem Open Graph, icones).
"""
from __future__ import annotations

import argparse
import asyncio
import io
import json
import sys
import time
from pathlib import Path

SIZES = [("mobile", 390, 844, 2), ("tablet", 768, 1024, 1), ("desktop", 1440, 900, 1)]
OVERFLOW_WIDTHS = [320, 360, 390, 768, 1024, 1440, 1920]
MAX_JPG = 390 * 1024

REFS = [
    "https://linear.app/",
    "https://stripe.com/",
    "https://www.apple.com/apple-vision-pro/",
    "https://vercel.com/",
    "https://www.framer.com/",
    "https://www.rauno.me/",
    "https://www.pentagram.com/",
    "https://www.buck.co/",
]


# --------------------------------------------------------------------------- utilitarios (nuvem)
def _jpg(png: bytes, max_w: int | None = None, q: int = 78) -> bytes:
    from PIL import Image
    im = Image.open(io.BytesIO(png)).convert("RGB")
    if max_w and im.width > max_w:
        im = im.resize((max_w, round(im.height * max_w / im.width)), Image.LANCZOS)
    while True:
        buf = io.BytesIO()
        im.save(buf, "JPEG", quality=q, optimize=True, progressive=True)
        if buf.tell() <= MAX_JPG or q <= 40:
            return buf.getvalue()
        q -= 6


def _tiles(png: bytes, tile_h: int) -> list:
    from PIL import Image
    im = Image.open(io.BytesIO(png)).convert("RGB")
    out = []
    y = 0
    while y < im.height:
        part = im.crop((0, y, im.width, min(im.height, y + tile_h)))
        buf = io.BytesIO()
        part.save(buf, "PNG")
        out.append(_jpg(buf.getvalue()))
        y += tile_h
    return out


def _serve(site_dir: str, port: int = 8080) -> str:
    """Serve uma pasta estatica em 127.0.0.1 (para auditar o site antes de publicar)."""
    import subprocess
    subprocess.Popen([sys.executable, "-m", "http.server", str(port), "--bind", "127.0.0.1", "--directory", str(site_dir)],
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(1.5)
    return f"http://127.0.0.1:{port}/"


JS_MEASURE = r"""
() => {
  const cs = (el) => getComputedStyle(el);
  const vis = (el) => { const r = el.getBoundingClientRect(); const s = cs(el); return r.width > 4 && r.height > 4 && s.visibility !== 'hidden' && s.display !== 'none' && parseFloat(s.opacity) > 0.05; };
  const px = (v) => Math.round(parseFloat(v) * 100) / 100;
  const typ = (el) => { if (!el) return null; const s = cs(el), r = el.getBoundingClientRect(); const fs = parseFloat(s.fontSize);
    const lh = s.lineHeight === 'normal' ? null : parseFloat(s.lineHeight);
    return { text: (el.innerText || '').trim().replace(/\s+/g, ' ').slice(0, 90), family: s.fontFamily.split(',')[0].replace(/["']/g, ''), size_px: px(fs), weight: s.fontWeight,
      line_height_ratio: lh ? Math.round(lh / fs * 1000) / 1000 : 'normal', tracking_em: s.letterSpacing === 'normal' ? 0 : Math.round(parseFloat(s.letterSpacing) / fs * 10000) / 10000,
      color: s.color, width_px: Math.round(r.width), left_px: Math.round(r.left), top_px: Math.round(r.top + scrollY), lines: lh ? Math.round(r.height / lh) : null, align: s.textAlign, wrap: s.textWrap || null }; };
  const all = (sel) => [...document.querySelectorAll(sel)].filter(vis);
  const h1 = all('h1')[0] || all('h2')[0];
  const h2s = all('h2').slice(0, 4).map(typ);
  const ps = all('p').filter(p => (p.innerText || '').trim().length > 60);
  const pHero = ps[0];
  const measure = (el) => { if (!el) return null; const s = cs(el); const c = document.createElement('canvas').getContext('2d'); c.font = `${s.fontWeight} ${s.fontSize} ${s.fontFamily}`; const ch = c.measureText('0').width; return Math.round(el.getBoundingClientRect().width / ch); };
  // largura de conteudo: bloco mais largo centrado, menor que a janela
  let content = null;
  for (const el of all('main, section, header, div')) { const r = el.getBoundingClientRect(); if (r.width < innerWidth - 16 && r.width > innerWidth * 0.5 && Math.abs((r.left + r.right) / 2 - innerWidth / 2) < 4) { if (!content || r.width > content) content = Math.round(r.width); } }
  const nav = all('header, nav')[0];
  const navS = nav ? cs(nav) : null;
  const secs = all('section').filter(s => s.getBoundingClientRect().height > 200);
  const tops = secs.map(s => Math.round(s.getBoundingClientRect().top + scrollY));
  const gaps = tops.slice(1).map((t, i) => t - tops[i]);
  const pads = secs.slice(0, 8).map(s => [px(cs(s).paddingTop), px(cs(s).paddingBottom)]);
  const btns = all('a, button').filter(b => { const s = cs(b); const r = b.getBoundingClientRect(); return r.top < innerHeight && r.height >= 28 && r.height <= 72 && r.width > 70 && (s.backgroundColor !== 'rgba(0, 0, 0, 0)' || s.borderTopWidth !== '0px' || s.boxShadow !== 'none') && (b.innerText || '').trim().length > 2; }).slice(0, 4)
    .map(b => { const s = cs(b), r = b.getBoundingClientRect(); return { text: b.innerText.trim().slice(0, 40), h: Math.round(r.height), w: Math.round(r.width), radius: s.borderTopLeftRadius, font_px: px(s.fontSize), weight: s.fontWeight, pad_x: px(s.paddingLeft), bg: s.backgroundColor, color: s.color }; });
  const vids = [...document.querySelectorAll('video')].slice(0, 6).map(v => { const r = v.getBoundingClientRect(); let p = v, rad = '0px'; for (let i = 0; i < 4 && p; i++) { const rr = cs(p).borderTopLeftRadius; if (rr !== '0px') { rad = rr; break; } p = p.parentElement; }
    return { w: Math.round(r.width), h: Math.round(r.height), ratio: r.height ? Math.round(r.width / r.height * 1000) / 1000 : null, autoplay: v.autoplay, muted: v.muted, loop: v.loop, playsinline: v.playsInline, controls: v.controls, poster: !!v.poster, preload: v.preload, radius: rad, top_px: Math.round(r.top + scrollY) }; });
  const imgs = all('img').filter(i => i.getBoundingClientRect().width > 300).slice(0, 4).map(i => { const r = i.getBoundingClientRect(); let p = i, rad = '0px'; for (let k = 0; k < 4 && p; k++) { const rr = cs(p).borderTopLeftRadius; if (rr !== '0px') { rad = rr; break; } p = p.parentElement; } return { w: Math.round(r.width), h: Math.round(r.height), radius: rad, loading: i.loading, top_px: Math.round(r.top + scrollY) }; });
  return { viewport: [innerWidth, innerHeight], page_height: document.documentElement.scrollHeight, body_bg: cs(document.body).backgroundColor, body_color: cs(document.body).color, body_font: typ(document.body),
    h1: typ(h1), h1_to_viewport_ratio: h1 ? Math.round(parseFloat(cs(h1).fontSize) / innerWidth * 10000) / 100 : null, h2: h2s, hero_paragraph: typ(pHero), hero_paragraph_measure_ch: measure(pHero),
    content_width_px: content, side_margin_px: content ? Math.round((innerWidth - content) / 2) : null,
    nav: nav ? { h: Math.round(nav.getBoundingClientRect().height), position: navS.position, backdrop: navS.backdropFilter || navS.webkitBackdropFilter || 'none', bg: navS.backgroundColor } : null,
    section_count: secs.length, section_gaps_px: gaps.slice(0, 10), section_padding_top_bottom: pads, buttons_above_fold: btns, videos: vids, large_images: imgs,
    fonts_loaded: [...new Set([...document.fonts].filter(f => f.status === 'loaded').map(f => f.family.replace(/["']/g, '')))].slice(0, 8) };
}
"""

JS_CONTRAST = r"""
() => {
  const parse = (c) => { const m = c.match(/rgba?\(([^)]+)\)/); if (!m) return null; const p = m[1].split(/[,\/ ]+/).filter(Boolean).map(Number); return { r: p[0], g: p[1], b: p[2], a: p.length > 3 ? p[3] : 1 }; };
  const lum = (c) => { const f = (v) => { v /= 255; return v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4); }; return 0.2126 * f(c.r) + 0.7152 * f(c.g) + 0.0722 * f(c.b); };
  const over = (fg, bg) => ({ r: fg.r * fg.a + bg.r * (1 - fg.a), g: fg.g * fg.a + bg.g * (1 - fg.a), b: fg.b * fg.a + bg.b * (1 - fg.a), a: 1 });
  const bgOf = (el) => { let stack = []; let p = el; let onMedia = false; while (p && p.nodeType === 1) { const s = getComputedStyle(p); if (s.backgroundImage && s.backgroundImage !== 'none' && /url\(/.test(s.backgroundImage)) onMedia = true; if (p.hasAttribute && p.hasAttribute('data-on-media')) onMedia = true; const c = parse(s.backgroundColor); if (c && c.a > 0) { stack.push(c); if (c.a >= 1) break; } p = p.parentElement; }
    let base = { r: 5, g: 5, b: 8, a: 1 }; for (let i = stack.length - 1; i >= 0; i--) base = over(stack[i], base); return { bg: base, onMedia }; };
  const out = []; const seen = new Set();
  const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  while (walker.nextNode()) { const n = walker.currentNode; const t = n.textContent.trim(); if (t.length < 2) continue; const el = n.parentElement; if (!el || seen.has(el)) continue; seen.add(el);
    const s = getComputedStyle(el); const r = el.getBoundingClientRect(); if (r.width < 2 || r.height < 2 || s.visibility === 'hidden' || s.display === 'none') continue;
    let op = 1, p = el; while (p && p.nodeType === 1) { op *= parseFloat(getComputedStyle(p).opacity); p = p.parentElement; } if (op < 0.05) continue;
    const fg0 = parse(s.color); if (!fg0) continue; const { bg, onMedia } = bgOf(el); if (onMedia) continue; const fg = over({ ...fg0, a: fg0.a * op }, bg);
    const L1 = lum(fg), L2 = lum(bg); const ratio = (Math.max(L1, L2) + 0.05) / (Math.min(L1, L2) + 0.05); const fs = parseFloat(s.fontSize); const big = fs >= 24 || (fs >= 18.66 && parseInt(s.fontWeight) >= 700);
    out.push({ text: t.slice(0, 50), size: fs, ratio: Math.round(ratio * 100) / 100, need: big ? 3 : 4.5, cls: (el.className || '').toString().slice(0, 40), tag: el.tagName }); }
  out.sort((a, b) => a.ratio - b.ratio);
  return { n: out.length, min: out[0] || null, fails: out.filter(o => o.ratio < o.need).slice(0, 25), lowest: out.slice(0, 8) };
}
"""

JS_VITALS = r"""
() => new Promise((resolve) => {
  let lcp = 0, lcpEl = '', cls = 0;
  new PerformanceObserver((l) => { for (const e of l.getEntries()) { lcp = e.startTime; lcpEl = (e.element ? e.element.tagName + '.' + (e.element.className || '').toString().slice(0, 40) : '') + ' ' + (e.url || '').split('/').pop(); } }).observe({ type: 'largest-contentful-paint', buffered: true });
  new PerformanceObserver((l) => { for (const e of l.getEntries()) if (!e.hadRecentInput) cls += e.value; }).observe({ type: 'layout-shift', buffered: true });
  setTimeout(() => { const res = performance.getEntriesByType('resource'); const nav = performance.getEntriesByType('navigation')[0];
    resolve({ lcp_ms: Math.round(lcp), lcp_element: lcpEl, cls: Math.round(cls * 10000) / 10000, fcp_ms: Math.round((performance.getEntriesByName('first-contentful-paint')[0] || {}).startTime || 0),
      requests: res.length + 1, transfer_kb: Math.round((res.reduce((a, r) => a + (r.transferSize || 0), 0) + (nav ? nav.transferSize : 0)) / 1024), dom_content_loaded_ms: nav ? Math.round(nav.domContentLoadedEventEnd) : null,
      by_type_kb: res.reduce((a, r) => { const k = r.initiatorType; a[k] = Math.round(((a[k] || 0) * 1024 + (r.transferSize || 0)) / 1024); return a; }, {}) }); }, 4500);
})
"""


async def _settle(page, ms: int = 900):
    try:
        await page.wait_for_load_state("networkidle", timeout=12000)
    except Exception:
        pass
    try:
        await asyncio.wait_for(page.evaluate("document.fonts.ready.then(() => 1)"), 8)
    except Exception:
        pass
    await page.wait_for_timeout(ms)


async def _scroll_through(page):
    h = await page.evaluate("document.documentElement.scrollHeight")
    vh = await page.evaluate("innerHeight")
    y = 0
    while y < h:
        await page.evaluate(f"window.scrollTo({{top: {y}, behavior: 'instant'}})")
        await page.wait_for_timeout(140)
        y += int(vh * 0.7)
    await page.evaluate("window.scrollTo({top: 0, behavior: 'instant'})")
    await page.wait_for_timeout(500)


# --------------------------------------------------------------------------- referencia
async def measure_ref(url: str) -> dict:
    from playwright.async_api import async_playwright
    out = {"url": url, "medido_em": time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime())}
    async with async_playwright() as p:
        br = await p.chromium.launch(args=["--no-sandbox"])
        for nome, w, h, dsf in (("desktop_1440", 1440, 900, 1), ("mobile_390", 390, 844, 2)):
            ctx = await br.new_context(viewport={"width": w, "height": h}, device_scale_factor=dsf, locale="en-GB",
                                       user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36" if w > 500 else
                                       "Mozilla/5.0 (iPhone; CPU iPhone OS 17_5 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.5 Mobile/15E148 Safari/604.1")
            page = await ctx.new_page()
            try:
                await page.goto(url, wait_until="domcontentloaded", timeout=45000)
                await _settle(page, 1500)
                out[nome] = await asyncio.wait_for(page.evaluate(JS_MEASURE), 20)
                out[f"{nome}_fold.jpg"] = _jpg(await page.screenshot(type="png", timeout=20000, animations="disabled"), max_w=900 if w > 500 else 520, q=62)
            except Exception as e:  # noqa: BLE001
                out[nome] = {"erro": str(e)[:300]}
            await ctx.close()
        await br.close()
    return out


# --------------------------------------------------------------------------- QA do nosso site
async def run_qa(url: str | None, site_dir: str | None, pages: list, lighthouse: bool = True) -> dict:
    from playwright.async_api import async_playwright
    base = _serve(site_dir) if site_dir else url
    if not base.endswith("/"):
        base += "/"
    files, rep = {}, {"base": url or "local (pasta servida na maquina de QA)", "quando": time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime()), "paginas": {}}
    async with async_playwright() as p:
        br = await p.chromium.launch(args=["--no-sandbox", "--font-render-hinting=none"])
        chrome = p.chromium.executable_path
        for pg in pages:
            target = base + pg.lstrip("/")
            tag = (pg.strip("/").replace("/", "_").replace(".html", "") or "index")
            R = {"url": target, "console": [], "falhas_de_rede": [], "estouro_horizontal": {}}
            for nome, w, h, dsf in SIZES:
                ctx = await br.new_context(viewport={"width": w, "height": h}, device_scale_factor=dsf, locale="en-GB", has_touch=w < 500, is_mobile=w < 500)
                page = await ctx.new_page()
                page.on("console", lambda m, R=R, nome=nome: R["console"].append(f"[{nome}] {m.type}: {m.text[:200]}") if m.type in ("error", "warning") else None)
                page.on("pageerror", lambda e, R=R, nome=nome: R["console"].append(f"[{nome}] pageerror: {str(e)[:200]}"))
                page.on("response", lambda r, R=R, nome=nome: R["falhas_de_rede"].append(f"[{nome}] {r.status} {r.url[-90:]}") if r.status >= 400 else None)
                await page.goto(target, wait_until="load", timeout=45000)
                await _settle(page)
                files[f"{tag}_{nome}_fold.jpg"] = _jpg(await page.screenshot(type="png"))
                await _scroll_through(page)
                # captura de pagina inteira: cabecalho fixo vira absoluto e o atalho de teclado some (senao aparecem no meio da tira)
                st = await page.add_style_tag(content="header[data-header], .site-header { position: absolute !important; } .skip { display: none !important; }")
                full = await page.screenshot(type="png", full_page=True)
                await st.evaluate("e => e.remove()")
                for i, t in enumerate(_tiles(full, int(h * dsf * (2.4 if w < 500 else 1.9)))):
                    files[f"{tag}_{nome}_full_{i + 1:02d}.jpg"] = t
                if nome == "desktop":
                    R["contraste"] = await page.evaluate(JS_CONTRAST)
                    R["medidas"] = await page.evaluate(JS_MEASURE)
                if nome == "mobile":
                    R["contraste_mobile"] = await page.evaluate(JS_CONTRAST)
                    R["alvos_de_toque_pequenos"] = await page.evaluate("""() => [...document.querySelectorAll('a, button, [role=slider], input, summary')].filter(e => { const r = e.getBoundingClientRect(); return r.width > 0 && (r.height < 40 || r.width < 40) && getComputedStyle(e).display !== 'inline'; }).map(e => ({ t: (e.innerText || e.getAttribute('aria-label') || '').trim().slice(0, 30), w: Math.round(e.getBoundingClientRect().width), h: Math.round(e.getBoundingClientRect().height) })).slice(0, 20)""")
                await ctx.close()
            # estouro horizontal
            for w in OVERFLOW_WIDTHS:
                ctx = await br.new_context(viewport={"width": w, "height": 900})
                page = await ctx.new_page()
                await page.goto(target, wait_until="load", timeout=45000)
                await _settle(page, 400)
                R["estouro_horizontal"][str(w)] = await page.evaluate("""() => { const sw = document.documentElement.scrollWidth; const off = []; if (sw > innerWidth) { for (const e of document.querySelectorAll('body *')) { const r = e.getBoundingClientRect(); if (r.right > innerWidth + 1 && r.width > 0) { off.push((e.tagName + '.' + (e.className || '').toString().slice(0, 30) + ' right=' + Math.round(r.right))); if (off.length > 5) break; } } } return { scrollWidth: sw, innerWidth, estoura: sw > innerWidth, culpados: off }; }""")
                if w in (320, 1920):
                    files[f"{tag}_w{w}_fold.jpg"] = _jpg(await page.screenshot(type="png"), max_w=1280)
                await ctx.close()
            # interacoes (desktop)
            ctx = await br.new_context(viewport={"width": 1440, "height": 900}, locale="en-GB")
            page = await ctx.new_page()
            await page.goto(target, wait_until="load", timeout=45000)
            await _settle(page)
            inter = {}
            try:
                sl = page.locator("[role=slider]").first
                if await sl.count():
                    await sl.scroll_into_view_if_needed()
                    v0 = await sl.get_attribute("aria-valuenow")
                    await sl.focus()
                    for _ in range(4):
                        await page.keyboard.press("ArrowRight")
                    v1 = await sl.get_attribute("aria-valuenow")
                    await page.keyboard.press("Home")
                    vh_ = await sl.get_attribute("aria-valuenow")
                    await page.keyboard.press("End")
                    ve = await sl.get_attribute("aria-valuenow")
                    await page.wait_for_timeout(250)
                    box = await page.locator("[data-compare]").first.bounding_box()
                    await page.mouse.move(box["x"] + box["width"] * 0.5, box["y"] + box["height"] * 0.5)
                    await page.mouse.down()
                    await page.mouse.move(box["x"] + box["width"] * 0.25, box["y"] + box["height"] * 0.5, steps=6)
                    await page.mouse.up()
                    vd = await sl.get_attribute("aria-valuenow")
                    inter["slider"] = {"inicial": v0, "apos_4_setas_direita": v1, "home": vh_, "end": ve, "apos_arrasto_para_25pct": vd,
                                       "teclado_ok": v0 != v1 and vh_ == "0" and ve == "100", "arrasto_ok": vd is not None and abs(float(vd) - 25) <= 3}
                    await page.wait_for_timeout(300)
                    files[f"{tag}_slider_25.jpg"] = _jpg(await page.locator("[data-compare]").first.screenshot(type="png"), max_w=720)
                    await sl.focus()
                    await page.keyboard.press("ArrowRight")
                    files[f"{tag}_slider_foco.jpg"] = _jpg(await page.locator("[data-compare]").first.screenshot(type="png"), max_w=720)
                capl = page.locator("[data-hero-caption]").first
                if await capl.count():          # recorte sem perda da legenda do heroi (o JPG da dobra engana em texto pequeno)
                    await capl.scroll_into_view_if_needed()
                    files[f"{tag}_hero_caption.png"] = await capl.screenshot(type="png")
                cur = {}
                for c in ("GBP", "EUR", "USD"):
                    b = page.locator(f"[data-currency='{c}']").first
                    if await b.count():
                        await b.scroll_into_view_if_needed()
                        await b.click()
                        await page.wait_for_timeout(350)
                        cur[c] = await page.evaluate("() => [...document.querySelectorAll('[data-price]')].map(e => e.getAttribute('data-price') + '=' + e.innerText.trim().replace(/\\s+/g, ' '))")
                        if c == "EUR":
                            files[f"{tag}_precos_EUR.jpg"] = _jpg(await page.locator("#pilot").first.screenshot(type="png"), max_w=1280)
                inter["moeda"] = cur
                # foco visivel: percorre com Tab
                await page.evaluate("window.scrollTo(0,0)")
                await page.locator("body").click(position={"x": 5, "y": 5})
                foco = []
                for _ in range(40):
                    await page.keyboard.press("Tab")
                    info = await page.evaluate("""() => { const e = document.activeElement; if (!e || e === document.body) return null; const s = getComputedStyle(e); const r = e.getBoundingClientRect(); return { el: e.tagName + (e.id ? '#' + e.id : '') + ' ' + ((e.innerText || e.getAttribute('aria-label') || '').trim().slice(0, 28)), visivel: (s.outlineStyle !== 'none' && parseFloat(s.outlineWidth) > 0) || s.boxShadow !== 'none', na_tela: r.top >= -2 && r.bottom <= innerHeight + 2 }; }""")
                    if info:
                        foco.append(info)
                inter["tab"] = {"n": len(foco), "sem_foco_visivel": [f["el"] for f in foco if not f["visivel"]], "ordem": [f["el"] for f in foco][:40]}
                # exemplo do anel de foco: de volta ao topo, o foco entra pelo teclado no segundo botao do hero
                await page.evaluate("() => { scrollTo({ top: 0, behavior: 'instant' }); const a = document.querySelector('.hero__actions a, .prose a.btn, main a'); a && a.focus({ preventScroll: true }); }")
                await page.keyboard.press("Tab")
                await page.evaluate("() => scrollTo({ top: 0, behavior: 'instant' })")
                await page.wait_for_timeout(400)
                files[f"{tag}_foco_exemplo.jpg"] = _jpg(await page.screenshot(type="png"), max_w=1280)
            except Exception as e:  # noqa: BLE001
                inter["erro"] = str(e)[:400]
            R["interacoes"] = inter
            await ctx.close()
            # movimento reduzido
            ctx = await br.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2, reduced_motion="reduce")
            page = await ctx.new_page()
            await page.goto(target, wait_until="load", timeout=45000)
            await _settle(page, 300)
            R["movimento_reduzido"] = await page.evaluate("""() => ({ invisiveis_na_dobra: [...document.querySelectorAll('h1, h2, p, a, img')].filter(e => { const r = e.getBoundingClientRect(); return r.top < innerHeight && r.width > 0 && parseFloat(getComputedStyle(e).opacity) < 0.99; }).length })""")
            await ctx.close()
            # vitais com 4G lento (perfil do Lighthouse: 1,6 Mbps, 150 ms RTT, CPU 4x)
            ctx = await br.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True, has_touch=True)
            page = await ctx.new_page()
            cdp = await ctx.new_cdp_session(page)
            await cdp.send("Network.enable")
            await cdp.send("Network.emulateNetworkConditions", {"offline": False, "latency": 150, "downloadThroughput": 1.6 * 1024 * 1024 / 8, "uploadThroughput": 750 * 1024 / 8})
            await cdp.send("Emulation.setCPUThrottlingRate", {"rate": 4})
            try:
                await page.goto(target, wait_until="load", timeout=60000)
                R["vitais_4g_lento_mobile"] = await page.evaluate(JS_VITALS)
            except Exception as e:  # noqa: BLE001
                R["vitais_4g_lento_mobile"] = {"erro": str(e)[:300]}
            await ctx.close()
            rep["paginas"][tag] = R
        await br.close()
    if lighthouse:
        import os
        import subprocess
        try:
            env = {**os.environ, "CHROME_PATH": chrome}
            pr = subprocess.run(["lighthouse", base, "--output=json", "--output-path=/tmp/lh.json", "--quiet", "--form-factor=mobile",
                                 "--only-categories=performance,accessibility,best-practices,seo",
                                 "--chrome-flags=--headless=new --no-sandbox --disable-gpu"], env=env, capture_output=True, text=True, timeout=240)
            lh = json.loads(Path("/tmp/lh.json").read_text())
            aud = lh["audits"]
            rep["lighthouse_mobile"] = {
                "notas": {k: round(v["score"] * 100) if v.get("score") is not None else None for k, v in lh["categories"].items()},
                "lcp": aud["largest-contentful-paint"]["displayValue"], "cls": aud["cumulative-layout-shift"]["displayValue"],
                "tbt": aud["total-blocking-time"]["displayValue"], "fcp": aud["first-contentful-paint"]["displayValue"],
                "speed_index": aud["speed-index"]["displayValue"], "peso_total": aud["total-byte-weight"]["displayValue"],
                "reprovados": [f"{k}: {a.get('title', '')[:90]}" for k, a in aud.items() if a.get("score") is not None and a["score"] < 0.9 and a.get("scoreDisplayMode") in ("binary", "numeric", "metricSavings")][:30]}
        except Exception as e:  # noqa: BLE001
            rep["lighthouse_mobile"] = {"erro": str(e)[:400]}
    files["qa_report.json"] = json.dumps(rep, indent=1, ensure_ascii=False).encode("utf-8")
    return files


async def render_pages(site_dir: str, jobs: list) -> dict:
    """jobs: [{path, w, h, dsf, out, selector?, transparent?, jpg_q?}] -> {out: bytes}"""
    from playwright.async_api import async_playwright
    base = _serve(site_dir, 8081)
    files = {}
    async with async_playwright() as p:
        br = await p.chromium.launch(args=["--no-sandbox"])
        for j in jobs:
            ctx = await br.new_context(viewport={"width": j["w"], "height": j["h"]}, device_scale_factor=j.get("dsf", 1))
            page = await ctx.new_page()
            await page.goto(base + j["path"].lstrip("/"), wait_until="load")
            await _settle(page, 500)
            target = page.locator(j["selector"]).first if j.get("selector") else page
            extra = {"full_page": True} if j.get("full_page") and not j.get("selector") else {}
            png = await target.screenshot(type="png", omit_background=bool(j.get("transparent")), **extra)
            if j["out"].endswith(".jpg"):
                from PIL import Image
                im = Image.open(io.BytesIO(png)).convert("RGB")
                buf = io.BytesIO()
                im.save(buf, "JPEG", quality=j.get("jpg_q", 86), optimize=True, progressive=True)
                files[j["out"]] = buf.getvalue()
            else:
                files[j["out"]] = png
            await ctx.close()
        await br.close()
    return files


# --------------------------------------------------------------------------- linha de comando (Actions)
def _write(files: dict, out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    for k, v in sorted(files.items()):
        (out / k).parent.mkdir(parents=True, exist_ok=True)
        (out / k).write_bytes(v)
        print(f"  {k:48s} {len(v) / 1024:8.1f} KB")


def split_refs(results: list, outp: Path) -> None:
    outp.mkdir(parents=True, exist_ok=True)
    res = []
    for r in results:
        if isinstance(r, Exception):
            res.append({"erro": str(r)[:300]})
            continue
        slug = r["url"].split("//")[1].strip("/").replace("/", "_").replace("www.", "")
        for k in [k for k in r if k.endswith(".jpg")]:
            (outp / f"{slug}_{k}").write_bytes(r.pop(k))
        res.append(r)
    (outp / "refs_measured.json").write_text(json.dumps(res, indent=1, ensure_ascii=False), encoding="utf-8")
    print(f"{len(res)} referencias medidas -> {outp / 'refs_measured.json'}")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("qa"); s.add_argument("--url", default=""); s.add_argument("--site", default=""); s.add_argument("--out", required=True)
    s.add_argument("--pages", default="/,/privacy.html"); s.add_argument("--no-lighthouse", action="store_true")
    s = sub.add_parser("refs"); s.add_argument("--out", required=True); s.add_argument("--urls", default="")
    s = sub.add_parser("render"); s.add_argument("--site", required=True); s.add_argument("--spec", required=True); s.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    if a.cmd == "qa":
        files = asyncio.run(run_qa(a.url or None, a.site or None, [p for p in a.pages.split(",") if p], not a.no_lighthouse))
        _write(files, Path(a.out))
    elif a.cmd == "refs":
        async def todos():
            sem = asyncio.Semaphore(4)
            async def um(u):
                async with sem:
                    try:
                        return await asyncio.wait_for(measure_ref(u), 150)
                    except Exception as e:  # noqa: BLE001
                        return e
            return await asyncio.gather(*[um(u) for u in ([u for u in a.urls.split(",") if u] or REFS)])
        split_refs(asyncio.run(todos()), Path(a.out))
    else:
        jobs = json.loads(Path(a.spec).read_text(encoding="utf-8"))
        _write(asyncio.run(render_pages(a.site, jobs)), Path(a.out))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
