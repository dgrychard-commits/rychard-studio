/* RYCHARD STUDIO cases. Plain JS, no build step.
   1. The comparator in "Same take. Raw, then directed.": two muted, looping videos (raw and studio) laid over each other, the raw one
      clipped by the divider (drag it, or use the arrow keys), kept in step to the frame. One button switches the sound.
   2. The gallery: a card that has video turns into the same player when it is pressed. A card without video stays a typographic poster.
   Everything the visitor reads comes from data/portfolio_cases.json (the cards are stamped from it at publish time).

   Two ways to play, chosen per device:
   dual  two <video> elements, both playing; the one that is audible is the clock, the other one follows it.
   ab    one picture at a time (raw or studio), switched at the same timecode; used on iPhone and iPad, where two videos playing
         together with one of them audible is not dependable. Force either with ?player=ab or ?player=dual. */
(function () {
  "use strict";

  var doc = document;
  var reduce = window.matchMedia("(prefers-reduced-motion: reduce)");
  var conn = navigator.connection || {};
  var HAS_RVFC = "requestVideoFrameCallback" in HTMLVideoElement.prototype;
  var SEAT = 0.4;      /* s: a follower further away than this is seated with a seek */
  var SOFT = 0.012;    /* s: beyond this the follower changes speed until it is back in step (no seek, no click) */
  var MODE = pickMode();
  var current = null;  /* the player that was started last; only one plays at a time */

  function $(s, c) { return (c || doc).querySelector(s); }
  function $$(s, c) { return Array.prototype.slice.call((c || doc).querySelectorAll(s)); }
  function pickMode() {
    var q = new URLSearchParams(location.search).get("player");
    if (q === "ab" || q === "dual") return q;
    var ua = navigator.userAgent || "";
    var ios = /iP(hone|od|ad)/.test(ua) || (navigator.platform === "MacIntel" && navigator.maxTouchPoints > 1);
    return ios ? "ab" : "dual";
  }
  function clamp(v, a, b) { return Math.max(a, Math.min(b, v)); }
  function icon(btn, id) { var u = $("use", btn); if (u) u.setAttribute("href", "#" + id); }

  /* ------------------------------------------------------------------ player */
  function Player(cmp, bar, d, statusEl) {
    var layerStudio = $("[data-compare-studio]", cmp);
    var layerRaw = $("[data-compare-source]", cmp);
    var btnPlay = $("[data-play]", bar);
    var btnSound = $("[data-sound]", bar);
    var nowEl = $("[data-sound-now]", bar);
    var nextEl = $("[data-sound-next]", bar);
    var solo = !d.before;             /* a film with no "before": one video, no divider, the sound button only mutes and unmutes */
    var ab = MODE === "ab" && !solo;
    var labels = { 1: d.rawLabel || "Raw mic", 2: d.studioLabel || "Studio −14 LUFS" };
    var vS = null, vR = null;
    var sound = 0;                    /* 0 off, 1 raw, 2 studio */
    var intent = !!d.autoplay;        /* the visitor (or the page) wants it playing */
    var playing = false, visible = false, failed = false, seated = 0, gen = 0;
    var self = { cmp: cmp };

    function say(t) { if (statusEl) statusEl.textContent = t; }

    function mk(src) {
      var v = doc.createElement("video");
      v.muted = true; v.defaultMuted = true; v.loop = true; v.playsInline = true;
      v.setAttribute("muted", ""); v.setAttribute("playsinline", ""); v.setAttribute("webkit-playsinline", "");
      v.setAttribute("aria-hidden", "true"); v.tabIndex = -1; v.disablePictureInPicture = true;
      v.preload = solo ? "metadata" : (conn.saveData ? "none" : "auto");
      v.addEventListener("playing", function () { v.setAttribute("data-live", ""); });
      v.addEventListener("error", fail);
      v.src = src;
      return v;
    }
    function attach() {
      if (vS || failed) return;
      vS = mk(d.after); vR = solo ? null : mk(d.before);
      layerStudio.appendChild(vS); if (vR) layerRaw.appendChild(vR);
      if (ab) { cmp.setAttribute("data-ab", ""); cmp.setAttribute("data-view", "studio"); vR.preload = "none"; }
      cmp.setAttribute("data-media", "video");
    }
    function fail() {
      if (failed) return;
      failed = true; playing = false; gen += 1;
      [vS, vR].forEach(function (v) { if (v && v.parentNode) v.parentNode.removeChild(v); });
      vS = vR = null;
      cmp.removeAttribute("data-media"); cmp.removeAttribute("data-ab");
      if (bar) bar.hidden = true;
      say("This video did not load.");
      if (self.onfail) self.onfail();
    }

    function view() { return cmp.getAttribute("data-view") === "source" ? vR : vS; }
    function clockV() { return ab ? view() : (sound === 1 && vR ? vR : vS); }
    function otherV() { return clockV() === vS ? vR : vS; }
    function ready(v) { return v && v.readyState >= 3; }

    /* ---- sync: the clock runs at true speed, the follower nudges its speed, and seeks only when it is far off */
    function tick(g) {
      if (g !== gen || !playing || failed) return;
      if (!ab && vS && vR) {
        var c = clockV(), f = otherV();
        if (c.playbackRate !== 1) c.playbackRate = 1;
        var dl = f.currentTime - c.currentTime, dur = c.duration || 0;
        if (dur && Math.abs(dl) > dur / 2) dl += dl > 0 ? -dur : dur;          /* one of them has just looped */
        var now = performance.now();
        if (Math.abs(dl) > SEAT && f.readyState >= 2 && now - seated > 800) { seated = now; f.playbackRate = 1; try { f.currentTime = c.currentTime; } catch (e) { /* not seekable yet */ } }
        else if (Math.abs(dl) > SOFT) f.playbackRate = 1 - clamp(dl * 2.5, -0.25, 0.25);
        else if (f.playbackRate !== 1) f.playbackRate = 1;
      }
      var c2 = clockV();
      if (HAS_RVFC && c2) c2.requestVideoFrameCallback(function () { tick(g); });
      else requestAnimationFrame(function () { tick(g); });
    }

    function paintPlay() {
      var on = playing;
      icon(btnPlay, on ? "i-pause" : "i-play");
      btnPlay.setAttribute("aria-label", on ? "Pause" : "Play");
    }
    function start() {
      if (failed) return;
      attach();
      if (!vS) return;
      if (current && current !== self) current.yield();
      current = self;
      var vs = ab ? [view()] : (vR ? [vS, vR] : [vS]);
      var t = (clockV() || vS).currentTime || 0;
      vs.forEach(function (v) { if (!ab && Math.abs(v.currentTime - t) > 0.05) { try { v.currentTime = t; } catch (e) { /* not seekable yet */ } } });
      var ps = vs.map(function (v) { var p = v.play(); return p && p.then ? p : Promise.resolve(); });
      Promise.all(ps).then(function () {
        if (failed) return;
        playing = true; gen += 1; tick(gen); paintPlay();
      }).catch(function () {
        /* autoplay refused (low power mode, data saver): wait for a tap */
        playing = false; intent = false; paintPlay();
      });
    }
    function stop() {
      playing = false; gen += 1;
      [vS, vR].forEach(function (v) { if (v) { v.pause(); v.playbackRate = 1; } });
      paintPlay();
    }
    self.yield = function () { intent = false; stop(); };
    self.pauseOffscreen = function () { if (playing) stop(); };

    /* ---- sound */
    function paintSound() {
      var on = sound > 0;
      if (solo) {
        btnSound.toggleAttribute("data-on", on);
        icon(btnSound, on ? "i-sound" : "i-mute");
        nowEl.textContent = on ? "Sound on" : "Sound off";
        nextEl.textContent = on ? "Tap to mute" : "Tap to listen";
        btnSound.setAttribute("aria-label", on ? "Sound on. Mute." : "Sound off. Turn the sound on.");
        return;
      }
      btnSound.toggleAttribute("data-on", on);
      icon(btnSound, on ? "i-sound" : "i-mute");
      var next = sound === 1 ? 2 : 1;
      nowEl.textContent = on ? labels[sound] : "Sound off";
      nextEl.textContent = on ? "Tap for " + labels[next] : "Tap to listen";
      btnSound.setAttribute("aria-label", on ? "Sound: " + labels[sound] + ". Switch to " + labels[next] + "." : "Sound off. Turn on the " + labels[1] + ".");
    }
    function applySound() {
      if (!vS) return;
      if (solo) { vS.muted = sound === 0; vS.volume = 1; return; }
      vR.muted = sound !== 1; vS.muted = sound !== 2;
      if (sound === 0) { vR.muted = true; vS.muted = true; }
      vS.volume = 1; vR.volume = 1;
    }
    function setView(name) {
      var from = view();
      cmp.setAttribute("data-view", name);
      var to = view();
      if (from === to || !to) return;
      try { to.currentTime = from.currentTime; } catch (e) { /* not seekable yet */ }
      to.muted = from.muted; from.muted = true;
      if (playing) { to.play().catch(function () { /* the other picture stays */ }); from.pause(); to.setAttribute("data-live", ""); gen += 1; tick(gen); }
    }
    function cycleSound() {
      attach();
      if (!vS) return;
      if (solo) { sound = sound ? 0 : 2; applySound(); paintSound(); say(sound ? "Sound on" : "Sound off"); if (!playing) { intent = true; start(); } return; }
      sound = sound === 1 ? 2 : 1;
      if (ab) setView(sound === 1 ? "source" : "studio");
      applySound();
      paintSound();
      say("Sound: " + labels[sound]);
      if (!playing) { intent = true; start(); }
    }

    /* ---- controls */
    btnPlay.addEventListener("click", function () {
      if (playing) { intent = false; stop(); say("Paused"); }
      else { intent = true; start(); say("Playing"); }
    });
    btnSound.addEventListener("click", cycleSound);
    paintSound(); paintPlay();

    /* near the viewport: load; in the viewport: play (unless reduced motion or data saver); out of it: pause */
    var autoplayOK = !reduce.matches && !conn.saveData;
    if (!autoplayOK) intent = !!d.userStarted;
    if ("IntersectionObserver" in window) {
      new IntersectionObserver(function (es) {
        es.forEach(function (e) {
          if (e.isIntersecting) { if (!vS) attach(); }
        });
      }, { rootMargin: "400px 0px" }).observe(cmp);
      new IntersectionObserver(function (es) {
        es.forEach(function (e) {
          visible = e.isIntersecting;
          if (visible && intent && !playing && autoplayOK) start();
          else if (!visible) self.pauseOffscreen();
        });
      }, { threshold: 0.35 }).observe(cmp);
    } else if (autoplayOK && intent) start();
    document.addEventListener("visibilitychange", function () { if (document.hidden) self.pauseOffscreen(); else if (visible && intent && autoplayOK) start(); });
    if (d.userStarted) { intent = true; attach(); start(); }
    return self;
  }

  /* ------------------------------------------------------------------ main comparator */
  function dataOf(c, autoplay) {
    return { before: c.before_video, after: c.after_video, rawLabel: c.raw_audio_label, studioLabel: c.studio_audio_label, autoplay: autoplay };
  }
  function hasMedia(c) { return c && c.after_video && c.poster && Number(c.duration_s) > 0; }

  function mountMain(cases) {
    var fig = $("[data-compare-case]");
    if (!fig) return;
    var c = cases.filter(function (x) { return x.id === fig.getAttribute("data-compare-case"); })[0];
    var cmp = $("[data-compare]", fig), bar = $("[data-player]", fig), status = $("[data-player-status]", fig);
    if (!hasMedia(c) || !cmp || !bar) return;
    var credit = $("[data-case-credit]", fig);
    if (credit && c.credit) credit.textContent = c.credit;
    fig.setAttribute("data-has-video", "");
    bar.hidden = false;
    Player(cmp, bar, dataOf(c, true), status);
  }

  /* ------------------------------------------------------------------ gallery cards */
  function mountCard(li, c) {
    var stage = $("[data-case-stage]", li), btn = $("[data-case-play]", li);
    var tplCmp = $("[data-compare]"), tplBar = $("[data-player]");
    if (!stage || !btn || !tplCmp || !tplBar) return;
    var open = function () {
      var wrap = doc.createElement("div");
      wrap.className = "case__player"; wrap.setAttribute("data-case-stage", "");
      var cmp = doc.createElement("div");
      cmp.className = "compare"; cmp.setAttribute("data-compare", "");
      var poster = $("img", stage);
      var s1 = doc.createElement("div"); s1.className = "compare__layer compare__studio"; s1.setAttribute("data-compare-studio", "");
      if (poster) { var im = poster.cloneNode(false); im.className = "compare__img"; im.alt = ""; im.setAttribute("aria-hidden", "true"); im.removeAttribute("loading"); s1.appendChild(im); }
      cmp.appendChild(s1);
      if (c.before_video) {
        var s2 = doc.createElement("div"); s2.className = "compare__layer compare__source"; s2.setAttribute("data-compare-source", "");
        cmp.appendChild(s2);
        cmp.appendChild($("[data-compare-handle]", tplCmp).cloneNode(true));
      } else cmp.setAttribute("data-solo", "");
      var bar = tplBar.cloneNode(true); bar.hidden = false;
      var st = doc.createElement("p"); st.className = "sr-only"; st.setAttribute("role", "status"); st.setAttribute("aria-live", "polite");
      wrap.appendChild(cmp); wrap.appendChild(bar); wrap.appendChild(st);
      stage.replaceWith(wrap);
      if (c.before_video && window.RS && window.RS.initCompare) window.RS.initCompare(cmp);
      var p = Player(cmp, bar, Object.assign(dataOf(c, true), { userStarted: true }), st);
      p.onfail = function () { wrap.replaceWith(stage); };
      var h = $("[data-compare-handle]", cmp); if (h && c.before_video) h.setAttribute("aria-label", "Before and after divider, " + c.title);
      li.setAttribute("data-playing", "");
    };
    btn.addEventListener("click", open, { once: true });
  }

  fetch("data/portfolio_cases.json", { cache: "no-cache" }).then(function (r) {
    if (!r.ok) throw new Error("cases " + r.status);
    return r.json();
  }).then(function (d) {
    var cases = (d && d.cases) || [];
    mountMain(cases);
    $$("[data-case][data-has-video]").forEach(function (li) {
      var c = cases.filter(function (x) { return x.id === li.getAttribute("data-case"); })[0];
      if (hasMedia(c)) mountCard(li, c);
    });
  }).catch(function () { /* the stills and the stamped cards stay */ });
})();
