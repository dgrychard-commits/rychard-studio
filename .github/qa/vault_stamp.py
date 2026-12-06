# -*- coding: utf-8 -*-
"""vault_stamp.py - writes the Case Vault section of the site from data/portfolio_cases.json.

One renderer, two callers:
  1. the studio's publish step, which stamps site/index.html before every push;
  2. the QA workflow, which stamps copies of the site with test fixtures (0, 1 and 3 cases).

  python .github/qa/vault_stamp.py --site site                                  # stamp in place from site/data/portfolio_cases.json
  python .github/qa/vault_stamp.py --site /tmp/site_c3 --cases fixture.json     # stamp a copy with another cases file

Nothing about a case is typed in the HTML: titles, labels, counts and every interface string come from the JSON.
A case is shown only when published is true and its media fields are filled. A published case with third_party_source
true and no credit is an error: the publish step refuses it.
"""
from __future__ import annotations

import argparse
import html
import json
import sys
from pathlib import Path

START, END = "<!-- stamp:vault:start -->", "<!-- stamp:vault:end -->"
REQUIRED = ("id", "title", "before_video", "after_video", "poster")
SIZES = "(min-width: 900px) 400px, 88vw"


def esc(s) -> str:
    return html.escape(str(s if s is not None else ""), quote=True)


def clock(seconds: float) -> str:
    s = max(0, int(round(float(seconds or 0))))
    return f"{s // 60}:{s % 60:02d}"


def check(d: dict) -> list[str]:
    """Problems that must stop a publish. Unpublished cases are never checked."""
    errs, seen = [], set()
    for c in d.get("cases", []):
        if not c.get("published"):
            continue
        cid = c.get("id") or "(no id)"
        for k in REQUIRED:
            if not str(c.get(k) or "").strip():
                errs.append(f"case {cid}: published but '{k}' is empty")
        if not float(c.get("duration_s") or 0) > 0:
            errs.append(f"case {cid}: published but duration_s is not set")
        if c.get("third_party_source") and not str(c.get("credit") or "").strip():
            errs.append(f"case {cid}: third-party source without credit")
        if cid in seen:
            errs.append(f"case {cid}: duplicated id")
        seen.add(cid)
    return errs


def published(d: dict) -> list[dict]:
    live = [c for c in d.get("cases", []) if c.get("published") and all(str(c.get(k) or "").strip() for k in REQUIRED)
            and float(c.get("duration_s") or 0) > 0 and not (c.get("third_party_source") and not str(c.get("credit") or "").strip())]
    return sorted(live, key=lambda c: (c.get("order", 0), c.get("id", "")))


def _poster(c: dict) -> dict:
    """Poster as the player needs it: one fallback src plus optional responsive sets."""
    base, ws = c["poster"], [int(w) for w in c.get("poster_widths") or []]
    if not ws:
        return {"src": base, "sets": {}}
    mid = ws[min(1, len(ws) - 1)]
    return {"src": f"{base}-{mid}.jpg", "sets": {ext: ", ".join(f"{base}-{w}.{ext} {w}w" for w in ws) for ext in ("avif", "webp", "jpg")}}


def _picture(p: dict, alt: str, attrs: str = "") -> str:
    img = f'<img class="stage__poster" data-poster src="{esc(p["src"])}"'
    if p["sets"]:
        img += f' srcset="{esc(p["sets"]["jpg"])}" sizes="{SIZES}"'
    img += f' width="1080" height="1920" loading="lazy" decoding="async" draggable="false" alt="{esc(alt)}"{attrs}>'
    if not p["sets"]:
        return img
    return (f'<picture data-poster-wrap><source type="image/avif" srcset="{esc(p["sets"]["avif"])}" sizes="{SIZES}">'
            f'<source type="image/webp" srcset="{esc(p["sets"]["webp"])}" sizes="{SIZES}">{img}</picture>')


def payload(d: dict) -> dict:
    """What the player script reads. Only published cases leave the file."""
    modes = d.get("modes", {})
    out = []
    for c in published(d):
        out.append({
            "id": c["id"], "title": c["title"], "summary": c.get("summary", ""), "mode": modes.get(c.get("mode"), c.get("mode", "")),
            "before": c["before_video"], "after": c["after_video"], "poster": _poster(c), "poster_alt": c.get("poster_alt") or f'Poster frame of the case {c["title"]}.',
            "raw_audio": c.get("raw_audio", ""), "studio_audio": c.get("studio_audio", ""),
            "raw_label": c.get("raw_audio_label") or "RAW", "studio_label": c.get("studio_audio_label") or "STUDIO",
            "duration": float(c["duration_s"]), "credit": c.get("credit", ""),
        })
    return {"ui": d.get("ui", {}), "cases": out}


