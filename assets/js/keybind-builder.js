/* Interactive Keybind Builder (/keybinds/) — Hybrid C + A + B Client Controller
 * Strict CSP compliant: zero dynamic HTML injection, zero inline style mutations.
 */
(function () {
  "use strict";

  var codec = window.NemMyslotCodec;
  var appEl = document.getElementById("kbApp");
  if (!codec || !appEl) return;

  var DATA_VERSION = appEl.getAttribute("data-data-version") || appEl.getAttribute("data-bundle-version") || "1";
  var DATA_BASE = "/assets/data/keybinds/";
  var SVG_NS = "http://www.w3.org/2000/svg";

  var HARDWARE_OPTIONS = [
    {
      id: "mmo_f",
      title: "12-Button MMO (F1-F12)",
      desc: "Native Nem layout. Thumb grid mapped to F1-F12 with side buttons on Button4/Button5.",
      icon: "mmo_f",
    },
    {
      id: "mmo_num",
      title: "12-Button MMO (Numpad)",
      desc: "Remaps all 24 thumb-grid & arena binds to Numpad0-9 / Ctrl+Numpad (zero Shift+Numpad0-9).",
      icon: "mmo_num",
    },
    {
      id: "side2",
      title: "2-Side-Button Mouse",
      desc: "Moves Bar 4 to Alt/Ctrl+Q/E/X/F/4/V and Arena 1-3 to Alt+F1-F3; Focus Arena omitted.",
      icon: "side2",
    },
    {
      id: "std2",
      title: "Standard 2-Button Mouse",
      desc: "Inherits 2-Side-Button layout plus moves Button4/Button5 to Middle Click (Button3) and U.",
      icon: "std2",
    },
  ];

  var REACH_OPTIONS = [
    { id: "standard", title: "Standard Reach", desc: "Keeps default 1-6, Q/E/R/F/C/V/Z/X layout." },
    { id: "compact", title: "Compact Reach", desc: "Pulls 5/6 & Shift+5/6 inward to Alt+S/D and Shift+S/Space." },
    { id: "wide", title: "Wide Reach", desc: "Uses 7, 8, 9, 0 for extra utility slots on Bar 5." },
  ];

  var QUICK_CHIPS = [
    { key: "CTRL-T", reserved: true },
    { key: "CTRL-W", reserved: true },
    { key: "CTRL-N", reserved: true },
    { key: "CTRL-SHIFT-T", reserved: true },
    { key: "CTRL-SHIFT-N", reserved: true },
    { key: "CTRL-TAB", reserved: true },
    { key: "ALT-TAB", reserved: true },
    { key: "BUTTON3", reserved: false },
    { key: "BUTTON4", reserved: false },
    { key: "BUTTON5", reserved: false },
    { key: "MOUSEWHEELUP", reserved: false },
    { key: "MOUSEWHEELDOWN", reserved: false },
  ];

  var state = {
    step: 1,
    view: "hud",
    activeClass: "hunter",
    activeSpec: "marksmanship",
    compareClass: "rogue",
    compareSpec: "subtlety",
    mode: "pvp",
    hardware: "mmo_f",
    reach: "standard",
    includeSkyriding: true,
    includeTrinket: true,
    includeZLeave: false,
    keyOverrides: {},
    spellSwaps: {},
    bar1Page: "normal",
    zoneFilter: "all",
    onlyDiffs: false,
    showSecondaryBars: false,
    selectedTarget: { kind: "slot", slotId: 1, command: "ACTIONBUTTON1" },
    capturing: false,
    swapSourceSlotId: null,
  };

  var indexDoc = null;
  var codesDoc = null;
  var codesLookup = null;
  var classCache = new Map();
  var toastTimer = null;

  // --- DOM Helpers (Strict CSP: createElement + textContent only) ---

  function el(tag, className, text) {
    var node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined && text !== null) node.textContent = String(text);
    return node;
  }

  function clearChildren(node) {
    while (node && node.firstChild) {
      node.removeChild(node.firstChild);
    }
  }

  function buildHardwareSvg(kind) {
    var svg = document.createElementNS(SVG_NS, "svg");
    svg.setAttribute("viewBox", "0 0 24 24");
    svg.setAttribute("class", "kb-hw-svg");
    svg.setAttribute("aria-hidden", "true");

    var body = document.createElementNS(SVG_NS, "rect");
    body.setAttribute("x", "5");
    body.setAttribute("y", "2");
    body.setAttribute("width", "14");
    body.setAttribute("height", "20");
    body.setAttribute("rx", "6");
    svg.appendChild(body);

    var wheel = document.createElementNS(SVG_NS, "line");
    wheel.setAttribute("x1", "12");
    wheel.setAttribute("y1", "5");
    wheel.setAttribute("x2", "12");
    wheel.setAttribute("y2", "9");
    svg.appendChild(wheel);

    if (kind === "mmo_f" || kind === "mmo_num") {
      for (var r = 0; r < 3; r++) {
        for (var c = 0; c < 2; c++) {
          var dot = document.createElementNS(SVG_NS, "rect");
          dot.setAttribute("x", String(8 + c * 4));
          dot.setAttribute("y", String(12 + r * 3));
          dot.setAttribute("width", "2.5");
          dot.setAttribute("height", "2");
          svg.appendChild(dot);
        }
      }
    } else if (kind === "side2") {
      var b1 = document.createElementNS(SVG_NS, "line");
      b1.setAttribute("x1", "3");
      b1.setAttribute("y1", "10");
      b1.setAttribute("x2", "3");
      b1.setAttribute("y2", "13");
      svg.appendChild(b1);
      var b2 = document.createElementNS(SVG_NS, "line");
      b2.setAttribute("x1", "3");
      b2.setAttribute("y1", "15");
      b2.setAttribute("x2", "3");
      b2.setAttribute("y2", "18");
      svg.appendChild(b2);
    }
    return svg;
  }

  function deriveTileBadge(spellName) {
    if (!spellName) return "—";
    var cleaned = String(spellName).split("/")[0].replace(/[^A-Za-z0-9 ]+/g, " ").trim();
    if (!cleaned) return "—";
    var words = cleaned.split(/\s+/).filter(Boolean);
    if (words.length >= 2) {
      return (words[0][0] + words[1][0] + (words[2] ? words[2][0] : "")).toUpperCase().slice(0, 3);
    }
    return words[0].slice(0, 3).toUpperCase();
  }

  function showToast(message) {
    var toastEl = document.getElementById("kbToast");
    if (!toastEl) return;
    toastEl.textContent = message;
    toastEl.hidden = false;
    if (toastTimer) clearTimeout(toastTimer);
    toastTimer = setTimeout(function () {
      toastEl.hidden = true;
    }, 4200);
  }

  function getScopeKey(cls, spec, mode) {
    return (cls || state.activeClass) + "/" + (spec || state.activeSpec) + "/" + (mode || state.mode);
  }

  function getActiveSwaps() {
    var sk = getScopeKey();
    return state.spellSwaps[sk] || {};
  }

  function getClassMeta(slug) {
    if (!indexDoc) return null;
    for (var i = 0; i < indexDoc.classes.length; i++) {
      if (indexDoc.classes[i].slug === slug) return indexDoc.classes[i];
    }
    return null;
  }

  function getActiveClassDoc() {
    return classCache.get(state.activeClass) || null;
  }

  function getActiveProfile() {
    var doc = getActiveClassDoc();
    if (!doc || !doc.specs[state.activeSpec]) return null;
    return doc.specs[state.activeSpec].modes[state.mode] || null;
  }

  function getCompareProfile() {
    var doc = classCache.get(state.compareClass);
    if (!doc || !doc.specs[state.compareSpec]) return null;
    return doc.specs[state.compareSpec].modes[state.mode] || null;
  }

  function getBuildOptions(classSlug, mode) {
    var clsSlug = classSlug || state.activeClass;
    var m = mode || state.mode;
    var doc = classCache.get(clsSlug);
    return {
      hardware: state.hardware,
      reach: state.reach,
      keyOverrides: state.keyOverrides,
      spellSwaps: state.spellSwaps[getScopeKey(clsSlug, state.activeSpec, m)] || {},
      includeSkyriding: state.includeSkyriding,
      includeTrinket: state.includeTrinket,
      includeZLeave: state.includeZLeave,
      isYSyOverflow: Boolean(doc && doc.ySyOverflow),
      mirrorFormPages: Boolean(doc && doc.mirrorFormPages),
      classSlug: clsSlug,
      mode: m,
    };
  }

  // --- Data Loading ---

  function fetchJson(relPath) {
    var url = DATA_BASE + relPath + "?v=" + encodeURIComponent(DATA_VERSION);
    return fetch(url).then(function (resp) {
      if (!resp.ok) throw new Error("Failed to load " + relPath + " (" + resp.status + ")");
      return resp.json();
    });
  }

  function ensureClassLoaded(slug) {
    if (classCache.has(slug)) {
      return Promise.resolve(classCache.get(slug));
    }
    return fetchJson("classes/" + slug + ".json").then(function (doc) {
      classCache.set(slug, doc);
      return doc;
    });
  }

  // --- Step & View Navigation ---

  function setStep(stepNum) {
    state.step = stepNum;
    stopCapture();
    state.swapSourceSlotId = null;

    var tabs = document.querySelectorAll(".kb-step-tab");
    for (var i = 0; i < tabs.length; i++) {
      var s = Number(tabs[i].getAttribute("data-step"));
      var isAct = s === stepNum;
      tabs[i].classList.toggle("active", isAct);
      tabs[i].setAttribute("aria-selected", isAct ? "true" : "false");
    }

    document.getElementById("kbStep1").hidden = stepNum !== 1;
    document.getElementById("kbStep2").hidden = stepNum !== 2;
    document.getElementById("kbStep3").hidden = stepNum !== 3;
    renderAll();
  }

  function setView(viewName) {
    state.view = viewName;
    stopCapture();
    state.swapSourceSlotId = null;

    var hudBtn = document.getElementById("kbViewHudBtn");
    var matBtn = document.getElementById("kbViewMatrixBtn");
    hudBtn.classList.toggle("active", viewName === "hud");
    hudBtn.setAttribute("aria-selected", viewName === "hud" ? "true" : "false");
    matBtn.classList.toggle("active", viewName === "matrix");
    matBtn.setAttribute("aria-selected", viewName === "matrix" ? "true" : "false");

    document.getElementById("kbHudView").hidden = viewName !== "hud";
    document.getElementById("kbMatrixView").hidden = viewName !== "matrix";

    if (viewName === "matrix") {
      ensureClassLoaded(state.compareClass).then(function () {
        renderAll();
      });
    } else {
      renderAll();
    }
  }

  // --- Step 1 Rendering ---

  function renderStep1() {
    var classGrid = document.getElementById("kbClassGrid");
    clearChildren(classGrid);
    for (var i = 0; i < indexDoc.classes.length; i++) {
      var cls = indexDoc.classes[i];
      var btn = el("button", "kb-class-btn kb-cls-" + cls.slug + (cls.slug === state.activeClass ? " active" : ""));
      btn.type = "button";
      btn.setAttribute("data-class", cls.slug);
      btn.setAttribute("aria-pressed", cls.slug === state.activeClass ? "true" : "false");
      btn.appendChild(el("span", "kb-cls-dot"));
      btn.appendChild(el("span", "", cls.name));
      btn.addEventListener("click", (function (slug) {
        return function () {
          selectClass(slug);
        };
      })(cls.slug));
      classGrid.appendChild(btn);
    }

    var specRow = document.getElementById("kbSpecRow");
    clearChildren(specRow);
    var activeClsMeta = getClassMeta(state.activeClass);
    if (activeClsMeta) {
      for (var s = 0; s < activeClsMeta.specs.length; s++) {
        var sp = activeClsMeta.specs[s];
        var sbtn = el("button", "kb-spec-btn" + (sp.slug === state.activeSpec ? " active" : ""), sp.name);
        sbtn.type = "button";
        sbtn.setAttribute("data-spec", sp.slug);
        sbtn.setAttribute("aria-pressed", sp.slug === state.activeSpec ? "true" : "false");
        sbtn.addEventListener("click", (function (slug) {
          return function () {
            state.activeSpec = slug;
            state.bar1Page = "normal";
            state.swapSourceSlotId = null;
            renderAll();
          };
        })(sp.slug));
        specRow.appendChild(sbtn);
      }
    }

    var pvpBtn = document.getElementById("kbModePvp");
    var pveBtn = document.getElementById("kbModePve");
    pvpBtn.classList.toggle("active", state.mode === "pvp");
    pvpBtn.setAttribute("aria-pressed", state.mode === "pvp" ? "true" : "false");
    pveBtn.classList.toggle("active", state.mode === "pve");
    pveBtn.setAttribute("aria-pressed", state.mode === "pve" ? "true" : "false");

    var hwGrid = document.getElementById("kbHardwareGrid");
    clearChildren(hwGrid);
    for (var h = 0; h < HARDWARE_OPTIONS.length; h++) {
      var hw = HARDWARE_OPTIONS[h];
      var card = el("button", "kb-option-card" + (hw.id === state.hardware ? " active" : ""));
      card.type = "button";
      card.setAttribute("data-hardware", hw.id);
      card.setAttribute("aria-pressed", hw.id === state.hardware ? "true" : "false");
      var top = el("div", "kb-option-top");
      top.appendChild(buildHardwareSvg(hw.icon));
      top.appendChild(el("span", "kb-option-title", hw.title));
      card.appendChild(top);
      card.appendChild(el("span", "kb-option-desc", hw.desc));
      card.addEventListener("click", (function (hwId) {
        return function () {
          applyPresetSwitch("hardware", hwId);
        };
      })(hw.id));
      hwGrid.appendChild(card);
    }

    var reachGrid = document.getElementById("kbReachGrid");
    clearChildren(reachGrid);
    for (var r = 0; r < REACH_OPTIONS.length; r++) {
      var rc = REACH_OPTIONS[r];
      var rcard = el("button", "kb-option-card" + (rc.id === state.reach ? " active" : ""));
      rcard.type = "button";
      rcard.setAttribute("data-reach", rc.id);
      rcard.setAttribute("aria-pressed", rc.id === state.reach ? "true" : "false");
      rcard.appendChild(el("span", "kb-option-title", rc.title));
      rcard.appendChild(el("span", "kb-option-desc", rc.desc));
      rcard.addEventListener("click", (function (rcId) {
        return function () {
          applyPresetSwitch("reach", rcId);
        };
      })(rc.id));
      reachGrid.appendChild(rcard);
    }
  }

  function selectClass(slug) {
    var meta = getClassMeta(slug);
    if (!meta) return;
    state.activeClass = slug;
    state.activeSpec = meta.specs[0].slug;
    state.bar1Page = "normal";
    state.swapSourceSlotId = null;
    ensureClassLoaded(slug).then(function () {
      renderAll();
    });
  }

  function applyPresetSwitch(presetType, presetId) {
    var res = codec.clearOverridesForPresetChange(state.keyOverrides, presetType, presetId);
    state.keyOverrides = res.nextOverrides;
    if (presetType === "hardware") {
      state.hardware = presetId;
    } else {
      state.reach = presetId;
    }
    if (res.clearedCommands.length > 0) {
      showToast(
        "Switched " +
          presetType +
          " preset (" +
          res.clearedCommands.length +
          " colliding override" +
          (res.clearedCommands.length === 1 ? "" : "s") +
          " reset)."
      );
    }
    renderAll();
  }

  // --- Step 2 HUD Rendering ---

  function getBar1PageRange(classDoc) {
    if (state.bar1Page === "skyriding") return { start: 121, end: 126 };
    if (state.bar1Page === "stealth" && state.activeClass === "rogue") return { start: 73, end: 84 };
    if (classDoc && classDoc.mirrorFormPages) {
      if (state.bar1Page === "form1") return { start: 73, end: 84 };
      if (state.bar1Page === "form2") return { start: 85, end: 96 };
      if (state.bar1Page === "form3") return { start: 97, end: 108 };
      if (state.bar1Page === "form4") return { start: 109, end: 120 };
    }
    return { start: 1, end: 12 };
  }

  function renderBar1PageTabs(classDoc) {
    var wrap = document.getElementById("kbBar1PageTabs");
    clearChildren(wrap);
    var pages = [{ id: "normal", label: "Normal (1-12)" }];
    if (state.activeClass === "rogue") {
      pages.push({ id: "stealth", label: "Stealth (73-84)" });
    }
    if (classDoc && classDoc.mirrorFormPages) {
      pages.push({ id: "form1", label: "Cat (73-84)" });
      pages.push({ id: "form2", label: "Bear (85-96)" });
      pages.push({ id: "form3", label: "Travel (97-108)" });
      pages.push({ id: "form4", label: "Moonkin (109-120)" });
    }
    pages.push({ id: "skyriding", label: "Skyriding (121-126)" });

    var validIds = pages.map(function (p) { return p.id; });
    if (validIds.indexOf(state.bar1Page) === -1) {
      state.bar1Page = "normal";
    }

    for (var i = 0; i < pages.length; i++) {
      var p = pages[i];
      var btn = el("button", "kb-seg-btn" + (p.id === state.bar1Page ? " active" : ""), p.label);
      btn.type = "button";
      btn.setAttribute("data-bar1-page", p.id);
      btn.setAttribute("aria-pressed", p.id === state.bar1Page ? "true" : "false");
      btn.addEventListener("click", (function (pid) {
        return function () {
          state.bar1Page = pid;
          renderAll();
        };
      })(p.id));
      wrap.appendChild(btn);
    }
  }

  function renderSlotBar(containerId, startId, endId, profile, swapped, effectiveBinds, built) {
    var container = document.getElementById(containerId);
    clearChildren(container);
    var slotById = new Map();
    for (var i = 0; i < swapped.slots.length; i++) {
      slotById.set(swapped.slots[i].id, swapped.slots[i]);
    }
    var errorSlotIds = new Set();
    for (var f = 0; f < built.modImpact.flips.length; f++) errorSlotIds.add(built.modImpact.flips[f].slotId);
    for (var sh = 0; sh < built.modImpact.shadows.length; sh++) errorSlotIds.add(built.modImpact.shadows[sh].slotId);

    var isOverflow = Boolean(getActiveClassDoc() && getActiveClassDoc().ySyOverflow);

    for (var sid = startId; sid <= endId; sid++) {
      var cmd = codec.slotIdToCommand(sid);
      var key = Object.prototype.hasOwnProperty.call(effectiveBinds, cmd) ? effectiveBinds[cmd] : "UNBOUND";
      var originId = swapped.slotOrigins.get(sid) || sid;
      var meta = profile.slotMeta[String(originId)] || profile.slotMeta[String(sid)] || {};
      var spellName = meta.spellName || (slotById.has(sid) ? "Slot " + sid : "Empty");

      var isOmitted =
        (!state.includeZLeave && !isOverflow && sid === 46) ||
        (!state.includeSkyriding && sid >= 121 && sid <= 126) ||
        (!state.includeTrinket && sid === 43);

      var cls = "kb-slot-tile";
      if (state.selectedTarget.kind === "slot" && state.selectedTarget.slotId === sid) cls += " selected";
      if (state.swapSourceSlotId === sid) cls += " swap-source";
      if (isOmitted) cls += " omitted";
      if (errorSlotIds.has(sid)) cls += " has-error";

      var tile = el("button", cls);
      tile.type = "button";
      tile.setAttribute("data-slot-id", String(sid));
      tile.setAttribute("data-command", cmd || "");
      tile.setAttribute("title", spellName + " (" + key + ")");

      tile.appendChild(el("span", "kb-tile-key" + (key === "UNBOUND" ? " unbound" : ""), key === "UNBOUND" ? "OMIT" : key));
      tile.appendChild(el("span", "kb-tile-badge", deriveTileBadge(spellName)));
      tile.appendChild(el("span", "kb-tile-name", spellName));

      tile.addEventListener("click", (function (slotId, command) {
        return function () {
          handleSlotClick(slotId, command);
        };
      })(sid, cmd));

      container.appendChild(tile);
    }
  }

  function renderNonBarBinds(profile, effectiveBinds) {
    var grid = document.getElementById("kbNonBarGrid");
    var heading = document.getElementById("kbNonBarHeading");
    clearChildren(grid);

    var nonBarCmds = Object.keys(profile.nonBarMeta || {});
    heading.textContent = "Dynamic Non-Bar Binds (" + nonBarCmds.length + " emitted for this profile)";

    for (var i = 0; i < nonBarCmds.length; i++) {
      var cmd = nonBarCmds[i];
      var meta = profile.nonBarMeta[cmd];
      var key = Object.prototype.hasOwnProperty.call(effectiveBinds, cmd) ? effectiveBinds[cmd] : "UNBOUND";
      var isSel = state.selectedTarget.kind === "nonbar" && state.selectedTarget.command === cmd;

      var tile = el("button", "kb-nonbar-tile" + (isSel ? " selected" : ""));
      tile.type = "button";
      tile.setAttribute("data-nonbar-cmd", cmd);
      tile.appendChild(el("span", "kb-nonbar-label", meta.label || cmd));
      tile.appendChild(el("span", "kb-tile-key" + (key === "UNBOUND" ? " unbound" : ""), key === "UNBOUND" ? "OMIT" : key));

      tile.addEventListener("click", (function (command) {
        return function () {
          stopCapture();
          state.swapSourceSlotId = null;
          state.selectedTarget = { kind: "nonbar", slotId: null, command: command };
          renderAll();
        };
      })(cmd));
      grid.appendChild(tile);
    }
  }

  function isSlotOmitted(slotId) {
    var doc = getActiveClassDoc();
    return codec.isOmittedSlotId(slotId, {
      includeZLeave: state.includeZLeave,
      includeSkyriding: state.includeSkyriding,
      includeTrinket: state.includeTrinket,
      isYSyOverflow: Boolean(doc && doc.ySyOverflow),
    });
  }

  function handleSlotClick(slotId, command) {
    stopCapture();
    if (state.swapSourceSlotId !== null) {
      if (state.swapSourceSlotId === slotId) {
        state.swapSourceSlotId = null;
        showToast("Spell swap cancelled.");
        renderAll();
        return;
      }
      if (isSlotOmitted(slotId)) {
        state.swapSourceSlotId = null;
        showToast("Cannot swap with an omitted slot (enable its toggle first).");
        renderAll();
        return;
      }
      attemptSpellSwap(state.swapSourceSlotId, slotId);
      return;
    }
    state.selectedTarget = { kind: "slot", slotId: slotId, command: command };
    renderAll();
  }

  function attemptSpellSwap(slotA, slotB) {
    var profile = getActiveProfile();
    if (!profile) return;
    if (isSlotOmitted(slotA) || isSlotOmitted(slotB)) {
      state.swapSourceSlotId = null;
      showToast("Cannot swap omitted slots (enable the slot toggle first).");
      renderAll();
      return;
    }

    var scopeKey = getScopeKey();
    var prevSwaps = state.spellSwaps[scopeKey] || {};
    var curOpts = getBuildOptions();
    var beforeBuilt = codec.buildAndValidateProfile(profile, codesDoc, curOpts);
    var currentSwaps = codec.computeNextSpellSwaps(profile, prevSwaps, slotA, slotB, curOpts);

    var testOpts = getBuildOptions();
    testOpts.spellSwaps = currentSwaps;
    var afterBuilt = codec.buildAndValidateProfile(profile, codesDoc, testOpts);
    state.swapSourceSlotId = null;

    var isUndo = Object.keys(currentSwaps).length < Object.keys(prevSwaps).length;
    var beforeSet = new Set(beforeBuilt.errors);
    var newErrors = afterBuilt.errors.filter(function (err) { return !beforeSet.has(err); });

    if (!isUndo && newErrors.length > 0) {
      showToast("Swap blocked: " + newErrors[0]);
      renderAlertBanner(newErrors);
      renderAll();
      return;
    }

    if (Object.keys(currentSwaps).length === 0) {
      delete state.spellSwaps[scopeKey];
    } else {
      state.spellSwaps[scopeKey] = currentSwaps;
    }
    renderAlertBanner(afterBuilt.ok ? [] : afterBuilt.errors);
    showToast("Swapped slots " + slotA + " and " + slotB + " for " + scopeKey + ".");
    renderAll();
  }

  function applyKeyOverride(command, newKey) {
    var profile = getActiveProfile();
    if (!profile || !command) return;

    var nextOverrides = Object.assign({}, state.keyOverrides);
    if (newKey === null) {
      delete nextOverrides[command];
    } else {
      nextOverrides[command] = newKey;
    }

    var beforeBuilt = codec.buildAndValidateProfile(profile, codesDoc, getBuildOptions());
    var testOpts = getBuildOptions();
    testOpts.keyOverrides = nextOverrides;
    var afterBuilt = codec.buildAndValidateProfile(profile, codesDoc, testOpts);

    // Always allow Reset Key (null) and Omit Bind ("UNBOUND") so multi-conflict deadlocks cannot happen (F4)
    if (newKey !== null && newKey !== "UNBOUND") {
      var beforeSet = new Set(beforeBuilt.errors);
      var newErrors = afterBuilt.errors.filter(function (err) { return !beforeSet.has(err); });
      if (newErrors.length > 0) {
        showToast("Bind rejected: " + newErrors[0]);
        renderAlertBanner(newErrors);
        return;
      }
    }

    state.keyOverrides = nextOverrides;
    renderAlertBanner(afterBuilt.ok ? [] : afterBuilt.errors);
    showToast(
      newKey === null
        ? "Reset " + command + " to preset default."
        : newKey === "UNBOUND"
          ? "Omitted " + command + " from export (existing in-game key stays bound)."
          : "Bound " + command + " to " + newKey + " (applies to all 40 specs)."
    );
    renderAll();
  }

  // --- Key Capture (normalizeInputEvent + F3 Mouse Button 4/5 navigation guard) ---

  var pendingMouseSuppressBtn = null;
  var pendingMouseSuppressTimer = null;

  function clearMouseNavSuppression() {
    if (pendingMouseSuppressTimer) {
      clearTimeout(pendingMouseSuppressTimer);
      pendingMouseSuppressTimer = null;
    }
    pendingMouseSuppressBtn = null;
    window.removeEventListener("mouseup", onSuppressMouseNav, true);
    window.removeEventListener("auxclick", onSuppressMouseNav, true);
  }

  function onSuppressMouseNav(ev) {
    if (ev.button !== 3 && ev.button !== 4) return;
    ev.preventDefault();
    ev.stopPropagation();
    if (ev.type === "mouseup" && (pendingMouseSuppressBtn === null || ev.button === pendingMouseSuppressBtn)) {
      // Keep auxclick suppressed for this tick, then clean up
      setTimeout(clearMouseNavSuppression, 50);
    }
  }

  function armMouseNavSuppression(buttonNum) {
    clearMouseNavSuppression();
    pendingMouseSuppressBtn = buttonNum;
    window.addEventListener("mouseup", onSuppressMouseNav, true);
    window.addEventListener("auxclick", onSuppressMouseNav, true);
    pendingMouseSuppressTimer = setTimeout(clearMouseNavSuppression, 1500);
  }

  function onCaptureKey(ev) {
    if (!state.capturing) return;
    ev.preventDefault();
    ev.stopPropagation();
    var norm = codec.normalizeInputEvent(ev);
    handleNormalizedCapture(norm);
  }

  function onCaptureKeyUp(ev) {
    if (!state.capturing || ev.code !== "PrintScreen") return;
    ev.preventDefault();
    ev.stopPropagation();
    handleNormalizedCapture(codec.normalizeInputEvent(ev));
  }

  function onCaptureMouseOrWheel(ev) {
    if (!state.capturing) return;
    if (ev.type === "mousedown" && (ev.button === 3 || ev.button === 4)) {
      ev.preventDefault();
      ev.stopPropagation();
      armMouseNavSuppression(ev.button);
    }
    var norm = codec.normalizeInputEvent(ev);
    if (norm === null) return;
    ev.preventDefault();
    ev.stopPropagation();
    handleNormalizedCapture(norm);
  }

  function handleNormalizedCapture(norm) {
    if (!norm) return;
    if (norm.cancelled) {
      stopCapture();
      showToast("Key capture cancelled.");
      return;
    }
    if (norm.blocked) {
      stopCapture();
      showToast("Blocked OS-reserved key: " + norm.blocked);
      return;
    }
    if (norm.unsupported) {
      stopCapture();
      showToast("Unsupported WoW key code: " + (norm.code || norm.reason));
      return;
    }
    stopCapture();
    applyKeyOverride(state.selectedTarget.command, norm.key);
  }

  function startCapture() {
    state.capturing = true;
    var btn = document.getElementById("kbCaptureBtn");
    btn.setAttribute("aria-pressed", "true");
    btn.textContent = "Press Key / Wheel / Mouse (Esc cancels)...";
    window.addEventListener("keydown", onCaptureKey, true);
    window.addEventListener("keyup", onCaptureKeyUp, true);
    window.addEventListener("mousedown", onCaptureMouseOrWheel, true);
    window.addEventListener("wheel", onCaptureMouseOrWheel, { capture: true, passive: false });
  }

  function stopCapture() {
    if (!state.capturing) return;
    state.capturing = false;
    var btn = document.getElementById("kbCaptureBtn");
    if (btn) {
      btn.setAttribute("aria-pressed", "false");
      btn.textContent = "Capture Key / Mouse";
    }
    window.removeEventListener("keydown", onCaptureKey, true);
    window.removeEventListener("keyup", onCaptureKeyUp, true);
    window.removeEventListener("mousedown", onCaptureMouseOrWheel, true);
    window.removeEventListener("wheel", onCaptureMouseOrWheel, true);
  }

  // --- Inspector Rendering ---

  function renderInspector(profile, swapped, effectiveBinds, built) {
    var titleEl = document.getElementById("kbInspTitle");
    var keyBadge = document.getElementById("kbInspKeyBadge");
    var metaEl = document.getElementById("kbInspMeta");
    var macroWrap = document.getElementById("kbInspMacroWrap");
    var macroBody = document.getElementById("kbInspMacroBody");
    var swapBtn = document.getElementById("kbSwapBtn");
    var safetyEl = document.getElementById("kbInspSafety");

    clearChildren(metaEl);
    clearChildren(safetyEl);

    var target = state.selectedTarget;
    var cmd = target.command;
    var key = Object.prototype.hasOwnProperty.call(effectiveBinds, cmd) ? effectiveBinds[cmd] : "UNBOUND";
    keyBadge.textContent = key === "UNBOUND" ? "OMITTED" : key;

    if (target.kind === "slot") {
      var sid = target.slotId;
      var originId = swapped.slotOrigins.get(sid) || sid;
      var smeta = profile.slotMeta[String(originId)] || profile.slotMeta[String(sid)] || {};
      titleEl.textContent = (smeta.spellName || "Slot " + sid) + " (Slot " + sid + ")";
      metaEl.appendChild(el("div", "", "Command: " + cmd));
      if (smeta.zone) metaEl.appendChild(el("div", "", "Zone: " + smeta.zone));
      if (smeta.bucket) metaEl.appendChild(el("div", "", "Role: " + smeta.bucket));
      if (smeta.rule) metaEl.appendChild(el("div", "", "Rule: " + smeta.rule));

      var slotObj = swapped.slots.find(function (s) { return s.id === sid; });
      var macro = slotObj && slotObj.type === 3
        ? profile.macro.find(function (m) { return m.id === slotObj.index; })
        : null;
      if (macro) {
        macroWrap.hidden = false;
        macroBody.textContent = macro.body;
      } else {
        macroWrap.hidden = true;
        macroBody.textContent = "";
      }
      var omitted = isSlotOmitted(sid);
      swapBtn.disabled = omitted;
      swapBtn.setAttribute("aria-pressed", !omitted && state.swapSourceSlotId !== null ? "true" : "false");
      swapBtn.textContent = omitted
        ? "Swap Disabled (Omitted)"
        : state.swapSourceSlotId !== null
          ? "Click Target Slot (Cancel)"
          : "Swap Two Spells";
    } else {
      var nmeta = (profile.nonBarMeta && profile.nonBarMeta[cmd]) || {};
      titleEl.textContent = nmeta.label || cmd;
      metaEl.appendChild(el("div", "", "Command: " + cmd));
      if (nmeta.zone) metaEl.appendChild(el("div", "", "Zone: " + nmeta.zone));
      if (nmeta.bucket) metaEl.appendChild(el("div", "", "Role: " + nmeta.bucket));
      macroWrap.hidden = true;
      swapBtn.disabled = true;
      swapBtn.setAttribute("aria-pressed", "false");
      swapBtn.textContent = "Swap Two Spells";
    }

    // Quick-Key Chips
    var chipsWrap = document.getElementById("kbQuickChips");
    clearChildren(chipsWrap);
    for (var i = 0; i < QUICK_CHIPS.length; i++) {
      var ch = QUICK_CHIPS[i];
      var chip = el("button", "kb-chip" + (ch.reserved ? " kb-chip-reserved" : ""), ch.key);
      chip.type = "button";
      chip.setAttribute("title", ch.reserved ? "Browser-reserved combo (assign via chip)" : "Assign " + ch.key);
      chip.addEventListener("click", (function (k) {
        return function () {
          applyKeyOverride(state.selectedTarget.command, k);
        };
      })(ch.key));
      chipsWrap.appendChild(chip);
    }

    // Safety status
    if (built.ok) {
      safetyEl.appendChild(
        el("div", "kb-safety-ok", "Macro-Modifier & Collision Check: PASS (0 flips, 0 shadows, 0 duplicates)")
      );
    } else {
      var errBox = el("div", "kb-safety-err");
      errBox.appendChild(el("strong", "", "Validation Issues:"));
      for (var eIdx = 0; eIdx < built.errors.length; eIdx++) {
        errBox.appendChild(el("div", "", built.errors[eIdx]));
      }
      safetyEl.appendChild(errBox);
    }

    // Reachability meter (discrete 5% CSS class, zero inline style)
    var effKeys = Object.keys(effectiveBinds);
    var boundCount = 0;
    for (var kIdx = 0; kIdx < effKeys.length; kIdx++) {
      if (effectiveBinds[effKeys[kIdx]] && effectiveBinds[effKeys[kIdx]] !== "UNBOUND") {
        boundCount++;
      }
    }
    var pct = effKeys.length > 0 ? Math.round((boundCount / effKeys.length) * 100) : 0;
    var bucket = Math.max(0, Math.min(100, Math.round(pct / 5) * 5));
    document.getElementById("kbMeterLabel").textContent = boundCount + " / " + effKeys.length + " bound (" + pct + "%)";
    var fillEl = document.getElementById("kbMeterFill");
    fillEl.className = "kb-meter-fill kb-w-" + bucket;
  }

  // --- Step 2 Matrix Rendering (Direction B) ---

  function populateCompareSelect() {
    var sel = document.getElementById("kbCompareSelect");
    if (sel.options.length > 0) {
      sel.value = state.compareClass + "/" + state.compareSpec;
      return;
    }
    for (var i = 0; i < indexDoc.classes.length; i++) {
      var cls = indexDoc.classes[i];
      for (var s = 0; s < cls.specs.length; s++) {
        var sp = cls.specs[s];
        var opt = document.createElement("option");
        opt.value = cls.slug + "/" + sp.slug;
        opt.textContent = cls.name + " — " + sp.name;
        sel.appendChild(opt);
      }
    }
    sel.value = state.compareClass + "/" + state.compareSpec;
  }

  function renderMatrix(activeProfile, swapped, effectiveBinds) {
    populateCompareSelect();
    var compareProfile = getCompareProfile();
    var tbody = document.getElementById("kbMatrixBody");
    clearChildren(tbody);

    var actCls = getClassMeta(state.activeClass);
    var cmpCls = getClassMeta(state.compareClass);
    var actSpec = actCls && actCls.specs.find(function (s) { return s.slug === state.activeSpec; });
    var cmpSpec = cmpCls && cmpCls.specs.find(function (s) { return s.slug === state.compareSpec; });

    document.getElementById("kbMatrixActiveCol").textContent =
      (actCls ? actCls.name : state.activeClass) + " " + (actSpec ? actSpec.name : state.activeSpec) + " (" + state.mode.toUpperCase() + ")";
    document.getElementById("kbMatrixCompareCol").textContent =
      (cmpCls ? cmpCls.name : state.compareClass) + " " + (cmpSpec ? cmpSpec.name : state.compareSpec) + " (" + state.mode.toUpperCase() + ")";

    // Group bar slots 1..72 by zone (reading swapped.slotOrigins per F2)
    var zoneGroups = new Map();
    for (var sid = 1; sid <= 72; sid++) {
      if (sid >= 13 && sid <= 24) continue;
      var slotMeta = activeProfile.slotMeta[String(sid)];
      if (!slotMeta) continue;
      var originId = swapped && swapped.slotOrigins ? (swapped.slotOrigins.get(sid) || sid) : sid;
      var displayMeta = activeProfile.slotMeta[String(originId)] || slotMeta;
      if (state.onlyDiffs && !displayMeta.modeDiff) continue;
      var z = slotMeta.zone || "Other";
      if (!zoneGroups.has(z)) zoneGroups.set(z, []);
      zoneGroups.get(z).push({ sid: sid, slotMeta: slotMeta, displayMeta: displayMeta });
    }

    zoneGroups.forEach(function (items, zoneName) {
      var zRow = el("tr", "kb-matrix-zone-row");
      var zTd = el("td", "", zoneName);
      zTd.setAttribute("colspan", "4");
      zRow.appendChild(zTd);
      tbody.appendChild(zRow);

      for (var i = 0; i < items.length; i++) {
        var it = items[i];
        var cmd = it.slotMeta.command;
        var omitted = isSlotOmitted(it.sid);
        var key = omitted
          ? "OMITTED"
          : Object.prototype.hasOwnProperty.call(effectiveBinds, cmd)
            ? effectiveBinds[cmd]
            : "UNBOUND";
        var cmpMeta = compareProfile && compareProfile.slotMeta[String(it.sid)];
        var tr = el("tr", it.displayMeta.modeDiff ? "kb-matrix-diff" : "");
        tr.appendChild(el("td", "", it.slotMeta.bucket || it.slotMeta.category || "Slot " + it.sid));
        tr.appendChild(el("td", "mono", key === "UNBOUND" ? "OMITTED" : key));
        var activeName = it.displayMeta.spellName || "—";
        tr.appendChild(el("td", "", omitted ? activeName + " [OMITTED — cleared in game]" : activeName));
        tr.appendChild(el("td", "", cmpMeta ? cmpMeta.spellName || "—" : "Loading..."));
        tbody.appendChild(tr);
      }
    });
  }

  // --- Shared State Strip & Toggles ---

  function renderAlertBanner(errors) {
    var banner = document.getElementById("kbAlertBanner");
    clearChildren(banner);
    if (!errors || errors.length === 0) {
      banner.hidden = true;
      return;
    }
    banner.hidden = false;
    banner.appendChild(el("strong", "", "Blocked: "));
    banner.appendChild(document.createTextNode(errors.join(" | ")));
  }

  function renderStateStrip(built) {
    var clsMeta = getClassMeta(state.activeClass);
    var spMeta = clsMeta && clsMeta.specs.find(function (s) { return s.slug === state.activeSpec; });
    var summary =
      (clsMeta ? clsMeta.name : state.activeClass) +
      " / " +
      (spMeta ? spMeta.name : state.activeSpec) +
      " · " +
      state.mode.toUpperCase() +
      " · " +
      state.hardware +
      " · " +
      state.reach +
      " · Overrides: " +
      Object.keys(state.keyOverrides).length +
      " · Swaps: " +
      Object.keys(getActiveSwaps()).length;
    document.getElementById("kbStateSummary").textContent = summary;

    var badges = document.getElementById("kbStateBadges");
    clearChildren(badges);
    badges.appendChild(
      el("span", built && built.ok ? "kb-tag kb-tag-green" : "kb-tag kb-tag-warn", built && built.ok ? "Codec Ready" : "Check Errors")
    );
    badges.appendChild(el("span", "kb-tag kb-tag-cyan", "v" + indexDoc.wowVersion));
  }

  function renderToggles(classDoc) {
    var sky = document.getElementById("kbToggleSkyriding");
    var trk = document.getElementById("kbToggleTrinket");
    var zl = document.getElementById("kbToggleZLeave");
    var zlWrap = document.getElementById("kbToggleZLeaveWrap");
    var zlText = document.getElementById("kbToggleZLeaveText");

    sky.checked = state.includeSkyriding;
    trk.checked = state.includeTrinket;

    var isOverflow = Boolean(classDoc && classDoc.ySyOverflow);
    if (isOverflow) {
      zl.checked = false;
      zl.disabled = true;
      zlWrap.classList.add("disabled");
      zlText.textContent =
        "zLeave (Shift+Y) disabled on " +
        classDoc.name +
        " — slot 46 holds a class utility spell and is always preserved.";
    } else {
      zl.disabled = false;
      zl.checked = state.includeZLeave;
      zlWrap.classList.remove("disabled");
      zlText.textContent =
        "Include zLeave (Shift+Y) — OFF by default; omitting clears slot 46 in game under Myslot 6.3.4.";
    }
  }

  function renderAll() {
    if (!indexDoc || !codesDoc) return;
    var classDoc = getActiveClassDoc();
    var profile = getActiveProfile();
    if (!classDoc || !profile) return;

    var opts = getBuildOptions();
    var built = codec.buildAndValidateProfile(profile, codesDoc, opts);
    var swapped = codec.applySpellSwaps(profile, opts.spellSwaps, opts);

    renderStateStrip(built);
    renderStep1();
    renderToggles(classDoc);
    saveState();

    if (state.step === 2) {
      if (state.view === "hud") {
        renderBar1PageTabs(classDoc);
        var b1 = getBar1PageRange(classDoc);
        renderSlotBar("kbBar3Grid", 61, 72, profile, swapped, built.effectiveBinds, built);
        renderSlotBar("kbBar2Grid", 49, 60, profile, swapped, built.effectiveBinds, built);
        renderSlotBar("kbBar1Grid", b1.start, b1.end, profile, swapped, built.effectiveBinds, built);
        renderSlotBar("kbBar4Grid", 25, 36, profile, swapped, built.effectiveBinds, built);
        renderSlotBar("kbBar5Grid", 37, 48, profile, swapped, built.effectiveBinds, built);
        renderNonBarBinds(profile, built.effectiveBinds);
        renderInspector(profile, swapped, built.effectiveBinds, built);
      } else {
        renderMatrix(profile, swapped, built.effectiveBinds);
      }
    } else if (state.step === 3) {
      renderStep3(classDoc, profile, swapped, built, opts);
    }
  }

  // --- Step 3 Export, Checklist, Printable Cheat Sheet & JSON Preset ---

  function buildPortablePreset() {
    return {
      schema: codec.PRESET_SCHEMA,
      activeClass: state.activeClass,
      activeSpec: state.activeSpec,
      mode: state.mode,
      hardware: state.hardware,
      reach: state.reach,
      includeSkyriding: state.includeSkyriding,
      includeTrinket: state.includeTrinket,
      includeZLeave: state.includeZLeave,
      keyOverrides: state.keyOverrides,
      spellSwaps: state.spellSwaps,
    };
  }

  function copyTextToClipboard(text, fallbackTextarea, successMsg) {
    if (navigator.clipboard && typeof navigator.clipboard.writeText === "function") {
      navigator.clipboard.writeText(text).then(
        function () { showToast(successMsg); },
        function () {
          if (fallbackTextarea) {
            fallbackTextarea.focus();
            fallbackTextarea.select();
          }
          showToast(successMsg + " (select & copy from box if clipboard permission blocked).");
        }
      );
    } else {
      if (fallbackTextarea) {
        fallbackTextarea.focus();
        fallbackTextarea.select();
      }
      showToast(successMsg);
    }
  }

  function downloadMyslotTxt(text, filename) {
    var blob = new Blob([text], { type: "text/plain;charset=utf-8" });
    var url = URL.createObjectURL(blob);
    var a = document.createElement("a");
    a.href = url;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    setTimeout(function () { URL.revokeObjectURL(url); }, 1000);
    showToast("Downloaded " + filename);
  }

  function openModal(title, bodyBuilder) {
    var backdrop = document.getElementById("kbModalBackdrop");
    var titleEl = document.getElementById("kbModalTitle");
    var bodyEl = document.getElementById("kbModalBody");
    titleEl.textContent = title;
    clearChildren(bodyEl);
    bodyBuilder(bodyEl);
    backdrop.hidden = false;
  }

  function closeModal() {
    var backdrop = document.getElementById("kbModalBackdrop");
    if (backdrop) backdrop.hidden = true;
  }

  function openCheatSheetModal(classDoc, profile, swapped, effectiveBinds) {
    var spMeta = classDoc.specs[state.activeSpec];
    var title =
      classDoc.name +
      " — " +
      (spMeta ? spMeta.name : state.activeSpec) +
      " (" +
      state.mode.toUpperCase() +
      ") 9-Zone Cheat Sheet";
    openModal(title, function (bodyEl) {
      var topActions = el("div", "kb-export-actions kb-no-print");
      var printBtn = el("button", "btn btn-primary btn-sm", "Print Cheat Sheet");
      printBtn.type = "button";
      printBtn.addEventListener("click", function () { window.print(); });
      topActions.appendChild(printBtn);
      bodyEl.appendChild(topActions);

      var table = el("table", "kb-cheat-table");
      var thead = el("thead");
      var hr = el("tr");
      hr.appendChild(el("th", "", "Zone"));
      hr.appendChild(el("th", "", "Key"));
      hr.appendChild(el("th", "", "Role"));
      hr.appendChild(el("th", "", "Spell / Macro"));
      thead.appendChild(hr);
      table.appendChild(thead);

      var tbody = el("tbody");
      for (var sid = 1; sid <= 72; sid++) {
        if (sid >= 13 && sid <= 24) continue;
        var slotMeta = profile.slotMeta[String(sid)];
        if (!slotMeta) continue;
        var originId = swapped && swapped.slotOrigins ? (swapped.slotOrigins.get(sid) || sid) : sid;
        var displayMeta = profile.slotMeta[String(originId)] || slotMeta;
        var omitted = isSlotOmitted(sid);
        var key = omitted
          ? "OMITTED"
          : Object.prototype.hasOwnProperty.call(effectiveBinds, slotMeta.command)
            ? effectiveBinds[slotMeta.command]
            : "UNBOUND";
        var tr = el("tr");
        tr.setAttribute("data-cheat-slot", String(sid));
        tr.appendChild(el("td", "", slotMeta.zone || "Other"));
        tr.appendChild(el("td", "mono", key === "UNBOUND" ? "OMITTED" : key));
        tr.appendChild(el("td", "", slotMeta.bucket || slotMeta.category || ""));
        var spellLabel = displayMeta.spellName || "—";
        tr.appendChild(el("td", "", omitted ? spellLabel + " [OMITTED — cleared in game]" : spellLabel));
        tbody.appendChild(tr);
      }

      // Include Dynamic Non-Bar Binds in Printable Cheat Sheet (F2)
      var nonBarCmds = Object.keys(profile.nonBarMeta || {});
      for (var nb = 0; nb < nonBarCmds.length; nb++) {
        var cmd = nonBarCmds[nb];
        var nbMeta = profile.nonBarMeta[cmd];
        var nbKey = Object.prototype.hasOwnProperty.call(effectiveBinds, cmd)
          ? effectiveBinds[cmd]
          : "UNBOUND";
        var ntr = el("tr");
        ntr.setAttribute("data-cheat-nonbar", cmd);
        ntr.appendChild(el("td", "", nbMeta.zone || "Non-Bar Binds"));
        ntr.appendChild(el("td", "mono", nbKey === "UNBOUND" ? "OMITTED" : nbKey));
        ntr.appendChild(el("td", "", nbMeta.bucket || "Non-Bar"));
        ntr.appendChild(el("td", "", nbMeta.label || cmd));
        tbody.appendChild(ntr);
      }

      table.appendChild(tbody);
      bodyEl.appendChild(table);
    });
  }

  function openImportPresetModal() {
    openModal("Import JSON Preset (nem-keybind-preset-v1)", function (bodyEl) {
      bodyEl.appendChild(
        el(
          "p",
          "",
          "Paste a portable nem-keybind-preset-v1 JSON preset (max 64 KiB). Unknown keys, prototype keys, duplicate overrides, non-permutation swaps, OS binds, and macro-modifier flips are rejected."
        )
      );
      var area = el("textarea", "kb-export-textarea");
      area.id = "kbPresetImportArea";
      area.setAttribute("aria-label", "JSON preset input");
      area.setAttribute("placeholder", '{"schema":"nem-keybind-preset-v1",...}');
      bodyEl.appendChild(area);

      var errEl = el("div", "kb-insp-safety");
      errEl.id = "kbPresetImportError";
      bodyEl.appendChild(errEl);

      var actions = el("div", "kb-export-actions");
      var applyBtn = el("button", "btn btn-primary btn-sm", "Validate & Apply Preset");
      applyBtn.id = "kbPresetApplyBtn";
      applyBtn.type = "button";
      applyBtn.addEventListener("click", function () {
        clearChildren(errEl);
        var raw = area.value;
        var preCheck = codec.validatePreset(raw, { index: indexDoc, codes: codesDoc });
        if (!preCheck.ok) {
          errEl.appendChild(el("div", "kb-safety-err", preCheck.errors.join(" | ")));
          return;
        }
        var target = preCheck.value;
        ensureClassLoaded(target.activeClass).then(function (clsDoc) {
          var targetProfile = clsDoc.specs[target.activeSpec].modes[target.mode];
          var fullCheck = codec.validatePreset(raw, {
            index: indexDoc,
            codes: codesDoc,
            profile: targetProfile,
          });
          if (!fullCheck.ok) {
            errEl.appendChild(el("div", "kb-safety-err", fullCheck.errors.join(" | ")));
            return;
          }
          state.activeClass = target.activeClass;
          state.activeSpec = target.activeSpec;
          state.mode = target.mode;
          state.hardware = target.hardware;
          state.reach = target.reach;
          state.includeSkyriding = target.includeSkyriding;
          state.includeTrinket = target.includeTrinket;
          state.includeZLeave = target.includeZLeave;
          state.keyOverrides = Object.assign({}, target.keyOverrides);
          state.spellSwaps = JSON.parse(JSON.stringify(target.spellSwaps));
          state.bar1Page = "normal";
          closeModal();
          renderAlertBanner([]);
          showToast("Imported JSON preset for " + target.activeClass + "/" + target.activeSpec + ".");
          renderAll();
        });
      });
      actions.appendChild(applyBtn);
      bodyEl.appendChild(actions);
    });
  }

  function renderStep3(classDoc, profile, swapped, built, opts) {
    var mount = document.getElementById("kbStep3Mount");
    clearChildren(mount);

    var leftPlate = el("div", "kb-plate");
    var head = el("div", "kb-plate-head");
    head.appendChild(el("h2", "", "Myslot v42 Import String"));
    var backBtn = el("button", "btn btn-ghost btn-sm", "Back to Editor");
    backBtn.type = "button";
    backBtn.addEventListener("click", function () { setStep(2); });
    head.appendChild(backBtn);
    leftPlate.appendChild(head);

    var encoded = null;
    var encodeErr = null;
    if (built.ok) {
      try {
        var spMeta = classDoc.specs[state.activeSpec];
        encoded = codec.encodeProfile(
          profile,
          codesDoc,
          Object.assign({}, opts, {
            headerComments: [
              "Nem WoW Keybinds Builder (" + classDoc.name + " " + (spMeta ? spMeta.name : state.activeSpec) + " " + state.mode.toUpperCase() + ")",
              "Hardware: " + state.hardware + " | Reach: " + state.reach,
            ],
          })
        );
      } catch (e) {
        encodeErr = e.message;
      }
    }

    var statRow = el("div", "kb-stat-row");
    function addStat(val, lbl) {
      var box = el("div", "kb-stat-box");
      box.appendChild(el("span", "kb-stat-val", val));
      box.appendChild(el("span", "kb-stat-lbl", lbl));
      statRow.appendChild(box);
    }
    addStat(encoded ? encoded.crc32Hex : "BLOCKED", "CRC-32");
    addStat(String(built.message.slot.length), "Slots");
    addStat(String(built.message.bind.length), "Binds");
    addStat(String(built.message.macro.length), "Macros");
    leftPlate.appendChild(statRow);

    var actions = el("div", "kb-export-actions");

    if (!built.ok || encodeErr) {
      var errDiv = el("div", "kb-safety-err");
      errDiv.id = "kbExportError";
      errDiv.textContent = "Export blocked (fail-closed): " + (encodeErr || built.errors.join(" | "));
      leftPlate.appendChild(errDiv);
    } else {
      var area = el("textarea", "kb-export-textarea");
      area.id = "kbExportText";
      area.readOnly = true;
      area.setAttribute("aria-label", "Myslot v42 import string");
      area.value = encoded.text;
      leftPlate.appendChild(area);

      var copyBtn = el("button", "btn btn-primary btn-sm", "Copy Import String");
      copyBtn.id = "kbCopyImportBtn";
      copyBtn.type = "button";
      copyBtn.addEventListener("click", function () {
        copyTextToClipboard(encoded.text, area, "Copied Myslot v42 import string.");
      });
      actions.appendChild(copyBtn);

      var dlBtn = el("button", "btn btn-sm", "Download .txt");
      dlBtn.id = "kbDownloadTxtBtn";
      dlBtn.type = "button";
      dlBtn.addEventListener("click", function () {
        var fname = state.activeSpec + "-" + state.activeClass + "-" + state.mode + "-myslot.txt";
        downloadMyslotTxt(encoded.text, fname);
      });
      actions.appendChild(dlBtn);
    }

    // Always keep Cheat Sheet & JSON Preset buttons accessible even when export is blocked (F4)
    var cheatBtn = el("button", "btn btn-sm", "Printable Cheat Sheet");
    cheatBtn.id = "kbCheatSheetBtn";
    cheatBtn.type = "button";
    cheatBtn.addEventListener("click", function () {
      openCheatSheetModal(classDoc, profile, swapped, built.effectiveBinds);
    });
    actions.appendChild(cheatBtn);

    var copyPresetBtn = el("button", "btn btn-ghost btn-sm", "Copy JSON Preset");
    copyPresetBtn.id = "kbCopyPresetBtn";
    copyPresetBtn.type = "button";
    copyPresetBtn.addEventListener("click", function () {
      var presetJson = JSON.stringify(buildPortablePreset(), null, 2);
      copyTextToClipboard(presetJson, null, "Copied nem-keybind-preset-v1 JSON.");
    });
    actions.appendChild(copyPresetBtn);

    var importPresetBtn = el("button", "btn btn-ghost btn-sm", "Import JSON Preset");
    importPresetBtn.id = "kbImportPresetBtn";
    importPresetBtn.type = "button";
    importPresetBtn.addEventListener("click", openImportPresetModal);
    actions.appendChild(importPresetBtn);

    leftPlate.appendChild(actions);

    // Right column: Honest Backup-First /myslot Checklist (KB-F2)
    var rightPlate = el("div", "kb-plate");
    var rHead = el("div", "kb-plate-head");
    rHead.appendChild(el("h2", "", "Safe /myslot Import Checklist"));
    rHead.appendChild(el("span", "kb-tag kb-tag-orange", "Myslot 6.3.4"));
    rightPlate.appendChild(rHead);

    var ol = el("ol", "kb-checklist");

    var li1 = el("li");
    li1.appendChild(el("strong", "", "Back up first: "));
    li1.appendChild(
      document.createTextNode(
        "Type /myslot in World of Warcraft, click Export, and save your current profile text somewhere safe before importing."
      )
    );
    ol.appendChild(li1);

    var li2 = el("li");
    li2.appendChild(el("strong", "", "Omitted / UNBOUND binds keep their old key: "));
    li2.appendChild(
      document.createTextNode(
        "Myslot SetBinding only adds bindings. Any command omitted here (such as Focus Arena under 2-Side-Button or Standard 2-Button mouse presets) keeps its previous in-game key until you unbind it manually in WoW Options -> Keybindings."
      )
    );
    ol.appendChild(li2);

    var li3 = el("li");
    li3.appendChild(el("strong", "", "Toggled-off slots are cleared in game: "));
    li3.appendChild(
      document.createTextNode(
        "Under Myslot 6.3.4, omitting an action slot clears it in game unless its entire 12-slot bar is unchecked. Turning OFF Include zLeave (default on 11 classes), Include Skyriding (slots 121-126), or Include Trinket (slot 43) clears those slots. Shaman and Warlock preserve slot 46."
      )
    );
    ol.appendChild(li3);
    rightPlate.appendChild(ol);

    var adv = el("details", "kb-adv-details");
    adv.appendChild(el("summary", "", "Optional Advanced Warning: Myslot CLEAR before Import"));
    adv.appendChild(
      el(
        "p",
        "",
        "Do not use this by default: Myslot CLEAR wipes EVERY keybinding in World of Warcraft including movement (WASD), jump, chat, and map. If you specifically want a full wipe first, enable off-by-default \"Allow CLEAR before Import\" in Myslot Options, click the Import dropdown arrow, and choose \"CLEAR before Import\" -> \"Key Binding\". Recovery: re-import your /myslot Export backup or click Reset to Default in WoW Keybindings."
      )
    );
    rightPlate.appendChild(adv);

    mount.appendChild(leftPlate);
    mount.appendChild(rightPlate);
  }

  // --- Versioned localStorage Persistence (KB-F8) ---

  function saveState() {
    try {
      var payload = {
        schemaVersion: 1,
        activeClass: state.activeClass,
        activeSpec: state.activeSpec,
        compareClass: state.compareClass,
        compareSpec: state.compareSpec,
        mode: state.mode,
        hardware: state.hardware,
        reach: state.reach,
        includeSkyriding: state.includeSkyriding,
        includeTrinket: state.includeTrinket,
        includeZLeave: state.includeZLeave,
        keyOverrides: state.keyOverrides,
        spellSwaps: state.spellSwaps,
        bar1Page: state.bar1Page,
        zoneFilter: state.zoneFilter,
        onlyDiffs: state.onlyDiffs,
        showSecondaryBars: state.showSecondaryBars,
      };
      window.localStorage.setItem(codec.STORAGE_KEY, JSON.stringify(payload));
    } catch (_err) {
      // Ignore storage quota / private mode failures cleanly
    }
  }

  function loadPersistedState() {
    try {
      var raw = window.localStorage.getItem(codec.STORAGE_KEY);
      if (!raw) return false;
      var checked = codec.validateBuilderState(raw, { index: indexDoc, codes: codesDoc });
      if (!checked.ok || !checked.value) return false;
      var v = checked.value;
      state.activeClass = v.activeClass;
      state.activeSpec = v.activeSpec;
      state.compareClass = v.compareClass;
      state.compareSpec = v.compareSpec;
      state.mode = v.mode;
      state.hardware = v.hardware;
      state.reach = v.reach;
      state.includeSkyriding = v.includeSkyriding;
      state.includeTrinket = v.includeTrinket;
      state.includeZLeave = v.includeZLeave;
      state.keyOverrides = Object.assign({}, v.keyOverrides);
      state.spellSwaps = JSON.parse(JSON.stringify(v.spellSwaps));
      if (typeof v.bar1Page === "string") state.bar1Page = v.bar1Page;
      if (typeof v.zoneFilter === "string") state.zoneFilter = v.zoneFilter;
      if (typeof v.onlyDiffs === "boolean") state.onlyDiffs = v.onlyDiffs;
      if (typeof v.showSecondaryBars === "boolean") state.showSecondaryBars = v.showSecondaryBars;
      return true;
    } catch (_err) {
      return false;
    }
  }

  // --- Event Wiring ---

  function wireEvents() {
    var stepTabs = document.querySelectorAll(".kb-step-tab");
    for (var i = 0; i < stepTabs.length; i++) {
      stepTabs[i].addEventListener("click", function () {
        setStep(Number(this.getAttribute("data-step")));
      });
    }

    document.getElementById("kbModePvp").addEventListener("click", function () {
      state.mode = "pvp";
      renderAll();
    });
    document.getElementById("kbModePve").addEventListener("click", function () {
      state.mode = "pve";
      renderAll();
    });

    document.getElementById("kbToStep2Btn").addEventListener("click", function () {
      setStep(2);
    });
    document.getElementById("kbBackStep1Btn").addEventListener("click", function () {
      setStep(1);
    });
    document.getElementById("kbToStep3Btn").addEventListener("click", function () {
      setStep(3);
    });

    document.getElementById("kbViewHudBtn").addEventListener("click", function () {
      setView("hud");
    });
    document.getElementById("kbViewMatrixBtn").addEventListener("click", function () {
      setView("matrix");
    });

    document.getElementById("kbToggleSkyriding").addEventListener("change", function () {
      state.includeSkyriding = this.checked;
      renderAll();
    });
    document.getElementById("kbToggleTrinket").addEventListener("change", function () {
      state.includeTrinket = this.checked;
      renderAll();
    });
    document.getElementById("kbToggleZLeave").addEventListener("change", function () {
      state.includeZLeave = this.checked;
      renderAll();
    });

    document.getElementById("kbSecondaryToggleBtn").addEventListener("click", function () {
      state.showSecondaryBars = !state.showSecondaryBars;
      var body = document.getElementById("kbSecondaryBody");
      body.hidden = !state.showSecondaryBars;
      this.setAttribute("aria-expanded", state.showSecondaryBars ? "true" : "false");
      this.textContent = state.showSecondaryBars
        ? "Hide Bars 4-5 & Non-Bar Binds"
        : "Show Bars 4-5 & Non-Bar Binds";
    });

    document.getElementById("kbCaptureBtn").addEventListener("click", function () {
      if (state.capturing) stopCapture();
      else startCapture();
    });
    document.getElementById("kbOmitBindBtn").addEventListener("click", function () {
      applyKeyOverride(state.selectedTarget.command, "UNBOUND");
    });
    document.getElementById("kbResetSlotBtn").addEventListener("click", function () {
      applyKeyOverride(state.selectedTarget.command, null);
    });
    document.getElementById("kbSwapBtn").addEventListener("click", function () {
      if (state.selectedTarget.kind !== "slot") return;
      if (state.swapSourceSlotId !== null) {
        state.swapSourceSlotId = null;
        showToast("Spell swap cancelled.");
      } else {
        state.swapSourceSlotId = state.selectedTarget.slotId;
        showToast("Select a second slot to swap with slot " + state.swapSourceSlotId + ".");
      }
      renderAll();
    });

    document.getElementById("kbCompareSelect").addEventListener("change", function () {
      var parts = this.value.split("/");
      state.compareClass = parts[0];
      state.compareSpec = parts[1];
      ensureClassLoaded(state.compareClass).then(function () {
        renderAll();
      });
    });

    document.getElementById("kbOnlyDiffsToggle").addEventListener("change", function () {
      state.onlyDiffs = this.checked;
      renderAll();
    });

    var batchBtns = document.querySelectorAll("[data-batch-hw]");
    for (var b = 0; b < batchBtns.length; b++) {
      batchBtns[b].addEventListener("click", function () {
        applyPresetSwitch("hardware", this.getAttribute("data-batch-hw"));
      });
    }

    document.getElementById("kbResetAllBtn").addEventListener("click", function () {
      state.hardware = "mmo_f";
      state.reach = "standard";
      state.includeSkyriding = true;
      state.includeTrinket = true;
      state.includeZLeave = false;
      state.keyOverrides = {};
      state.spellSwaps = {};
      state.bar1Page = "normal";
      state.swapSourceSlotId = null;
      try {
        window.localStorage.removeItem(codec.STORAGE_KEY);
      } catch (_err) {
        // Ignore storage errors
      }
      renderAlertBanner([]);
      showToast("Reset all keybinds, swaps, and toggles to defaults.");
      renderAll();
    });

    document.getElementById("kbModalCloseBtn").addEventListener("click", closeModal);
    document.getElementById("kbModalBackdrop").addEventListener("click", function (ev) {
      if (ev.target === this) closeModal();
    });
    window.addEventListener("keydown", function (ev) {
      if (ev.key === "Escape" && !state.capturing) {
        closeModal();
      }
    });
  }

  // --- Bootstrap ---

  Promise.all([fetchJson("index.json"), fetchJson("Codes.json")])
    .then(function (results) {
      indexDoc = results[0];
      codesDoc = results[1];
      codesLookup = codec.buildCodesLookup(codesDoc);
      wireEvents();
      var restored = loadPersistedState();
      return ensureClassLoaded(state.activeClass).then(function () {
        if (restored) {
          setStep(2);
        } else {
          renderAll();
        }
      });
    })
    .catch(function (err) {
      renderAlertBanner(["Failed to initialize Keybind Builder: " + err.message]);
    });
})();
