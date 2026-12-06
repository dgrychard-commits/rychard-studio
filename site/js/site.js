/* RYCHARD STUDIO site. ES module, no build step.
   Data: data/pricing.json (generated from the pricing engine), data/site.json (edited by Douglas), data/showcase.json (written by the
   showcase sync). The HTML already carries the default GBP figures and the Case Vault, stamped at publish time, so nothing shifts when
   this loads. The vault player (js/vault.js) is imported only when the vault comes near the viewport. */

const doc = document;
const reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)");
const STORE_KEY = "rs.currency";

const $ = (sel, ctx) => (ctx || doc).querySelector(sel);
const $$ = (sel, ctx) => Array.from((ctx || doc).querySelectorAll(sel));
const getJSON = (path) => fetch(path, { cache: "no-cache" }).then((r) => { if (!r.ok) throw new Error(path + " " + r.status); return r.json(); });

/* ------------------------------------------------------------------ reveal on scroll (once, short, skipped for reduced motion) */
const revealables = $$("[data-reveal]");
if ("IntersectionObserver" in window && !reduceMotion.matches) {
  const io = new IntersectionObserver((entries) => {
    entries.forEach((e) => {
      if (!e.isIntersecting) return;
      const el = e.target;
      const sibs = $$("[data-reveal]", el.parentElement).filter((x) => x.parentElement === el.parentElement);
      el.style.transitionDelay = Math.min(sibs.indexOf(el), 4) * 50 + "ms";
      el.setAttribute("data-revealed", "");
      io.unobserve(el);
    });
  }, { rootMargin: "0px 0px -8% 0px", threshold: 0.08 });
  revealables.forEach((el) => io.observe(el));
} else {
  revealables.forEach((el) => el.setAttribute("data-revealed", ""));
}

/* ------------------------------------------------------------------ segmented controls (radio groups) */
function moveThumb(group) {
  const on = $('[aria-checked="true"]', group);
  const thumb = $(".seg__thumb", group);
  if (!on || !thumb || !on.offsetWidth) return;
  thumb.style.width = on.offsetWidth + "px";
  thumb.style.transform = "translateX(" + on.offsetLeft + "px)";
  group.setAttribute("data-ready", "");
}
function setChecked(group, btn) {
  if (!group || !btn) return;
  $$('[role="radio"]', group).forEach((b) => {
    const is = b === btn;
    b.setAttribute("aria-checked", is ? "true" : "false");
    b.tabIndex = is ? 0 : -1;
  });
  moveThumb(group);
}
function wireGroup(group, onPick) {
  const opts = $$('[role="radio"]', group);
  opts.forEach((b) => b.addEventListener("click", () => onPick(b)));
  group.addEventListener("keydown", (ev) => {
    const i = opts.indexOf(doc.activeElement);
    if (i < 0) return;
    let n = null;
    if (ev.key === "ArrowRight" || ev.key === "ArrowDown") n = (i + 1) % opts.length;
    else if (ev.key === "ArrowLeft" || ev.key === "ArrowUp") n = (i - 1 + opts.length) % opts.length;
    else if (ev.key === "Home") n = 0;
    else if (ev.key === "End") n = opts.length - 1;
    if (n === null) return;
    ev.preventDefault();
    opts[n].focus();
    onPick(opts[n]);
  });
}
const seg = { moveThumb, setChecked, wireGroup };
const refreshThumbs = () => $$(".seg").forEach(moveThumb);
window.addEventListener("resize", refreshThumbs);
if (doc.fonts && doc.fonts.ready) doc.fonts.ready.then(refreshThumbs);
refreshThumbs();

/* ------------------------------------------------------------------ pricing */
let pricing = null;
const state = { currency: "GBP", level: null };

