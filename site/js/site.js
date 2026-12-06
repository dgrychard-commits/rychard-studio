/* RYCHARD STUDIO site. Plain JS, no build step.
   Data: data/pricing.json (generated from the pricing engine), data/site.json (edited by Douglas), data/showcase.json (written by the
   showcase sync). The HTML already carries the default GBP figures, stamped at publish time, so nothing shifts when this loads. */
(function () {
  "use strict";

  var doc = document;
  var root = doc.documentElement;
  var reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)");
  var STORE_KEY = "rs.currency";

  function $(sel, ctx) { return (ctx || doc).querySelector(sel); }
  function $$(sel, ctx) { return Array.prototype.slice.call((ctx || doc).querySelectorAll(sel)); }
  function getJSON(path) {
    return fetch(path, { cache: "no-cache" }).then(function (r) {
      if (!r.ok) throw new Error(path + " " + r.status);
      return r.json();
    });
  }

  /* ------------------------------------------------------------------ header */
  var header = $("[data-header]");
  if (header) {
    var onScroll = function () { header.toggleAttribute("data-scrolled", window.scrollY > 8); };
    window.addEventListener("scroll", onScroll, { passive: true });
    onScroll();
  }

  /* ------------------------------------------------------------------ reveal on scroll (once, short, skipped for reduced motion) */
  var revealables = $$("[data-reveal]");
  if ("IntersectionObserver" in window && !reduceMotion.matches) {
    var io = new IntersectionObserver(function (entries) {
      entries.forEach(function (e) {
        if (!e.isIntersecting) return;
        var el = e.target;
        var sibs = $$("[data-reveal]", el.parentElement).filter(function (x) { return x.parentElement === el.parentElement; });
        el.style.transitionDelay = Math.min(sibs.indexOf(el), 4) * 50 + "ms";
        el.setAttribute("data-revealed", "");
        io.unobserve(el);
      });
    }, { rootMargin: "0px 0px -8% 0px", threshold: 0.08 });
    revealables.forEach(function (el) { io.observe(el); });
  } else {
    revealables.forEach(function (el) { el.setAttribute("data-revealed", ""); });
  }

  /* ------------------------------------------------------------------ segmented controls (radio groups) */
  function moveThumb(group) {
    var on = $('[aria-checked="true"]', group);
    var thumb = $(".seg__thumb", group);
    if (!on || !thumb) return;
    thumb.style.width = on.offsetWidth + "px";
    thumb.style.transform = "translateX(" + on.offsetLeft + "px)";
    group.setAttribute("data-ready", "");
  }
  function setChecked(group, btn) {
    $$('[role="radio"]', group).forEach(function (b) {
      var is = b === btn;
      b.setAttribute("aria-checked", is ? "true" : "false");
      b.tabIndex = is ? 0 : -1;
    });
    moveThumb(group);
  }
  function wireGroup(group, onPick) {
    var opts = $$('[role="radio"]', group);
    opts.forEach(function (b) {
      b.addEventListener("click", function () { onPick(b); });
    });
    group.addEventListener("keydown", function (ev) {
      var i = opts.indexOf(doc.activeElement);
      if (i < 0) return;
      var n = null;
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
  function refreshThumbs() { $$(".seg").forEach(moveThumb); }
  window.addEventListener("resize", refreshThumbs);
  if (doc.fonts && doc.fonts.ready) doc.fonts.ready.then(refreshThumbs);
  refreshThumbs();

  /* ------------------------------------------------------------------ pricing */
  var pricing = null;
  var state = { currency: "GBP", level: null };

  function fmt(value, cur) {
    try {
      return new Intl.NumberFormat(pricing.locales[cur] || "en-GB", { style: "currency", currency: cur, maximumFractionDigits: 0 }).format(value);
    } catch (e) {
      return (pricing.symbols[cur] || "") + Math.round(value).toLocaleString("en-GB");
    }
  }
  function parts(value, cur) {
    var text = fmt(value, cur);
    var sym = pricing.symbols[cur] || "";
    return text.indexOf(sym) === 0 ? { cur: sym, num: text.slice(sym.length) } : { cur: "", num: text };
  }
  function levelData() {
    var lv = pricing.core8.levels.filter(function (l) { return l.level === state.level; })[0] || pricing.core8.levels[0];
    return lv;
  }
  function lookup(key) {
    var c = state.currency;
    var p = pricing.pilot.by_currency[c];
    var lv = levelData();
    var k = lv.by_currency[c];
    switch (key) {
      case "pilot.price": return p.price;
      case "pilot.singles_total": return p.singles_total;
      case "pilot.saving": return p.saving;
      case "pilot.offer_text": return p.offer_text;
      case "core.monthly": return k.monthly;
      case "core.singles_total": return k.singles_total;
      case "core.single_each": return k.single_each;
      case "core.saving": return k.saving;
      case "core.per_piece": return k.per_piece;
      case "core.includes": return lv.includes;
      default: return null;
    }
  }
  function putNum(el, text) {
    /* thousands separator gets its own element so the wide monospace comma can be tightened */
    var bits = text.split(",");
    bits.forEach(function (b, i) {
      if (i) { var sep = doc.createElement("i"); sep.className = "sep"; sep.textContent = ","; el.appendChild(sep); }
      el.appendChild(doc.createTextNode(b));
    });
  }
  function swap(el, apply) {
    /* quick dip so the eye registers the change; no movement */
    if (reduceMotion.matches || !el.animate || !el.hasAttribute("data-live")) { apply(); el.setAttribute("data-live", ""); return; }
    apply();
    el.animate([{ opacity: 0.35, filter: "blur(2px)" }, { opacity: 1, filter: "blur(0)" }], { duration: 180, easing: "cubic-bezier(0.16, 1, 0.3, 1)" });
  }
  function renderPrices() {
    if (!pricing) return;
    $$("[data-price]").forEach(function (el) {
      var v = lookup(el.getAttribute("data-price"));
      if (v === null || v === undefined) return;
      var text = fmt(v, state.currency);
      if (el.textContent !== text) swap(el, function () { el.textContent = ""; putNum(el, text); }); else el.setAttribute("data-live", "");
    });
    $$("[data-price-rich]").forEach(function (el) {
      var v = lookup(el.getAttribute("data-price-rich"));
      if (v === null || v === undefined) return;
      var p = parts(v, state.currency);
      if (el.textContent === p.cur + p.num) { el.setAttribute("data-live", ""); return; }
      swap(el, function () {
        el.textContent = "";
        var s = doc.createElement("span");
        s.className = "price__cur";
        s.textContent = p.cur;
        el.appendChild(s);
        putNum(el, p.num);
      });
    });
    $$("[data-price-text]").forEach(function (el) {
      var v = lookup(el.getAttribute("data-price-text"));
      if (typeof v === "string" && el.textContent !== v) el.textContent = v;
    });
    /* a comparison only shows when the saving is real */
    $$("[data-compare-line]").forEach(function (el) {
      el.hidden = !(lookup(el.getAttribute("data-compare-line") + ".saving") > 0);
    });
    var ledger = $(".ledger");
    if (ledger) ledger.hidden = !(lookup("core.saving") > 0);
  }
  function setCurrency(cur, save) {
    if (!pricing || pricing.currencies.indexOf(cur) < 0) return;
    state.currency = cur;
    $$("[data-currency-switch]").forEach(function (g) {
      var b = $('[data-currency="' + cur + '"]', g);
      if (b) setChecked(g, b);
    });
    renderPrices();
    if (save) { try { localStorage.setItem(STORE_KEY, cur); } catch (e) { /* private mode */ } }
  }
  function setLevel(level) {
    state.level = level;
    $$("[data-level-switch]").forEach(function (g) {
      var b = $('[data-level="' + level + '"]', g);
      if (b) setChecked(g, b);
    });
    renderPrices();
  }

  $$("[data-currency-switch]").forEach(function (g) {
    wireGroup(g, function (b) { setCurrency(b.getAttribute("data-currency"), true); });
  });
  $$("[data-level-switch]").forEach(function (g) {
    wireGroup(g, function (b) { setLevel(parseInt(b.getAttribute("data-level"), 10)); });
  });

  getJSON("data/pricing.json").then(function (p) {
    pricing = p;
    state.level = p.core8.default_level;
    var saved = null;
    try { saved = localStorage.getItem(STORE_KEY); } catch (e) { /* ignore */ }
    setLevel(state.level);
    setCurrency(saved && p.currencies.indexOf(saved) >= 0 ? saved : p.default_currency, false);
  }).catch(function () { /* the stamped GBP figures stay on the page */ });

  /* ------------------------------------------------------------------ site.json: contact and optional blocks */
  getJSON("data/site.json").then(function (s) {
    if (s.cta_url) $$("[data-cta]").forEach(function (a) { a.href = s.cta_url; });
    if (s.cta_channel) $$("[data-cta-channel]").forEach(function (e) { e.textContent = s.cta_channel; });
    if (s.signature) $$("[data-signature]").forEach(function (e) { e.textContent = s.signature; });
    var mail = $("[data-email]");
    if (mail && s.email) { mail.href = "mailto:" + s.email; mail.textContent = "or email " + s.email; mail.hidden = false; }
    var ig = $("[data-instagram]");
    if (ig) { if (s.instagram_url) ig.href = s.instagram_url; else ig.hidden = true; }
    var li = $("[data-linkedin]");
    if (li && s.linkedin_url) { li.href = s.linkedin_url; li.hidden = false; }
    var op = $("[data-block=\"operation\"]");
    if (op && s.operation) { var ope = $("[data-operation]", op); if (ope) ope.textContent = s.operation; op.hidden = false; } else if (op) op.hidden = true;
    var legal = $("[data-legal]");
    if (legal && s.legal_entity) legal.textContent = " (" + s.legal_entity + ")";

    var av = $('[data-block="availability"]');
    if (av && s.availability && s.availability.text) {
      av.textContent = s.availability.text.replace(/\.$/, "") + (s.availability.updated_on ? ". Updated " + s.availability.updated_on + "." : ".");
      av.hidden = false;
    }
    var clients = (s.clients || []).filter(Boolean);
    if (clients.length) {
      var ul = $('[data-list="clients"]');
      clients.forEach(function (name) { var li2 = doc.createElement("li"); li2.textContent = name; ul.appendChild(li2); });
      $('[data-block="clients"]').hidden = false;
    }
    var quotes = (s.testimonials || []).filter(function (t) { return t && t.quote && t.name; });
    if (quotes.length) {
      var box = $('[data-list="testimonials"]');
      quotes.forEach(function (t) {
        var fig = doc.createElement("figure"); fig.className = "quote";
        var bq = doc.createElement("blockquote"); bq.textContent = t.quote;
        var cap = doc.createElement("figcaption"); cap.textContent = t.name + (t.role ? ", " + t.role : "");
        fig.appendChild(bq); fig.appendChild(cap); box.appendChild(fig);
      });
      $('[data-block="testimonials"]').hidden = false;
    }
  }).catch(function () { /* defaults in the HTML stay */ });

  /* ------------------------------------------------------------------ hero showcase: approved video replaces the still */
  var hero = $("[data-hero]");
  getJSON("data/showcase.json").then(function (sc) {
    var h = sc && sc.hero;
    var pslot = $("[data-portrait]");
    if (pslot && sc && sc.portrait) {
      var pim = doc.createElement("img");
      pim.alt = "Portrait of Douglas Rychard"; pim.width = 72; pim.height = 72; pim.loading = "lazy"; pim.decoding = "async";
      pim.src = sc.portrait + "-240.jpg"; pim.srcset = sc.portrait + "-240.jpg 240w, " + sc.portrait + "-480.jpg 480w"; pim.sizes = "72px";
      pim.addEventListener("error", function () { $('[data-block="portrait"]').hidden = true; });
      pslot.appendChild(pim);
      $('[data-block="portrait"]').hidden = false;
    }
    var cap = $("[data-hero-caption]");
    if (cap && h && typeof h.caption === "string") { cap.textContent = h.caption; cap.hidden = !h.caption; }
    if (!hero || !h) return;
    var label = $("[data-hero-status-label]");
    if (h.state !== "live" || !h.video) {
      if (label && h.status_label) label.textContent = h.status_label;
      return;
    }
    var status = $("[data-hero-status]");
    var conn = navigator.connection || {};
    var start = function () {
      var v = doc.createElement("video");
      v.className = "frame__media frame__video";
      v.muted = true; v.loop = true; v.playsInline = true; v.preload = "none";
      v.setAttribute("muted", ""); v.setAttribute("playsinline", "");
      v.setAttribute("aria-label", "Showreel, muted");
      if (h.poster) { var pw = h.poster_widths || [720]; v.poster = h.poster + "-" + pw[Math.min(1, pw.length - 1)] + ".jpg"; }
      v.src = h.video;
      v.addEventListener("playing", function () {
        hero.setAttribute("data-state", "live");
        if (status) status.hidden = true;
      }, { once: true });
      hero.appendChild(v);
      if (reduceMotion.matches || conn.saveData) {
        v.controls = true;           /* no autoplay: the visitor decides */
        hero.setAttribute("data-state", "ready");
        if (label) label.textContent = "Showreel";
        return;
      }
      var play = function () { var p = v.play(); if (p && p.catch) p.catch(function () { v.controls = true; }); };
      if ("IntersectionObserver" in window) {
        new IntersectionObserver(function (es) {
          es.forEach(function (e) { if (e.isIntersecting) play(); else v.pause(); });
        }, { threshold: 0.25 }).observe(hero);
      } else play();
    };
    /* the still is the LCP element; the video only starts loading after the page has settled */
    if (doc.readyState === "complete") setTimeout(start, 300); else window.addEventListener("load", function () { setTimeout(start, 300); });
  }).catch(function () { /* still stays */ });

  /* ------------------------------------------------------------------ before / after slider */
  function initCompare(cmp) {
    var src = $("[data-compare-source]", cmp);
    var handle = $("[data-compare-handle]", cmp);
    var legend = cmp.parentElement ? $$("[data-side]", cmp.parentElement) : [];
    var pos = parseFloat(handle.getAttribute("aria-valuenow")) || 34;
    var frame = 0;
    var grabOffset = 0;
    var dragging = false;

    function paint() {
      frame = 0;
      src.style.clipPath = "inset(0 " + (100 - pos) + "% 0 0)";
      handle.style.left = pos + "%";
      var r = Math.round(pos);
      handle.setAttribute("aria-valuenow", String(r));
      handle.setAttribute("aria-valuetext", r + "% source footage, " + (100 - r) + "% studio direction");
      legend.forEach(function (t) {
        var isSource = t.getAttribute("data-side") === "source";
        t.classList.toggle("tag--on", isSource ? pos >= 50 : pos < 50);
      });
    }
    function set(v, now) {
      pos = Math.max(0, Math.min(100, v));
      if (now) { if (frame) cancelAnimationFrame(frame); paint(); return; }
      if (!frame) frame = requestAnimationFrame(paint);
    }
    function fromPointer(ev) {
      var rect = cmp.getBoundingClientRect();
      return ((ev.clientX - grabOffset - rect.left) / rect.width) * 100;
    }

    cmp.addEventListener("pointerdown", function (ev) {
      if (ev.button !== undefined && ev.button !== 0) return;
      if (dragging) return;                      /* ignore a second finger */
      dragging = true;
      cmp.setAttribute("data-dragging", "");
      var hr = handle.getBoundingClientRect();
      var onHandle = ev.target === handle || handle.contains(ev.target);
      grabOffset = onHandle ? ev.clientX - (hr.left + hr.width / 2) : 0;   /* keep the handle under the finger where it was grabbed */
      try { cmp.setPointerCapture(ev.pointerId); } catch (e) { /* older browsers */ }
      set(fromPointer(ev), true);
      if (ev.pointerType === "mouse") ev.preventDefault();
    });
    cmp.addEventListener("pointermove", function (ev) { if (dragging) set(fromPointer(ev)); });
    function end() { dragging = false; cmp.removeAttribute("data-dragging"); }
    cmp.addEventListener("pointerup", end);
    cmp.addEventListener("pointercancel", end);
    cmp.addEventListener("lostpointercapture", end);

    handle.addEventListener("keydown", function (ev) {
      var step = ev.shiftKey ? 10 : 2;
      var v = null;
      if (ev.key === "ArrowLeft" || ev.key === "ArrowDown") v = pos - step;
      else if (ev.key === "ArrowRight" || ev.key === "ArrowUp") v = pos + step;
      else if (ev.key === "PageDown") v = pos - 10;
      else if (ev.key === "PageUp") v = pos + 10;
      else if (ev.key === "Home") v = 0;
      else if (ev.key === "End") v = 100;
      if (v === null) return;
      ev.preventDefault();
      set(v, true);                                /* keyboard: instant, no animation */
    });

    paint();

    /* one short hint that the divider moves, the first time it comes into view */
    if ("IntersectionObserver" in window && !reduceMotion.matches) {
      var hinted = false;
      var hintIO = new IntersectionObserver(function (es) {
        es.forEach(function (e) {
          if (!e.isIntersecting || hinted) return;
          hinted = true;
          hintIO.disconnect();
          var base = pos, t0 = null, dur = 900;
          var tick = function (ts) {
            if (dragging || doc.activeElement === handle) return;
            if (t0 === null) t0 = ts;
            var k = Math.min(1, (ts - t0) / dur);
            var e = k < 0.5 ? 4 * k * k * k : 1 - Math.pow(-2 * k + 2, 3) / 2;   /* out and back, no jump */
            set(base + 14 * Math.sin(Math.PI * e), true);
            if (k < 1) requestAnimationFrame(tick); else set(base, true);
          };
          setTimeout(function () { requestAnimationFrame(tick); }, 260);
        });
      }, { threshold: 0.55 });
      hintIO.observe(cmp);
    }
  }
  $$("[data-compare]").forEach(initCompare);
  window.RS = { initCompare: initCompare };

  /* ------------------------------------------------------------------ small things */
  $$("[data-year]").forEach(function (e) { e.textContent = String(new Date().getFullYear()); });
})();