def _seg(name: str, label_id: str, opts: list[tuple[str, str]], checked: str) -> str:
    btns = "".join(
        f'<button type="button" class="seg__opt" role="radio" aria-checked="{"true" if k == checked else "false"}"'
        f'{"" if k == checked else " tabindex=\"-1\""} data-{name}-opt="{esc(k)}">{esc(v)}</button>' for k, v in opts)
    return f'<div class="seg seg--deck" role="radiogroup" aria-labelledby="{label_id}" data-{name}><span class="seg__thumb" aria-hidden="true"></span>{btns}</div>'


def _head(d: dict) -> str:
    s = d.get("section", {})
    return (f'      <div class="vault__head">\n'
            f'        <h2 class="title" id="vault-title">{esc(s.get("title"))}</h2>\n'
            f'        <p class="body">{esc(s.get("lede"))}</p>\n'
            f'      </div>\n')


def _empty(d: dict) -> str:
    """No published case: a short strip that says what is coming and why it is not there yet. No stand-in device, no stand-in footage."""
    e, s = d.get("empty", {}), d.get("section", {})
    rows = "".join(f'<div><dt>{esc(p.get("term"))}</dt><dd>{esc(p.get("text"))}</dd></div>' for p in e.get("points", []))
    return (
        '    <div class="vault__strip" data-reveal>\n'
        f'      <h2 class="title" id="vault-title">{esc(s.get("title"))}</h2>\n'
        '      <div class="vault__status">\n'
        f'        <p class="vault__state"><span class="pulse" aria-hidden="true"></span>{esc(e.get("status"))}</p>\n'
        f'        <p class="vault__why">{esc(e.get("body"))}</p>\n'
        '      </div>\n'
        f'      <dl class="vault__points">{rows}</dl>\n'
        '    </div>\n')