function fmt(value, cur) {
  try {
    return new Intl.NumberFormat(pricing.locales[cur] || "en-GB", { style: "currency", currency: cur, maximumFractionDigits: 0 }).format(value);
  } catch (e) {
    return (pricing.symbols[cur] || "") + Math.round(value).toLocaleString("en-GB");
  }
}
function parts(value, cur) {
  const text = fmt(value, cur);
  const sym = pricing.symbols[cur] || "";
  return text.indexOf(sym) === 0 ? { cur: sym, num: text.slice(sym.length) } : { cur: "", num: text };
}
const levelData = () => pricing.core8.levels.filter((l) => l.level === state.level)[0] || pricing.core8.levels[0];
function lookup(key) {
  const c = state.currency;
  const p = pricing.pilot.by_currency[c];
  const lv = levelData();
  const k = lv.by_currency[c];
  switch (key) {
    case "pilot.price": return p.price;
    case "pilot.singles_total": return p.singles_total;
    case "pilot.saving": return p.saving;
    case "pilot.delivery_text": return pricing.pilot.delivery_text;
    case "pilot.credit_text": return p.credit_text;
    case "core.monthly": return k.monthly;
    case "core.singles_total": return k.singles_total;
    case "core.single_each": return k.single_each;
    case "core.saving": return k.saving;
    case "core.per_piece": return k.per_piece;
    case "core.includes": return lv.includes;
    case "core.level_name": return lv.label;
    default: {
      const m = /^core\.l(\d+)\.monthly$/.exec(key);                 /* the monthly price of one named level */
      const l = m && pricing.core8.levels.find((x) => x.level === Number(m[1]));
      return l ? l.by_currency[c].monthly : null;
    }
  }
}
function putNum(el, text) {
  /* the thousands separator keeps its own element, as the publish step writes it */
  text.split(",").forEach((b, i) => {
    if (i) { const sep = doc.createElement("i"); sep.className = "sep"; sep.textContent = ","; el.appendChild(sep); }
    el.appendChild(doc.createTextNode(b));
  });
}
function swap(el, apply) {
  /* a quick dip so the eye registers the change; opacity only, no movement */
  const first = !el.hasAttribute("data-live");
  apply();
  el.setAttribute("data-live", "");
  if (first || reduceMotion.matches || !el.animate) return;
  el.animate([{ opacity: 0.3 }, { opacity: 1 }], { duration: 180, easing: "cubic-bezier(0.16, 1, 0.3, 1)" });
}
function renderPrices() {
  if (!pricing) return;
  $$("[data-price]").forEach((el) => {
    const v = lookup(el.getAttribute("data-price"));
    if (v === null || v === undefined) return;
    const text = fmt(v, state.currency);
    if (el.textContent !== text) swap(el, () => { el.textContent = ""; putNum(el, text); }); else el.setAttribute("data-live", "");
  });
  $$("[data-price-rich]").forEach((el) => {
    const v = lookup(el.getAttribute("data-price-rich"));
    if (v === null || v === undefined) return;
    const p = parts(v, state.currency);
    if (el.textContent === p.cur + p.num) { el.setAttribute("data-live", ""); return; }
    swap(el, () => {
      el.textContent = "";
      const s = doc.createElement("span");
      s.className = "price__cur";
      s.textContent = p.cur;
      el.appendChild(s);
      putNum(el, p.num);
    });
  });
  $$("[data-price-text]").forEach((el) => {
    const v = lookup(el.getAttribute("data-price-text"));
    if (typeof v === "string" && v && el.textContent !== v) el.textContent = v;
  });
  /* a comparison only shows when the saving is real */
  $$("[data-compare-line]").forEach((el) => { el.hidden = !(lookup(el.getAttribute("data-compare-line") + ".saving") > 0); });
  const ledger = $(".ledger");
  if (ledger) ledger.hidden = !(lookup("core.saving") > 0);
}
function setCurrency(cur, save) {
  if (!pricing || pricing.currencies.indexOf(cur) < 0) return;
  state.currency = cur;
  $$("[data-currency-switch]").forEach((g) => setChecked(g, $('[data-currency="' + cur + '"]', g)));
  renderPrices();
  if (save) { try { localStorage.setItem(STORE_KEY, cur); } catch (e) { /* private mode */ } }
}
function setLevel(level) {
  state.level = level;
  $$("[data-level-switch]").forEach((g) => setChecked(g, $('[data-level="' + level + '"]', g)));
  renderPrices();
}
$$("[data-currency-switch]").forEach((g) => wireGroup(g, (b) => setCurrency(b.getAttribute("data-currency"), true)));
$$("[data-level-switch]").forEach((g) => wireGroup(g, (b) => setLevel(parseInt(b.getAttribute("data-level"), 10))));

