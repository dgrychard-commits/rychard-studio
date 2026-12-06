/* Case Vault player. Loaded on demand by site.js when the vault comes near the viewport.

   Two ways to play a case, chosen per device:
   dual  two <video> elements stacked and kept in sync; the source one is clipped by the divider. Exactly one element carries sound.
   ab    one picture at a time (SOURCE or STUDIO), switched at the same timecode. Used on iPhone and iPad, where two videos playing
         together with one audible is not reliable, and as a live fallback when the browser pauses one of the two.

   Everything shown (titles, labels, messages) comes from the JSON block stamped into the page from data/portfolio_cases.json. */

const SYNC_HARD = 0.05;      /* s: a paused picture further than this from the clock is seated before it plays */
const SYNC_SEAT = 0.4;       /* s: a playing picture is only re-seated beyond this; a seek costs more time than it saves on small gaps */
const SYNC_SOFT = 0.012;     /* s: beyond this the silent picture changes speed until it is back in step */
const LOAD_TIMEOUT = 15000;
const HAS_RVFC = "requestVideoFrameCallback" in HTMLVideoElement.prototype;

function pickMode() {
  const q = new URLSearchParams(location.search).get("player");
  if (q === "ab" || q === "dual") return q;
  const ua = navigator.userAgent || "";
  const ios = /iP(hone|od|ad)/.test(ua) || (navigator.platform === "MacIntel" && navigator.maxTouchPoints > 1);
  return ios ? "ab" : "dual";
}
const clock = (s) => { s = Math.max(0, Math.round(s || 0)); return Math.floor(s / 60) + ":" + String(s % 60).padStart(2, "0"); };
const fill = (tpl, map) => String(tpl || "").replace(/\{(\w+)\}/g, (_, k) => (k in map ? map[k] : ""));