def _player(d: dict, cases: list[dict]) -> str:
    ui, c = d.get("ui", {}), cases[0]
    p = payload(d)["cases"][0]
    dur = clock(c["duration_s"])
    sound = _seg("sound", "vault-sound-label", [("off", ui.get("sound_off", "")), ("raw", p["raw_label"]), ("studio", p["studio_label"])], "off")
    view = _seg("view", "vault-view-label", [("source", ui.get("source", "")), ("studio", ui.get("studio", ""))], "studio")
    rows = ""
    if len(cases) > 1:
        items = "".join(
            f'<li><button type="button" class="caserow" data-case="{esc(k["id"])}" aria-pressed="{"true" if i == 0 else "false"}">'
            f'<span class="caserow__mode">{esc(d.get("modes", {}).get(k.get("mode"), k.get("mode", "")))}</span>'
            f'<span class="caserow__title">{esc(k["title"])}</span>'
            f'<span class="caserow__time">{clock(k["duration_s"])}</span></button></li>' for i, k in enumerate(cases))
        rows = f'        <ul class="caselist" aria-label="{esc(ui.get("cases_label"))}">{items}</ul>\n'
    play_label = esc(str(ui.get("play_case", "{title}")).replace("{title}", c["title"]))
    data = json.dumps(payload(d), ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    return (
        f'    <div class="vault__grid" data-reveal data-player data-state="idle" data-mode="dual">\n'
        + _head(d) +
        f'      <div class="vault__player">\n'
        f'        <div class="stage" data-stage>\n'
        f'          {_picture(p["poster"], p["poster_alt"])}\n'
        f'          <div class="stage__media" data-media></div>\n'
        f'          <p class="stage__tags" aria-hidden="true"><span class="stagetag" data-tag="source">{esc(ui.get("source"))}</span><span class="stagetag stagetag--on" data-tag="studio">{esc(ui.get("studio"))}</span></p>\n'
        f'          <div class="stage__handle" data-handle role="slider" tabindex="0" aria-label="{esc(ui.get("divider"))}" aria-orientation="horizontal" aria-valuemin="0" aria-valuemax="100" aria-valuenow="50" hidden><span class="stage__grip"><svg width="16" height="16" aria-hidden="true"><use href="#i-drag"/></svg></span></div>\n'
        f'          <button type="button" class="stage__play" data-play tabindex="-1" aria-label="{play_label}"><svg class="stage__playicon" width="20" height="20" aria-hidden="true"><use href="#i-play"/></svg><span class="stage__spin" aria-hidden="true"></span></button>\n'
        f'          <div class="stage__notice" data-notice hidden><p data-msg role="status" aria-live="polite"></p><button type="button" class="btn btn--small btn--ghost" data-retry hidden><span class="btn__label">{esc(ui.get("retry"))}</span></button></div>\n'
        f'        </div>\n'
        f'        <div class="deck">\n'
        f'          <div class="deck__row">\n'
        f'            <button type="button" class="iconbtn" data-toggle aria-label="{esc(ui.get("play"))}"><svg width="16" height="16" aria-hidden="true"><use href="#i-play" data-toggle-icon/></svg></button>\n'
        f'            <input class="scrub" type="range" data-scrub min="0" max="1000" step="1" value="0" aria-label="{esc(ui.get("position"))}" disabled>\n'
        f'            <span class="deck__time" data-time>0:00 / {dur}</span>\n'
        f'          </div>\n'
        f'          <div class="deck__row deck__row--opt" data-view-row hidden>\n'
        f'            <span class="deck__label" id="vault-view-label">{esc(ui.get("picture"))}</span>\n'
        f'            {view}\n'
        f'          </div>\n'
        f'          <div class="deck__row deck__row--opt">\n'
        f'            <span class="deck__label" id="vault-sound-label">{esc(ui.get("sound"))}</span>\n'
        f'            {sound}\n'
        f'          </div>\n'
        f'          <p class="deck__note" data-note hidden>{esc(ui.get("single_stream_note"))}</p>\n'
        f'        </div>\n'
        f'      </div>\n'
        f'      <div class="vault__side">\n'
        f'{rows}'
        f'        <div class="casecard" data-casecard>\n'
        f'          <p class="casecard__mode" data-case-mode>{esc(p["mode"])}</p>\n'
        f'          <h3 class="casecard__title" data-case-title>{esc(c["title"])}</h3>\n'
        f'          <p class="body" data-case-summary>{esc(c.get("summary"))}</p>\n'
        f'          <p class="credit" data-case-credit{"" if c.get("credit") else " hidden"}>{esc(c.get("credit"))}</p>\n'
        f'        </div>\n'
        f'      </div>\n'
        f'      <script type="application/json" data-vault-data>{data}</script>\n'
        f'    </div>\n')


def render(d: dict) -> str:
    cases = published(d)
    return _player(d, cases) if cases else _empty(d)


def _order(page: str, n: int) -> str:
    """With cases the vault follows the first screen; with none, the process comes first and the vault is a short strip after it."""
    marks = {k: (f"<!-- slot:{k}:start -->", f"<!-- slot:{k}:end -->") for k in ("vault", "process")}
    if not all(m in page for pair in marks.values() for m in pair):
        return page
    cut = {k: page[page.index(a):page.index(b) + len(b)] for k, (a, b) in marks.items()}
    start = min(page.index(a) for a, _ in marks.values())
    end = max(page.index(b) + len(b) for _, b in marks.values())
    first, second = ("vault", "process") if n else ("process", "vault")
    return page[:start] + cut[first] + "\n\n" + cut[second] + page[end:]


def stamp(page: str, d: dict) -> str:
    if START not in page or END not in page:
        raise ValueError("index.html has no stamp:vault markers")
    i, j = page.index(START) + len(START), page.index(END)
    n = len(published(d))
    out = page[:i] + "\n" + render(d) + "    " + page[j:]
    # section attributes and the two labels that live outside the stamped block
    import re
    out = re.sub(r'(<section class="section vault" id="vault"[^>]*\bdata-count=")[^"]*(")', lambda m: m.group(1) + str(n) + m.group(2), out)
    nav = esc(d.get("section", {}).get("nav_label") or d.get("section", {}).get("title"))
    # the link to the vault is offered only while there is a case to open
    out = re.sub(r'<a href="#vault" data-vault-nav(?: hidden)?>[^<]*</a>', lambda m: f'<a href="#vault" data-vault-nav{"" if n else " hidden"}>{nav}</a>', out)
    return _order(out, n)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--site", required=True)
    ap.add_argument("--cases", default="")
    a = ap.parse_args(argv)
    site = Path(a.site)
    src = Path(a.cases) if a.cases else site / "data" / "portfolio_cases.json"
    d = json.loads(src.read_text(encoding="utf-8"))
    errs = check(d)
    if errs:
        print("\n".join(errs))
        return 2
    idx = site / "index.html"
    idx.write_text(stamp(idx.read_text(encoding="utf-8"), d), encoding="utf-8", newline="\n")
    if a.cases:
        (site / "data").mkdir(parents=True, exist_ok=True)
        (site / "data" / "portfolio_cases.json").write_text(json.dumps(d, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    print(f"vault stamped: {len(published(d))} published case(s) -> {idx}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