/* the founding intake is stated as a total, and only while the founding offer is open */
function founding(f) {
  const open = !!(f && f.open && f.total > 0);
  $$('[data-block="founding"]').forEach((e) => { e.hidden = !open; });
  if (open) $$("[data-founding-total]").forEach((e) => { e.textContent = String(f.total); });
  tidyNote();
}
function tidyNote() {
  const note = $(".hero__note");
  if (note) note.hidden = $$("[data-block]", note).every((e) => e.hidden);
}

getJSON("data/pricing.json").then((p) => {
  pricing = p;
  state.level = p.core8.default_level;
  let saved = null;
  try { saved = localStorage.getItem(STORE_KEY); } catch (e) { /* ignore */ }
  founding(p.founding);
  setLevel(state.level);
  setCurrency(saved && p.currencies.indexOf(saved) >= 0 ? saved : p.default_currency, false);
}).catch(() => { /* the stamped GBP figures stay on the page */ });

/* ------------------------------------------------------------------ site.json: contact and optional blocks (each shows only when filled) */
getJSON("data/site.json").then((s) => {
  if (s.cta_url) $$("[data-cta]").forEach((a) => { a.href = s.cta_url; });
  if (s.cta_channel) $$("[data-cta-channel]").forEach((e) => { e.textContent = s.cta_channel; });
  if (s.signature) $$("[data-signature]").forEach((e) => { e.textContent = s.signature; });
  const show = (name) => $$('[data-block="' + name + '"]').forEach((e) => { e.hidden = false; });
  if (s.email) { $$("[data-email]").forEach((a) => { a.href = "mailto:" + s.email; a.textContent = s.email; }); show("email"); }
  if (s.booking_url) { $$("[data-booking]").forEach((a) => { a.href = s.booking_url; }); show("booking"); }
  if (s.linkedin_url) { $$("[data-linkedin]").forEach((a) => { a.href = s.linkedin_url; }); show("linkedin"); }
  $$("[data-instagram]").forEach((a) => { if (s.instagram_url) a.href = s.instagram_url; else a.hidden = true; });
  if (s.legal_entity) $$("[data-legal]").forEach((e) => { e.textContent = " (" + s.legal_entity + ")"; });

  if (s.availability && s.availability.text) {
    const text = s.availability.text + (s.availability.updated_on ? " Updated " + s.availability.updated_on + "." : "");
    $$('[data-block="availability"]').forEach((e) => { e.textContent = text; e.hidden = false; });
    tidyNote();
  }
  const clients = (s.clients || []).filter(Boolean);
  if (clients.length) {
    const ul = $('[data-list="clients"]');
    clients.forEach((name) => { const li = doc.createElement("li"); li.textContent = name; ul.appendChild(li); });
    show("clients");
  }
  const quotes = (s.testimonials || []).filter((t) => t && t.quote && t.name);
  if (quotes.length) {
    const box = $('[data-list="testimonials"]');
    quotes.forEach((t) => {
      const fig = doc.createElement("figure"); fig.className = "quote";
      const bq = doc.createElement("blockquote"); bq.textContent = t.quote;
      const cap = doc.createElement("figcaption"); cap.textContent = t.name + (t.role ? ", " + t.role : "");
      fig.appendChild(bq); fig.appendChild(cap); box.appendChild(fig);
    });
    show("testimonials");
  }
}).catch(() => { /* defaults in the HTML stay */ });