export function mount(root, seg) {
  const $ = (s) => root.querySelector(s);
  const data = JSON.parse($("[data-vault-data]").textContent);
  const ui = data.ui || {};
  const el = {
    deck: $(".deck"), stage: $("[data-stage]"), media: $("[data-media]"), handle: $("[data-handle]"), play: $("[data-play]"), toggle: $("[data-toggle]"),
    toggleIcon: $("[data-toggle-icon]"), playIcon: $("[data-play] use"), scrub: $("[data-scrub]"), time: $("[data-time]"), sound: $("[data-sound]"),
    view: $("[data-view]"), viewRow: $("[data-view-row]"), note: $("[data-note]"), notice: $("[data-notice]"), msg: $("[data-msg]"), retry: $("[data-retry]"),
    tagSource: $('[data-tag="source"]'), tagStudio: $('[data-tag="studio"]'),
  };
  let mode = pickMode();
  let item = data.cases[0];
  let state = "idle";
  let sound = "off";            /* off | raw | studio */
  let view = "studio";          /* ab mode: which picture is on screen */
  let pos = 50;                 /* dual mode: % of the frame showing the source */
  let m = null;                 /* media of the current case, built on first play */
  let wantPlay = false, scrubbing = false, loadTimer = 0, kicks = 0, lastUi = 0, raf = 0, gen = 0;

  /* ------------------------------------------------------------------ state */
  function setState(s, message) {
    state = s;
    root.setAttribute("data-state", s);
    const busy = s === "loading";
    el.msg.textContent = busy ? ui.loading || "" : s === "error" ? message || ui.error || "" : "";
    el.notice.hidden = s !== "error";
    el.retry.hidden = s !== "error";
    const label = s === "playing" ? ui.pause : s === "ended" ? ui.replay : ui.play;
    el.toggle.setAttribute("aria-label", label || "");
    el.toggleIcon.setAttribute("href", s === "playing" ? "#i-pause" : s === "ended" ? "#i-replay" : "#i-play");
    el.playIcon.setAttribute("href", s === "ended" ? "#i-replay" : "#i-play");
    el.play.setAttribute("aria-label", s === "ended" ? ui.replay || "" : fill(ui.play_case, { title: item.title }));
    const live = s === "playing" || s === "paused" || s === "ended";
    const big = s === "idle" || s === "loading";                         /* one play control at a time: the large one before the case starts, the small one after */
    const held = document.activeElement === el.play;
    el.toggle.hidden = big;
    el.retry.hidden = s !== "error";
    if (!big && held) (s === "error" ? el.retry : el.toggle).focus({ preventScroll: true });
    el.play.hidden = !big;
    if (el.deck) el.deck.inert = s === "error";                           /* nothing in the deck can act on a case that did not load */
    el.handle.hidden = !(live && mode === "dual");
    el.scrub.disabled = !live;
    root.toggleAttribute("data-live", live);
    paintTags();
  }
  function applyMode() {
    root.setAttribute("data-mode", mode);
    el.viewRow.hidden = mode !== "ab";
    el.note.hidden = mode !== "ab";
    if (mode === "ab") seg.setChecked(el.view, el.view.querySelector('[data-view-opt="' + view + '"]'));
  }

  /* ------------------------------------------------------------------ media */
  function video(side, src) {
    const v = document.createElement("video");
    v.muted = true; v.playsInline = true; v.preload = "none"; v.tabIndex = -1;
    v.setAttribute("muted", ""); v.setAttribute("playsinline", ""); v.setAttribute("aria-hidden", "true");
    v.setAttribute("data-side", side); v.disablePictureInPicture = true; v.disableRemotePlayback = true;
    v.src = src;
    return v;
  }
  function build() {
    const source = video("source", item.before), studio = video("studio", item.after);
    const sep = mode === "dual";                       /* separate audio files are only used when two elements can run together */
    const raw = sep && item.raw_audio ? new Audio(item.raw_audio) : source;
    const master = sep && item.studio_audio ? new Audio(item.studio_audio) : studio;
    [raw, master].forEach((a) => { if (a.tagName === "AUDIO") { a.preload = "none"; a.muted = true; } });
    m = { source, studio, carrier: { raw, studio: master }, all: [...new Set([studio, source, raw, master])], ready: new Set() };
    m.all.forEach((e) => {
      e.addEventListener("error", () => fail());
      e.addEventListener("playing", () => { m && m.ready.add(e); settle(); });
      e.addEventListener("pause", () => onSystemPause(e));
      e.addEventListener("waiting", () => { if (m && state === "playing" && e === clockOf()) root.setAttribute("data-buffering", ""); });
      e.addEventListener("ended", () => { if (m && (e === clockOf() || e === m.studio)) finish(); });
    });
    el.media.append(studio, source);
    paint();
    applySound();
    applyView();
  }
  function teardown() {
    clearTimeout(loadTimer);
    cancelAnimationFrame(raf);
    if (!m) return;
    m.all.forEach((e) => { try { e.pause(); e.removeAttribute("src"); e.load(); } catch (_) { /* already gone */ } });
    el.media.textContent = "";
    m = null;
  }
  /* who plays in the current mode, and who is the clock (the audible element when there is one: it is never nudged) */
  function active() { return mode === "dual" ? m.all : [view === "source" ? m.source : m.studio]; }
  function clockOf() {
    if (mode === "ab") return view === "source" ? m.source : m.studio;
    return sound === "raw" ? m.carrier.raw : sound === "studio" ? m.carrier.studio : m.studio;
  }
  function applySound() {
    if (!m) return;
    const audible = mode === "ab" ? (sound === "off" ? null : clockOf()) : sound === "off" ? null : m.carrier[sound];
    m.all.forEach((e) => { e.muted = e !== audible; });
  }
  function applyView() {
    if (!m) return;
    const ab = mode === "ab";
    m.source.style.clipPath = ab ? "none" : "inset(0 " + (100 - pos) + "% 0 0)";
    m.source.style.opacity = ab && view !== "source" ? "0" : "1";
    paintTags();
  }

  /* ------------------------------------------------------------------ transport */
  function play() {
    if (state === "loading") return;
    if (!m) build();
    if (state === "ended") seek(0);
    wantPlay = true; kicks = 0;
    if (state === "idle" || state === "error") {
      setState("loading");
      clearTimeout(loadTimer);
      loadTimer = setTimeout(() => { if (state === "loading") fail(); }, LOAD_TIMEOUT);
    }
    const t = clockOf().currentTime;
    active().forEach((e) => {
      if (Math.abs(e.currentTime - t) > SYNC_HARD) { try { e.currentTime = t; } catch (_) { /* not seekable yet */ } }
      const p = e.play();
      if (p && p.catch) p.catch((err) => { if (err && err.name === "NotAllowedError" && !e.muted) { sound = "off"; syncSoundUi(); applySound(); e.play().catch(() => fail()); } else if (err && err.name !== "AbortError") fail(); });
    });
  }
  function pause() {
    wantPlay = false;
    if (!m) return;
    m.all.forEach((e) => e.pause());
    if (state === "playing") setState("paused");
  }
  function settle() {
    if (!m || !wantPlay) return;
    if (!active().every((e) => m.ready.has(e) && !e.paused)) return;
    clearTimeout(loadTimer);
    root.removeAttribute("data-buffering");
    if (state !== "playing") { setState("playing"); startLoop(); }
  }
  function finish() {
    if (state === "ended" || !m) return;
    wantPlay = false;
    m.all.forEach((e) => e.pause());
    setState("ended");
    paintTime(item.duration);
  }
  function fail() {
    if (state === "error") return;
    wantPlay = false;
    teardown();
    setState("error");
  }
  function seek(t) {
    if (!m) return;
    const dur = clockOf().duration || item.duration;
    t = Math.max(0, Math.min(dur - 0.05, t));
    m.all.forEach((e) => { try { e.currentTime = t; } catch (_) { /* not seekable yet */ } });
    paintTime(t);
  }
  /* The browser paused one element on its own (typical when it refuses two videos at once): try once, then fall back to one picture at a time. */
  function onSystemPause(e) {
    if (!m || !wantPlay || state !== "playing" || document.hidden || e.ended || mode !== "dual") return;
    kicks += 1;
    if (kicks > 2) { downgrade(); return; }
    const p = e.play(); if (p && p.catch) p.catch(() => downgrade());
  }
  function downgrade() {
    if (mode === "ab" || !m) return;
    const t = clockOf().currentTime;
    mode = "ab"; view = sound === "raw" ? "source" : "studio";
    m.all.forEach((e) => { if (e.tagName === "AUDIO") e.pause(); });
    m.carrier = { raw: m.source, studio: m.studio };
    applyMode(); applyView(); applySound();
    (view === "source" ? m.studio : m.source).pause();
    const v = clockOf(); try { v.currentTime = t; } catch (_) { /* keeps its own time */ }
    setState(state);
    if (wantPlay) { const p = v.play(); if (p && p.catch) p.catch(() => fail()); }
    startLoop();
  }

  /* ------------------------------------------------------------------ sync and clock read-out */
  /* One loop at a time. It rides the frames of the picture on screen, so it is restarted whenever that picture changes. */
  function startLoop() { gen += 1; loop(gen); }
  function loop(g) {
    if (g !== gen || !m || state !== "playing") return;
    const c = clockOf(), t = c.currentTime, now = performance.now();
    if (c.playbackRate !== 1) c.playbackRate = 1;                  /* the clock always runs at true speed, also when it was the follower a moment ago */
    if (mode === "dual" && !scrubbing) {
      m.all.forEach((e) => {
        if (e === c || e.seeking) return;
        const d = e.currentTime - t;
        if (Math.abs(d) > SYNC_SEAT && now - (e._seated || 0) > 800) { e._seated = now; e.playbackRate = 1; try { e.currentTime = t; } catch (_) { /* not seekable yet */ } }
        else if (Math.abs(d) > SYNC_SOFT && e.muted) e.playbackRate = 1 - Math.max(-0.25, Math.min(0.25, d * 2.5));   /* proportional: a tenth of a second is gone in about one second, with no seek */
        else if (e.playbackRate !== 1) e.playbackRate = 1;
      });
    }
    if (now - lastUi > 200 && !scrubbing) { lastUi = now; paintTime(t); }
    const v = mode === "ab" ? c : m.studio;
    if (HAS_RVFC && v.tagName === "VIDEO") v.requestVideoFrameCallback(() => loop(g)); else raf = requestAnimationFrame(() => loop(g));
  }
  function paintTime(t) {
    const dur = (m && clockOf().duration) || item.duration;
    const p = dur ? Math.min(1, t / dur) : 0;
    el.scrub.value = String(Math.round(p * 1000));
    el.scrub.style.setProperty("--p", (p * 100).toFixed(2) + "%");
    el.scrub.setAttribute("aria-valuetext", clock(t) + " / " + clock(dur));
    el.time.textContent = clock(t) + " / " + clock(dur);
  }

  /* ------------------------------------------------------------------ divider */
  function paint() {
    el.handle.style.left = pos + "%";
    const r = Math.round(pos);
    el.handle.setAttribute("aria-valuenow", String(r));
    el.handle.setAttribute("aria-valuetext", fill(ui.divider_value, { source: r, studio: 100 - r }));
    if (m && mode === "dual") m.source.style.clipPath = "inset(0 " + (100 - pos) + "% 0 0)";
    paintTags();
  }
  function paintTags() {
    const live = state === "playing" || state === "paused" || state === "ended";
    const showSource = live && (mode === "dual" ? pos > 14 : view === "source");
    const showStudio = live && (mode === "dual" ? pos < 86 : view === "studio");
    el.tagSource.style.opacity = showSource ? "1" : "0";
    el.tagStudio.style.opacity = showStudio ? "1" : "0";
  }
  function setPos(v) { pos = Math.max(0, Math.min(100, v)); paint(); }

  let drag = null;
  el.stage.addEventListener("pointerdown", (ev) => {
    if (drag || (ev.button !== undefined && ev.button !== 0)) return;
    if (ev.target.closest("button")) return;
    const live = state === "playing" || state === "paused";
    if (!live) return;
    const onHandle = !!ev.target.closest("[data-handle]");
    drag = { id: ev.pointerId, x: ev.clientX, start: pos, moved: onHandle, width: el.stage.getBoundingClientRect().width, onHandle };
    try { el.stage.setPointerCapture(ev.pointerId); } catch (_) { /* older browsers */ }
    if (onHandle) root.setAttribute("data-dragging", "");
    if (ev.pointerType === "mouse") ev.preventDefault();
  });
  el.stage.addEventListener("pointermove", (ev) => {
    if (!drag || ev.pointerId !== drag.id || mode !== "dual") return;
    const dx = ev.clientX - drag.x;
    if (!drag.moved && Math.abs(dx) < 6) return;                 /* a tap is not a drag */
    if (!drag.moved) { drag.moved = true; drag.x = ev.clientX; root.setAttribute("data-dragging", ""); return; }
    setPos(drag.start + (dx / drag.width) * 100);                /* 1:1 with the finger, from wherever it was grabbed */
  });
  function endDrag(ev) {
    if (!drag || (ev && ev.pointerId !== drag.id)) return;
    const tap = !drag.moved && ev && ev.type === "pointerup";
    drag = null;
    root.removeAttribute("data-dragging");
    if (tap) { if (state === "playing") pause(); else play(); }  /* tap on the picture: play or pause */
  }
  el.stage.addEventListener("pointerup", endDrag);
  el.stage.addEventListener("pointercancel", endDrag);
  el.stage.addEventListener("lostpointercapture", endDrag);
  el.handle.addEventListener("keydown", (ev) => {
    const step = ev.shiftKey ? 10 : 2;
    let v = null;
    if (ev.key === "ArrowLeft" || ev.key === "ArrowDown") v = pos - step;
    else if (ev.key === "ArrowRight" || ev.key === "ArrowUp") v = pos + step;
    else if (ev.key === "PageDown") v = pos - 10;
    else if (ev.key === "PageUp") v = pos + 10;
    else if (ev.key === "Home") v = 0;
    else if (ev.key === "End") v = 100;
    if (v === null) return;
    ev.preventDefault();
    setPos(v);                                                    /* keyboard: instant, no animation */
  });

  /* ------------------------------------------------------------------ controls */
  el.play.addEventListener("click", play);
  el.toggle.addEventListener("click", () => { if (state === "playing") pause(); else play(); });
  el.retry.addEventListener("click", () => { setState("idle"); play(); });
  el.scrub.addEventListener("pointerdown", () => { scrubbing = true; });
  el.scrub.addEventListener("input", () => {
    scrubbing = true;
    const dur = (m && clockOf().duration) || item.duration;
    const t = (Number(el.scrub.value) / 1000) * dur;
    if (state === "ended") setState("paused");
    seek(t);
  });
  el.scrub.addEventListener("change", () => { scrubbing = false; });
  ["pointerup", "pointercancel", "blur"].forEach((n) => el.scrub.addEventListener(n, () => { scrubbing = false; }));

  function syncSoundUi() { seg.setChecked(el.sound, el.sound.querySelector('[data-sound-opt="' + sound + '"]')); }
  function setSound(next) {
    if (!["off", "raw", "studio"].includes(next)) return;
    const before = m ? clockOf().currentTime : 0;
    sound = next;
    syncSoundUi();
    if (mode === "ab" && next !== "off") { setView(next === "raw" ? "source" : "studio", true); return; }
    if (!m) return;
    const c = clockOf();                                           /* the new audible element becomes the clock: seat it first */
    if (Math.abs(c.currentTime - before) > SYNC_SEAT) { try { c.currentTime = before; } catch (_) { /* keeps its own time */ } }   /* never seek the side that is about to be heard for a gap nobody can hear */
    applySound();
  }
  function setView(next, fromSound) {
    if (next !== "source" && next !== "studio") return;
    const prev = m ? clockOf() : null;
    const t = prev ? prev.currentTime : 0;
    view = next;
    seg.setChecked(el.view, el.view.querySelector('[data-view-opt="' + view + '"]'));
    if (!fromSound && sound !== "off") { sound = view === "source" ? "raw" : "studio"; syncSoundUi(); }
    if (!m) return;
    const now = clockOf();
    if (now !== prev) {
      try { now.currentTime = t; } catch (_) { /* seated again once it can seek */ }
      applySound();
      if (wantPlay) {
        m.ready.delete(now);
        const swap = () => { if (prev && m && clockOf() === now) { prev.pause(); applyView(); settle(); startLoop(); } };
        now.addEventListener("playing", swap, { once: true });
        const p = now.play(); if (p && p.catch) p.catch(() => fail());
      } else { prev.pause(); applyView(); }
    } else { applySound(); applyView(); }
  }
  seg.wireGroup(el.sound, (b) => setSound(b.getAttribute("data-sound-opt")));
  seg.wireGroup(el.view, (b) => setView(b.getAttribute("data-view-opt"), false));

  /* ------------------------------------------------------------------ case index */
  const rows = [...root.querySelectorAll("[data-case]")];
  function show(id) {
    const next = data.cases.find((c) => c.id === id);
    if (!next || next === item) return;
    teardown();
    item = next; wantPlay = false; pos = 50; view = "studio";
    if (mode === "ab") seg.setChecked(el.view, el.view.querySelector('[data-view-opt="studio"]'));
    rows.forEach((r) => r.setAttribute("aria-pressed", r.getAttribute("data-case") === id ? "true" : "false"));
    const img = $("[data-poster]"), wrap = $("[data-poster-wrap]");
    if (wrap) wrap.querySelectorAll("source").forEach((s) => { const k = s.type.split("/")[1]; if (item.poster.sets[k]) s.srcset = item.poster.sets[k]; else s.remove(); });
    if (item.poster.sets && item.poster.sets.jpg) img.srcset = item.poster.sets.jpg; else img.removeAttribute("srcset");
    img.src = item.poster.src; img.alt = item.poster_alt;
    $("[data-case-mode]").textContent = item.mode;
    $("[data-case-title]").textContent = item.title;
    $("[data-case-summary]").textContent = item.summary;
    const cr = $("[data-case-credit]"); cr.textContent = item.credit; cr.hidden = !item.credit;
    el.sound.querySelector('[data-sound-opt="raw"]').textContent = item.raw_label;
    el.sound.querySelector('[data-sound-opt="studio"]').textContent = item.studio_label;
    sound = "off"; syncSoundUi(); seg.moveThumb(el.sound);
    paint(); setState("idle"); paintTime(0);
    const r = el.stage.getBoundingClientRect();
    if (r.top < 72 || r.bottom > innerHeight) el.stage.scrollIntoView({ block: "nearest", behavior: "auto" });
  }
  rows.forEach((r) => r.addEventListener("click", () => show(r.getAttribute("data-case"))));

  /* ------------------------------------------------------------------ good manners: never play unseen */
  document.addEventListener("visibilitychange", () => { if (document.hidden && state === "playing") pause(); });
  if ("IntersectionObserver" in window) {
    new IntersectionObserver((es) => es.forEach((e) => { if (!e.isIntersecting && state === "playing") pause(); }), { threshold: 0.1 }).observe(el.stage);
  }

  applyMode();
  setState("idle");
  paint();
  paintTime(0);
  root.setAttribute("data-ready", "");
  return { play, pause, show, state: () => state, mode: () => mode };
}