/* ------------------------------------------------------------------ hero showcase: an approved video replaces the still */
const hero = $("[data-hero]");
getJSON("data/showcase.json").then((sc) => {
  const h = sc && sc.hero;
  const pslot = $("[data-portrait]");
  if (pslot && sc && sc.portrait) {
    const pim = doc.createElement("img");
    pim.alt = "Portrait of Douglas Rychard"; pim.width = 72; pim.height = 72; pim.loading = "lazy"; pim.decoding = "async";
    pim.src = sc.portrait + "-240.jpg"; pim.srcset = sc.portrait + "-240.jpg 240w, " + sc.portrait + "-480.jpg 480w"; pim.sizes = "72px";
    pim.addEventListener("error", () => { $('[data-block="portrait"]').hidden = true; });
    pslot.appendChild(pim);
    $('[data-block="portrait"]').hidden = false;
  }
  const cap = $("[data-hero-caption]");
  if (cap && h && typeof h.caption === "string") { cap.textContent = h.caption; cap.hidden = !h.caption; }
  if (!hero || !h) return;
  const label = $("[data-hero-status-label]");
  const status = $("[data-hero-status]");
  if (h.state !== "live" || !h.video) {
    if (label) label.textContent = h.status_label || "";
    if (status) status.hidden = !h.status_label;               /* no label, no chip: the caption under the frame says what the picture is */
    return;
  }
  const conn = navigator.connection || {};
  const start = () => {
    const v = doc.createElement("video");
    v.className = "frame__media frame__video";
    v.muted = true; v.loop = true; v.playsInline = true; v.preload = "none";
    v.setAttribute("muted", ""); v.setAttribute("playsinline", "");
    v.setAttribute("aria-label", "Showreel, muted");
    if (h.poster) { const pw = h.poster_widths || [720]; v.poster = h.poster + "-" + pw[Math.min(1, pw.length - 1)] + ".jpg"; }
    v.src = h.video;
    v.addEventListener("playing", () => { hero.setAttribute("data-state", "live"); if (status) status.hidden = true; }, { once: true });
    hero.appendChild(v);
    if (reduceMotion.matches || conn.saveData) {
      v.controls = true;           /* no autoplay: the visitor decides */
      hero.setAttribute("data-state", "ready");
      if (label) label.textContent = "Showreel";
      return;
    }
    const play = () => { const p = v.play(); if (p && p.catch) p.catch(() => { v.controls = true; }); };
    if ("IntersectionObserver" in window) {
      new IntersectionObserver((es) => es.forEach((e) => { if (e.isIntersecting) play(); else v.pause(); }), { threshold: 0.25 }).observe(hero);
    } else play();
  };
  /* the still is the LCP element; the video only starts loading after the page has settled */
  if (doc.readyState === "complete") setTimeout(start, 300); else window.addEventListener("load", () => setTimeout(start, 300));
}).catch(() => { /* the still stays */ });

/* ------------------------------------------------------------------ case vault: the player code loads only when it is about to be needed */
const player = $("[data-player]");
if (player) {
  let mounting = null;
  const mount = () => mounting || (mounting = import("./vault.js").then((m) => m.mount(player, seg)));
  const failed = () => {
    let ui = {};
    try { ui = JSON.parse($("[data-vault-data]", player).textContent).ui || {}; } catch (e) { /* keep empty */ }
    player.setAttribute("data-state", "error");
    $("[data-msg]", player).textContent = ui.error || "";
    $("[data-notice]", player).hidden = false;
  };
  if ("IntersectionObserver" in window) {
    const io = new IntersectionObserver((es) => {
      if (!es.some((e) => e.isIntersecting)) return;
      io.disconnect();
      mount().catch(failed);
    }, { rootMargin: "900px 0px" });
    io.observe(player);
  } else mount().catch(failed);
  /* a press that arrives before the module does still plays */
  player.addEventListener("click", (ev) => {
    if (player.hasAttribute("data-ready") || !ev.target.closest("[data-play], [data-toggle]")) return;
    mount().then((api) => api.play()).catch(failed);
  });
}

/* ------------------------------------------------------------------ small things */
$$("[data-year]").forEach((e) => { e.textContent = String(new Date().getFullYear()); });
