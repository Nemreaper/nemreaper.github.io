import test from "node:test";
import assert from "node:assert/strict";
import crypto from "node:crypto";
import fs from "node:fs";
import path from "node:path";
import { createRequire } from "node:module";
import { fileURLToPath } from "node:url";

const require = createRequire(import.meta.url);
const codec = require("../assets/js/myslot-codec.js");

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const DATA_DIR = path.resolve(__dirname, "..", "assets", "data", "keybinds");

const INDEX = JSON.parse(fs.readFileSync(path.join(DATA_DIR, "index.json"), "utf8"));
const CODES_RAW = fs.readFileSync(path.join(DATA_DIR, "Codes.json"));
const CODES = JSON.parse(CODES_RAW.toString("utf8"));
const CODES_LOOKUP = codec.buildCodesLookup(CODES);

const CLASS_DOCS = new Map();
for (const cls of INDEX.classes) {
  const doc = JSON.parse(
    fs.readFileSync(path.join(DATA_DIR, "classes", `${cls.slug}.json`), "utf8")
  );
  CLASS_DOCS.set(cls.slug, doc);
}

function sha256Hex(str) {
  return crypto.createHash("sha256").update(str, "ascii").digest("hex");
}

function getProfile(classSlug, specSlug, mode) {
  return CLASS_DOCS.get(classSlug).specs[specSlug].modes[mode];
}

function makeBasePreset(overrides = {}) {
  return {
    schema: codec.PRESET_SCHEMA,
    activeClass: "hunter",
    activeSpec: "marksmanship",
    mode: "pvp",
    hardware: "mmo_f",
    reach: "standard",
    includeSkyriding: true,
    includeTrinket: true,
    includeZLeave: false,
    keyOverrides: {},
    spellSwaps: {},
    ...overrides,
  };
}

test("Static bundle invariants: 15 files, Codes.json 8,118 LF bytes, 80 profiles", () => {
  assert.equal(CODES_RAW.length, 8118);
  assert.equal(CODES_RAW.includes(0x0d), false, "Codes.json must be LF-only");
  assert.equal(INDEX.classes.length, 13);

  let profileCount = 0;
  for (const cls of INDEX.classes) {
    for (const sp of cls.specs) {
      profileCount += Object.keys(sp.modes).length;
    }
  }
  assert.equal(profileCount, 80);
});

test("80/80 byte-for-byte parity against index.json crc32Hex and base64Sha256", () => {
  let checked = 0;
  for (const cls of INDEX.classes) {
    const classDoc = CLASS_DOCS.get(cls.slug);
    for (const sp of cls.specs) {
      for (const [mode, meta] of Object.entries(sp.modes)) {
        const profile = classDoc.specs[sp.slug].modes[mode];
        const result = codec.encodeProfile(profile, CODES, {
          hardware: "mmo_f",
          reach: "standard",
          includeZLeave: true,
          includeSkyriding: true,
          includeTrinket: true,
          isYSyOverflow: classDoc.ySyOverflow,
          mirrorFormPages: classDoc.mirrorFormPages,
          classSlug: cls.slug,
          mode,
          headerComments: [`Class: ${cls.name} ${sp.name} (${mode.toUpperCase()})`],
        });

        assert.equal(
          result.crc32Hex,
          meta.crc32Hex,
          `CRC-32 mismatch for ${cls.slug}/${sp.slug}/${mode}`
        );
        assert.equal(
          sha256Hex(result.base64),
          meta.base64Sha256,
          `Base64 SHA-256 mismatch for ${cls.slug}/${sp.slug}/${mode}`
        );

        // Comment framing & 60-col wrap check (KB-N4)
        const lines = result.text.trimEnd().split("\n");
        assert.ok(lines[0].startsWith("# Myslot"));
        assert.equal(lines[lines.length - 1], "# END OF MYSLOT");
        const payloadLines = lines.filter((l) => !l.startsWith("#"));
        for (let i = 0; i < payloadLines.length - 1; i++) {
          assert.equal(payloadLines[i].length, 60);
        }

        // Round-trip decode verifies ver=42 and zero #15 name
        const decoded = codec.decodeMyslot(result.text);
        assert.equal(decoded.ver, 42);
        assert.equal("name" in decoded, false);
        checked++;
      }
    }
  }
  assert.equal(checked, 80);
});

test("Myslot 6.3.4 clearing & SetBinding semantics: zLeave, Skyriding, Trinket, UNBOUND", () => {
  const overflowSet = new Set(INDEX.ySyOverflowClasses);
  for (const cls of INDEX.classes) {
    const classDoc = CLASS_DOCS.get(cls.slug);
    const firstSpec = cls.specs[0].slug;
    const profile = classDoc.specs[firstSpec].modes.pvp;

    const encoded = codec.encodeProfile(profile, CODES, {
      includeZLeave: false,
      includeSkyriding: true,
      includeTrinket: true,
      isYSyOverflow: overflowSet.has(cls.name),
      mirrorFormPages: classDoc.mirrorFormPages,
      classSlug: cls.slug,
      mode: "pvp",
    });

    const decoded = codec.decodeMyslot(encoded.text);
    const hasSlot46 = decoded.slot.some((s) => s.id === 46);
    const hasZLeaveMacro = decoded.macro.some((m) => m.name === "zLeave");
    const hasBar4Btn10Bind = decoded.bind.some(
      (b) => (b.id === 65535 ? b.command : CODES_LOOKUP.cmdById[b.id]) === "MULTIACTIONBAR4BUTTON10"
    );

    if (overflowSet.has(cls.name)) {
      assert.equal(hasSlot46, true, `${cls.name} must preserve slot 46`);
      assert.equal(hasZLeaveMacro, false, `${cls.name} never has zLeave`);
      assert.equal(hasBar4Btn10Bind, true, `${cls.name} must preserve MULTIACTIONBAR4BUTTON10`);
    } else {
      assert.equal(hasSlot46, false, `${cls.name} must omit slot 46 when includeZLeave=false`);
      assert.equal(hasZLeaveMacro, false, `${cls.name} must omit zLeave macro`);
      assert.equal(hasBar4Btn10Bind, false, `${cls.name} must omit MULTIACTIONBAR4BUTTON10`);
    }
  }

  // Skyriding=false omits 121-126; Trinket=false omits 43; UNBOUND omits Bind record
  const hunterPvp = getProfile("hunter", "marksmanship", "pvp");
  const stripped = codec.encodeProfile(hunterPvp, CODES, {
    includeZLeave: false,
    includeSkyriding: false,
    includeTrinket: false,
    keyOverrides: { MULTIACTIONBAR4BUTTON1: "UNBOUND" },
    classSlug: "hunter",
    mode: "pvp",
  });
  const decStripped = codec.decodeMyslot(stripped.text);
  assert.equal(decStripped.slot.some((s) => s.id >= 121 && s.id <= 126), false);
  assert.equal(decStripped.slot.some((s) => s.id === 43), false);
  assert.equal(
    decStripped.bind.some(
      (b) => (b.id === 65535 ? b.command : CODES_LOOKUP.cmdById[b.id]) === "MULTIACTIONBAR4BUTTON1"
    ),
    false
  );
});

test("Exact 960/960 Rev 3 preset matrix: 0 duplicates, 0 OS binds, 0 Check A flips, 0 Check B shadows, 0 SHIFT-NUMPAD0..9", () => {
  const hardwares = ["mmo_f", "mmo_num", "side2", "std2"];
  const reaches = ["standard", "compact", "wide"];
  const shiftNumpadDigitRe = /^SHIFT-NUMPAD[0-9]$/;

  // Hard-coded expected Rev 3 preset tables (F7: never self-compare codec output against itself)
  const EXPECTED_REACH = {
    standard: {},
    compact: {
      ACTIONBUTTON5: "ALT-S",
      ACTIONBUTTON6: "ALT-D",
      MULTIACTIONBAR1BUTTON5: "SHIFT-S",
      MULTIACTIONBAR1BUTTON6: "SHIFT-SPACE",
    },
    wide: {
      MULTIACTIONBAR4BUTTON2: "7",
      MULTIACTIONBAR4BUTTON3: "8",
      MULTIACTIONBAR4BUTTON8: "9",
      MULTIACTIONBAR4BUTTON11: "0",
    },
  };
  const EXPECTED_SIDE2 = {
    MULTIACTIONBAR3BUTTON1: "ALT-Q",
    MULTIACTIONBAR3BUTTON2: "ALT-E",
    MULTIACTIONBAR3BUTTON3: "ALT-X",
    MULTIACTIONBAR3BUTTON4: "ALT-F",
    MULTIACTIONBAR3BUTTON5: "ALT-4",
    MULTIACTIONBAR3BUTTON6: "ALT-V",
    MULTIACTIONBAR3BUTTON7: "CTRL-Q",
    MULTIACTIONBAR3BUTTON8: "CTRL-E",
    MULTIACTIONBAR3BUTTON9: "CTRL-X",
    MULTIACTIONBAR3BUTTON10: "UNBOUND",
    MULTIACTIONBAR3BUTTON11: "UNBOUND",
    MULTIACTIONBAR3BUTTON12: "UNBOUND",
    TARGETARENA1: "ALT-F1",
    TARGETARENA2: "ALT-F2",
    TARGETARENA3: "ALT-F3",
    FOCUSARENA1: "UNBOUND",
    FOCUSARENA2: "UNBOUND",
    FOCUSARENA3: "UNBOUND",
  };
  const EXPECTED_HW = {
    mmo_f: {},
    mmo_num: {
      TARGETSELF: "NUMPAD1",
      TARGETPARTYMEMBER1: "NUMPAD2",
      TARGETPARTYMEMBER2: "NUMPAD3",
      TARGETPET: "CTRL-NUMPAD1",
      TARGETPARTYPET1: "CTRL-NUMPAD2",
      TARGETPARTYPET2: "CTRL-NUMPAD3",
      MULTIACTIONBAR3BUTTON1: "NUMPAD4",
      MULTIACTIONBAR3BUTTON2: "NUMPAD5",
      MULTIACTIONBAR3BUTTON3: "NUMPAD6",
      MULTIACTIONBAR3BUTTON4: "CTRL-NUMPAD4",
      MULTIACTIONBAR3BUTTON5: "CTRL-NUMPAD5",
      MULTIACTIONBAR3BUTTON6: "CTRL-NUMPAD6",
      TARGETARENA1: "NUMPAD7",
      TARGETARENA2: "NUMPAD8",
      TARGETARENA3: "NUMPAD9",
      FOCUSARENA1: "CTRL-NUMPAD7",
      FOCUSARENA2: "CTRL-NUMPAD8",
      FOCUSARENA3: "CTRL-NUMPAD9",
      MULTIACTIONBAR3BUTTON7: "NUMPAD0",
      MULTIACTIONBAR3BUTTON8: "NUMPADMINUS",
      MULTIACTIONBAR3BUTTON9: "NUMPADPLUS",
      MULTIACTIONBAR3BUTTON10: "CTRL-" + "NUMPAD0",
      MULTIACTIONBAR3BUTTON11: "SHIFT-NUMPADMINUS",
      MULTIACTIONBAR3BUTTON12: "SHIFT-NUMPADPLUS",
    },
    side2: EXPECTED_SIDE2,
    std2: {
      ...EXPECTED_SIDE2,
      MULTIACTIONBAR2BUTTON7: "BUTTON3",
      MULTIACTIONBAR2BUTTON8: "U",
    },
  };
  assert.deepEqual(codec.REACH_PRESETS, EXPECTED_REACH);
  assert.deepEqual(codec.HARDWARE_PRESETS, EXPECTED_HW);
  for (const [cmd, key] of Object.entries(EXPECTED_HW.mmo_num)) {
    assert.equal(
      shiftNumpadDigitRe.test(key),
      false,
      `mmo_num must not use SHIFT-NUMPAD0..9 (${cmd}=${key})`
    );
  }

  let totalMatrices = 0;
  for (const cls of INDEX.classes) {
    const classDoc = CLASS_DOCS.get(cls.slug);
    for (const sp of cls.specs) {
      for (const mode of Object.keys(sp.modes)) {
        const profile = classDoc.specs[sp.slug].modes[mode];
        for (const hardware of hardwares) {
          for (const reach of reaches) {
            const opts = {
              hardware,
              reach,
              includeZLeave: false,
              includeSkyriding: true,
              includeTrinket: true,
              isYSyOverflow: classDoc.ySyOverflow,
              mirrorFormPages: classDoc.mirrorFormPages,
              classSlug: cls.slug,
              mode,
            };
            const built = codec.buildAndValidateProfile(profile, CODES, opts);
            assert.equal(
              built.ok,
              true,
              `Matrix failed for ${cls.slug}/${sp.slug}/${mode} [${hardware}/${reach}]: ${built.errors.join("; ")}`
            );
            assert.equal(built.modImpact.flips.length, 0);
            assert.equal(built.modImpact.shadows.length, 0);

            // Verify every bound key is in Codes.json, not OS-reserved, not SHIFT-NUMPAD0..9
            for (const [cmd, key] of Object.entries(built.effectiveBinds)) {
              if (key === "UNBOUND") continue;
              assert.equal(codec.isForbiddenKey(key), false, `Forbidden key ${key} on ${cmd}`);
              assert.equal(shiftNumpadDigitRe.test(key), false, `SHIFT-NUMPAD0..9 on ${cmd}`);
              const parsed = codec.parseWoWKey(key);
              assert.ok(
                Object.prototype.hasOwnProperty.call(CODES_LOOKUP.idByKey, parsed.baseKey),
                `Key ${parsed.baseKey} missing from Codes.json`
              );
            }

            // Verify exact precedence against hard-coded Rev 3 tables: hardware > reach > base
            const hwTable = EXPECTED_HW[hardware];
            const reachTable = EXPECTED_REACH[reach];
            for (const [cmd, expectedKey] of Object.entries(hwTable)) {
              if (cmd in built.effectiveBinds) {
                assert.equal(built.effectiveBinds[cmd], expectedKey);
              }
            }
            for (const [cmd, expectedKey] of Object.entries(reachTable)) {
              if (cmd in built.effectiveBinds && !(cmd in hwTable)) {
                assert.equal(built.effectiveBinds[cmd], expectedKey);
              }
            }

            // Encode succeeds cleanly
            const enc = codec.encodeProfile(profile, CODES, opts);
            assert.ok(enc.crc32Hex.length === 8);
            totalMatrices++;
          }
        }
      }
    }
  }
  assert.equal(totalMatrices, 960);
});

test("Negative regression: Mage slot 66 (Cancel) swapped to slot 1 blocked by Check A (KB-F4)", () => {
  const magePvp = getProfile("mage", "arcane", "pvp");
  const effectiveBinds = codec.resolveEffectiveBinds(magePvp, CODES, {
    hardware: "mmo_f",
    reach: "standard",
  });
  const impact = codec.evaluateMacroModifierImpact(
    magePvp,
    effectiveBinds,
    { "1": 66, "66": 1 },
    CODES,
    { classSlug: "mage", mode: "pvp" }
  );
  assert.equal(impact.ok, false);
  assert.ok(impact.flips.some((f) => f.slotId === 1 && f.macroName === "Cancel"));

  assert.throws(
    () =>
      codec.encodeProfile(magePvp, CODES, {
        spellSwaps: { "1": 66, "66": 1 },
        classSlug: "mage",
        mode: "pvp",
      }),
    /Check A macro-modifier flip/
  );
});

test("Negative regression: Druid bare-[mod] slots 9/57 reject ALT-C/ALT-R and pass ALT-4/ALT-X (KB-F9)", () => {
  const druidPvp = getProfile("druid", "balance", "pvp");
  const druidDoc = CLASS_DOCS.get("druid");

  // Old Rev 2 side2 assignments ALT-C (slot 9 shadow) and ALT-R (slot 57 shadow) MUST fail Check B
  const badRes = codec.buildAndValidateProfile(druidPvp, CODES, {
    hardware: "side2",
    reach: "standard",
    keyOverrides: {
      MULTIACTIONBAR3BUTTON5: "ALT-C",
      MULTIACTIONBAR3BUTTON3: "ALT-R",
    },
    mirrorFormPages: druidDoc.mirrorFormPages,
    classSlug: "druid",
    mode: "pvp",
  });
  assert.equal(badRes.ok, false);
  assert.ok(
    badRes.modImpact.shadows.some((s) => s.slotId === 9 && s.shadowKey === "ALT-C"),
    "Must flag Druid slot 9 bare-[mod] ALT-C shadow"
  );
  assert.ok(
    badRes.modImpact.shadows.some((s) => s.slotId === 57 && s.shadowKey === "ALT-R"),
    "Must flag Druid slot 57 bare-[mod] ALT-R shadow"
  );

  // Rev 3 side2 (ALT-4 and ALT-X) MUST pass with 0 flips and 0 shadows
  const goodRes = codec.buildAndValidateProfile(druidPvp, CODES, {
    hardware: "side2",
    reach: "standard",
    mirrorFormPages: druidDoc.mirrorFormPages,
    classSlug: "druid",
    mode: "pvp",
  });
  assert.equal(goodRes.ok, true);
  assert.equal(goodRes.modImpact.flips.length, 0);
  assert.equal(goodRes.modImpact.shadows.length, 0);
});

test("Negative regression: Warlock slot 42 (B -> CTRL-B / ALT-B) blocked by Check A", () => {
  const lockPvp = getProfile("warlock", "affliction", "pvp");
  for (const badKey of ["CTRL-B", "ALT-B"]) {
    const res = codec.buildAndValidateProfile(lockPvp, CODES, {
      keyOverrides: { MULTIACTIONBAR4BUTTON6: badKey },
      isYSyOverflow: true,
      classSlug: "warlock",
      mode: "pvp",
    });
    assert.equal(res.ok, false, `Warlock slot 42 -> ${badKey} must fail`);
    assert.ok(res.modImpact.flips.some((f) => f.slotId === 42 && f.macroName === "Demon"));
  }
});

test("Negative regression: Warlock slot 56 (MWR) shadow binding CTRL-BUTTON5 and std2 CTRL-U (D8)", () => {
  const lockPvp = getProfile("warlock", "affliction", "pvp");

  // Under mmo_f, slot 56 is BUTTON5; binding another command to CTRL-BUTTON5 shadows [mod:ctrl]
  const resMmo = codec.buildAndValidateProfile(lockPvp, CODES, {
    hardware: "mmo_f",
    keyOverrides: { MULTIACTIONBAR4BUTTON1: "CTRL-BUTTON5" },
    isYSyOverflow: true,
    classSlug: "warlock",
    mode: "pvp",
  });
  assert.equal(resMmo.ok, false);
  assert.ok(
    resMmo.modImpact.shadows.some((s) => s.slotId === 56 && s.shadowKey === "CTRL-BUTTON5")
  );

  // Under std2, slot 56 is U; binding another command to CTRL-U shadows [mod:ctrl]
  const resStd2 = codec.buildAndValidateProfile(lockPvp, CODES, {
    hardware: "std2",
    keyOverrides: { MULTIACTIONBAR4BUTTON1: "CTRL-U" },
    isYSyOverflow: true,
    classSlug: "warlock",
    mode: "pvp",
  });
  assert.equal(resStd2.ok, false);
  assert.ok(
    resStd2.modImpact.shadows.some((s) => s.slotId === 56 && s.shadowKey === "CTRL-U")
  );
});

test("Bar 1 swap mirroring: Bonus Mirror 127-132, Druid forms 73-120, Rogue Stealth overrides preserved", () => {
  // Druid: swapping Bar 1 slot 1 and slot 2 mirrors across 73-120
  const druidPvp = getProfile("druid", "balance", "pvp");
  const druidSwapped = codec.applySpellSwaps(
    druidPvp,
    { "1": 2, "2": 1 },
    { mirrorFormPages: true, classSlug: "druid", mode: "pvp" }
  );
  const dMap = new Map(druidSwapped.slots.map((s) => [s.id, s]));
  for (const offset of [0, 72, 84, 96, 108]) {
    assert.equal(dMap.get(1 + offset).index, druidPvp.slot.find((s) => s.id === 2).index);
    assert.equal(dMap.get(2 + offset).index, druidPvp.slot.find((s) => s.id === 1).index);
  }

  // Rogue PvE: swapping Bar 1 slot 1 & slot 9 mirrors slot 1 -> 73, preserves Stealth override 81
  const roguePve = getProfile("rogue", "subtlety", "pve");
  const origSlot81 = roguePve.slot.find((s) => s.id === 81);
  const rogueSwapped = codec.applySpellSwaps(
    roguePve,
    { "1": 9, "9": 1 },
    { mirrorFormPages: false, classSlug: "rogue", mode: "pve" }
  );
  const rMap = new Map(rogueSwapped.slots.map((s) => [s.id, s]));
  assert.equal(rMap.get(73).index, roguePve.slot.find((s) => s.id === 9).index);
  assert.equal(rMap.get(81).index, origSlot81.index, "Rogue Stealth override 81 must be preserved");
  // Bonus mirror: slot 9 -> 129
  assert.equal(rMap.get(129).index, roguePve.slot.find((s) => s.id === 1).index);
});

test("Pre-encode fail-closed validators: byte limits, macro pools, PII regex, OS binds, duplicate keyOverrides (D3)", () => {
  const baseProfile = structuredClone(getProfile("warrior", "arms", "pvp"));

  // Duplicate keyOverrides rejected (D3)
  const dupRes = codec.buildAndValidateProfile(baseProfile, CODES, {
    keyOverrides: {
      MULTIACTIONBAR4BUTTON1: "ALT-7",
      MULTIACTIONBAR4BUTTON2: "ALT-7",
    },
  });
  assert.equal(dupRes.ok, false);
  assert.ok(dupRes.errors.some((e) => e.includes("Duplicate key in keyOverrides")));

  // ALT-F4 and META-* blocked
  for (const forbidden of ["ALT-F4", "META-1", "ALT-META-Q"]) {
    const res = codec.buildAndValidateProfile(baseProfile, CODES, {
      keyOverrides: { MULTIACTIONBAR4BUTTON1: forbidden },
    });
    assert.equal(res.ok, false);
  }

  // Macro body > 255 UTF-8 bytes
  const bigBody = structuredClone(baseProfile);
  bigBody.macro[0].body = "a".repeat(256);
  assert.equal(codec.buildAndValidateProfile(bigBody, CODES).ok, false);

  // Macro name > 16 UTF-8 bytes
  const bigName = structuredClone(baseProfile);
  bigName.macro[0].name = "12345678901234567";
  assert.equal(codec.buildAndValidateProfile(bigName, CODES).ok, false);

  // > 30 Character macros
  const tooManyChar = structuredClone(baseProfile);
  tooManyChar.macro = Array.from({ length: 31 }, (_, i) => ({
    id: 121 + (i % 30),
    name: `M${i}`,
    body: "/cast Charge",
    icon: "134400",
  }));
  assert.equal(codec.buildAndValidateProfile(tooManyChar, CODES).ok, false);

  // PII / unsafe pattern blocked (case-insensitive JS /i flag)
  const piiProfile = structuredClone(baseProfile);
  piiProfile.macro[0].body = "/say Tichondrius";
  assert.equal(codec.buildAndValidateProfile(piiProfile, CODES).ok, false);
});

test("Modifier order ALT-CTRL-SHIFT, legacy codes 107/108/109/110 (D4), and Codes.json fallbacks", () => {
  assert.deepEqual(codec.encodeModString("NONE"), { mod: 0, modmask: 0 });
  assert.deepEqual(codec.encodeModString("SHIFT"), { mod: 1, modmask: 4 });
  assert.deepEqual(codec.encodeModString("CTRL"), { mod: 2, modmask: 2 });
  assert.deepEqual(codec.encodeModString("ALT"), { mod: 3, modmask: 1 });
  assert.deepEqual(codec.encodeModString("CTRL-SHIFT"), { mod: 107, modmask: 6 });
  assert.deepEqual(codec.encodeModString("ALT-CTRL"), { mod: 108, modmask: 3 });
  assert.deepEqual(codec.encodeModString("ALT-SHIFT"), { mod: 109, modmask: 5 });
  assert.deepEqual(codec.encodeModString("ALT-CTRL-SHIFT"), { mod: 110, modmask: 7 });

  // Non-canonical input order normalizes to ALT-CTRL-SHIFT
  assert.deepEqual(codec.encodeModString("SHIFT-ALT-CTRL"), { mod: 110, modmask: 7 });

  // Legacy code decoding when modmask is omitted
  assert.equal(codec.decodeKeyObjToString({ key: 56, mod: 107 }, CODES_LOOKUP), "CTRL-SHIFT-1");
  assert.equal(codec.decodeKeyObjToString({ key: 56, mod: 108 }, CODES_LOOKUP), "ALT-CTRL-1");
  assert.equal(codec.decodeKeyObjToString({ key: 56, mod: 109 }, CODES_LOOKUP), "ALT-SHIFT-1");
  assert.equal(codec.decodeKeyObjToString({ key: 56, mod: 110 }, CODES_LOOKUP), "ALT-CTRL-SHIFT-1");

  // Codes.json fallback key=0 + keycode
  const customKeyObj = codec.encodeKeyStringToObj("ALT-F13", CODES_LOOKUP);
  assert.deepEqual(customKeyObj, { key: 0, mod: 3, modmask: 1, keycode: "F13" });
  assert.equal(codec.decodeKeyObjToString(customKeyObj, CODES_LOOKUP), "ALT-F13");
});

test("normalizeInputEvent unit suite: event.code, wheel, mouse, Escape, META/ALT-F4, unmapped codes (KB-F7, D4, D6)", () => {
  // Shift+Digit1 -> SHIFT-1 (never '!')
  const s1 = codec.normalizeInputEvent({
    type: "keydown",
    code: "Digit1",
    key: "!",
    shiftKey: true,
  });
  assert.equal(s1.key, "SHIFT-1");
  assert.equal(s1.modCode, 1);
  assert.equal(s1.modmask, 4);

  // Canonical ALT-CTRL-SHIFT order & legacy code 110 (D4)
  const acs = codec.normalizeInputEvent({
    type: "keydown",
    code: "KeyQ",
    shiftKey: true,
    ctrlKey: true,
    altKey: true,
  });
  assert.equal(acs.key, "ALT-CTRL-SHIFT-Q");
  assert.equal(acs.modCode, 110);
  assert.equal(acs.modmask, 7);

  // Numpad keys
  assert.equal(codec.normalizeInputEvent({ code: "Numpad0", ctrlKey: true }).key, "CTRL-NUMPAD0");
  assert.equal(codec.normalizeInputEvent({ code: "NumpadSubtract", shiftKey: true }).key, "SHIFT-NUMPADMINUS");
  assert.equal(codec.normalizeInputEvent({ code: "NumpadAdd", shiftKey: true }).key, "SHIFT-NUMPADPLUS");
  assert.equal(codec.normalizeInputEvent({ code: "NumpadDecimal" }).key, "NUMPADDECIMAL");
  assert.equal(codec.normalizeInputEvent({ code: "NumpadDivide" }).key, "NUMPADDIVIDE");
  assert.equal(codec.normalizeInputEvent({ code: "NumpadMultiply" }).key, "NUMPADMULTIPLY");

  // PrintScreen keyup-only support (D6)
  assert.equal(
    codec.normalizeInputEvent({ type: "keyup", code: "PrintScreen" }).key,
    "PRINTSCREEN"
  );

  // Wheel & Mouse
  assert.equal(codec.normalizeInputEvent({ type: "wheel", deltaY: -120 }).key, "MOUSEWHEELUP");
  assert.equal(codec.normalizeInputEvent({ type: "wheel", deltaY: 120, shiftKey: true }).key, "SHIFT-MOUSEWHEELDOWN");
  assert.equal(codec.normalizeInputEvent({ type: "mousedown", button: 1 }).key, "BUTTON3");
  assert.equal(codec.normalizeInputEvent({ type: "mousedown", button: 3 }).key, "BUTTON4");
  assert.equal(codec.normalizeInputEvent({ type: "mousedown", button: 4, ctrlKey: true }).key, "CTRL-BUTTON5");
  assert.equal(codec.normalizeInputEvent({ type: "mousedown", button: 0 }), null);
  assert.equal(codec.normalizeInputEvent({ type: "mousedown", button: 2 }), null);

  // Escape cancel & bare modifiers return null
  assert.deepEqual(codec.normalizeInputEvent({ code: "Escape" }), { cancelled: true });
  assert.equal(codec.normalizeInputEvent({ code: "ShiftLeft", shiftKey: true }), null);
  assert.equal(codec.normalizeInputEvent({ code: "ControlLeft", ctrlKey: true }), null);
  assert.equal(codec.normalizeInputEvent({ code: "AltLeft", altKey: true }), null);

  // Blocked OS binds
  assert.deepEqual(codec.normalizeInputEvent({ code: "KeyQ", metaKey: true }), { blocked: "META" });
  assert.deepEqual(codec.normalizeInputEvent({ code: "MetaLeft" }), { blocked: "META" });
  assert.deepEqual(codec.normalizeInputEvent({ code: "F4", altKey: true }), { blocked: "ALT-F4" });

  // Unmapped codes explicitly rejected (D6)
  for (const unmapped of ["Home", "End", "Backspace", "CapsLock", "ScrollLock"]) {
    const res = codec.normalizeInputEvent({ type: "keydown", code: unmapped });
    assert.equal(res.unsupported, true, `${unmapped} must be rejected`);
    assert.equal(res.code, unmapped);
  }

  // Browser-reserved combo list & detection
  assert.deepEqual(codec.BROWSER_RESERVED_COMBOS, [
    "CTRL-T",
    "CTRL-W",
    "CTRL-N",
    "CTRL-SHIFT-T",
    "CTRL-SHIFT-N",
    "CTRL-TAB",
    "ALT-TAB",
  ]);
  assert.equal(codec.normalizeInputEvent({ code: "KeyT", ctrlKey: true }).reserved, true);
  assert.equal(codec.normalizeInputEvent({ code: "KeyQ", altKey: true }).reserved, false);
});

test("State & preset schema validation: 64 KiB cap, __proto__, required fields (D5), duplicates (D3), permutation (D5), partial reset", () => {
  const hunterPvp = getProfile("hunter", "marksmanship", "pvp");
  const ctx = { index: INDEX, codes: CODES, profile: hunterPvp };

  // Valid preset passes
  const validPreset = makeBasePreset({
    keyOverrides: { MULTIACTIONBAR4BUTTON1: "ALT-7" },
    spellSwaps: { "hunter/marksmanship/pvp": { "1": 2, "2": 1 } },
  });
  assert.equal(codec.validatePreset(JSON.stringify(validPreset), ctx).ok, true);

  // Missing required field rejected (D5)
  const missingField = makeBasePreset();
  delete missingField.includeZLeave;
  const missRes = codec.validatePreset(missingField, ctx);
  assert.equal(missRes.ok, false);
  assert.ok(missRes.errors.some((e) => e.includes("Missing required preset key: includeZLeave")));

  // Duplicate keyOverrides rejected in preset validator (D3)
  const dupPreset = makeBasePreset({
    keyOverrides: {
      MULTIACTIONBAR4BUTTON1: "ALT-7",
      MULTIACTIONBAR4BUTTON2: "ALT-7",
    },
  });
  const dupRes = codec.validatePreset(dupPreset, ctx);
  assert.equal(dupRes.ok, false);
  assert.ok(dupRes.errors.some((e) => e.includes("Duplicate bound key in keyOverrides")));

  // Non-permutation spellSwaps rejected (D5)
  const badPerm1 = makeBasePreset({
    spellSwaps: { "hunter/marksmanship/pvp": { "1": 2 } },
  });
  assert.equal(codec.validatePreset(badPerm1, ctx).ok, false);

  const badPerm2 = makeBasePreset({
    spellSwaps: { "hunter/marksmanship/pvp": { "1": 2, "2": 2 } },
  });
  assert.equal(codec.validatePreset(badPerm2, ctx).ok, false);

  // > 65,536 UTF-8 byte cap rejected
  const oversized = JSON.stringify(makeBasePreset()) + " ".repeat(65537);
  const sizeRes = codec.validatePreset(oversized, ctx);
  assert.equal(sizeRes.ok, false);
  assert.ok(sizeRes.errors[0].includes("65,536"));

  // __proto__ / constructor / prototype injection rejected
  const protoJson =
    '{"__proto__":{"polluted":true},"schema":"nem-keybind-preset-v1","activeClass":"hunter","activeSpec":"marksmanship","mode":"pvp","hardware":"mmo_f","reach":"standard","includeSkyriding":true,"includeTrinket":true,"includeZLeave":false,"keyOverrides":{},"spellSwaps":{}}';
  assert.equal(codec.validatePreset(protoJson, ctx).ok, false);

  const nestedProto =
    '{"schema":"nem-keybind-preset-v1","activeClass":"hunter","activeSpec":"marksmanship","mode":"pvp","hardware":"mmo_f","reach":"standard","includeSkyriding":true,"includeTrinket":true,"includeZLeave":false,"keyOverrides":{"__proto__":"1"},"spellSwaps":{}}';
  assert.equal(codec.validatePreset(nestedProto, ctx).ok, false);

  // Unknown class/spec/mode/hardware/reach/command/key rejected
  assert.equal(codec.validatePreset(makeBasePreset({ activeClass: "bard" }), ctx).ok, false);
  assert.equal(codec.validatePreset(makeBasePreset({ activeSpec: "fake" }), ctx).ok, false);
  assert.equal(codec.validatePreset(makeBasePreset({ mode: "delve" }), ctx).ok, false);
  assert.equal(codec.validatePreset(makeBasePreset({ hardware: "trackball" }), ctx).ok, false);
  assert.equal(codec.validatePreset(makeBasePreset({ reach: "tiny" }), ctx).ok, false);
  assert.equal(
    codec.validatePreset(makeBasePreset({ keyOverrides: { FAKECMD: "1" } }), ctx).ok,
    false
  );
  assert.equal(
    codec.validatePreset(makeBasePreset({ keyOverrides: { ACTIONBUTTON1: "HOME" } }), ctx).ok,
    false
  );

  // Builder state round-trip (nem_keybind_builder_state_v1)
  const state = {
    schemaVersion: 1,
    activeClass: "hunter",
    activeSpec: "marksmanship",
    compareClass: "rogue",
    compareSpec: "subtlety",
    mode: "pvp",
    hardware: "side2",
    reach: "compact",
    includeSkyriding: true,
    includeTrinket: true,
    includeZLeave: false,
    keyOverrides: { MULTIACTIONBAR4BUTTON1: "ALT-7" },
    spellSwaps: { "hunter/marksmanship/pvp": { "1": 2, "2": 1 } },
    bar1Page: "normal",
    zoneFilter: "all",
    onlyDiffs: false,
    showSecondaryBars: true,
  };
  assert.equal(codec.validateBuilderState(JSON.stringify(state), ctx).ok, true);
  assert.equal(
    codec.validateBuilderState({ ...state, schemaVersion: 2 }, ctx).ok,
    false
  );

  // Partial override reset helper on hardware/reach change
  const { nextOverrides, clearedCommands } = codec.clearOverridesForPresetChange(
    {
      MULTIACTIONBAR3BUTTON1: "ALT-9", // in side2 -> cleared
      MULTIACTIONBAR4BUTTON1: "ALT-7", // NOT in side2 -> preserved
    },
    "hardware",
    "side2"
  );
  assert.deepEqual(clearedCommands, ["MULTIACTIONBAR3BUTTON1"]);
  assert.deepEqual(nextOverrides, { MULTIACTIONBAR4BUTTON1: "ALT-7" });
});

test("F1: Reject swaps involving omitted slots (46, 43, 121-126) and dangling macro references", () => {
  const hunterPvp = getProfile("hunter", "marksmanship", "pvp");

  // Slot 46 (zLeave) omitted by default on non-overflow class
  const res46 = codec.buildAndValidateProfile(hunterPvp, CODES, {
    includeZLeave: false,
    spellSwaps: { "1": 46, "46": 1 },
    classSlug: "hunter",
    mode: "pvp",
  });
  assert.equal(res46.ok, false);
  assert.ok(res46.errors.some((e) => e.includes("Cannot swap omitted slot")));

  // Slot 43 (Trinket) omitted when includeTrinket=false
  const res43 = codec.buildAndValidateProfile(hunterPvp, CODES, {
    includeTrinket: false,
    spellSwaps: { "1": 43, "43": 1 },
    classSlug: "hunter",
    mode: "pvp",
  });
  assert.equal(res43.ok, false);
  assert.ok(res43.errors.some((e) => e.includes("Cannot swap omitted slot")));

  // Slots 121-126 (Skyriding) omitted when includeSkyriding=false
  const res121 = codec.buildAndValidateProfile(hunterPvp, CODES, {
    includeSkyriding: false,
    spellSwaps: { "1": 121, "121": 1 },
    classSlug: "hunter",
    mode: "pvp",
  });
  assert.equal(res121.ok, false);
  assert.ok(res121.errors.some((e) => e.includes("Cannot swap omitted slot")));

  // Pre-encode dangling macro-reference invariant
  const brokenMacroProfile = structuredClone(hunterPvp);
  brokenMacroProfile.slot[0] = { id: 1, type: 3, index: 999 };
  const danglingRes = codec.buildAndValidateProfile(brokenMacroProfile, CODES, {
    classSlug: "hunter",
    mode: "pvp",
  });
  assert.equal(danglingRes.ok, false);
  assert.ok(danglingRes.errors.some((e) => e.includes("missing macro ID 999")));
});

test("F5: Druid form-page swap after Bar 1 swap preserves valid permutation and swaps displayed spells", () => {
  const druidPvp = getProfile("druid", "balance", "pvp");
  const opts = { mirrorFormPages: true, classSlug: "druid", mode: "pvp" };

  // Step 1: Swap Bar 1 slots 1 <-> 2
  const afterBar1 = codec.computeNextSpellSwaps(druidPvp, {}, 1, 2, opts);
  assert.deepEqual(afterBar1, { "1": 2, "2": 1 });

  // Step 2: Swap Cat Form slots 73 <-> 74 (currently mirroring 2 and 1)
  const afterForm = codec.computeNextSpellSwaps(druidPvp, afterBar1, 73, 74, opts);
  const applied = codec.applySpellSwaps(druidPvp, afterForm, opts);
  const sMap = new Map(applied.slots.map((s) => [s.id, s]));
  // Bar 1 still has 1=orig(2), 2=orig(1)
  assert.equal(sMap.get(1).index, druidPvp.slot.find((s) => s.id === 2).index);
  assert.equal(sMap.get(2).index, druidPvp.slot.find((s) => s.id === 1).index);
  // Cat Form 73 and 74 swapped back to 73=orig(73)=orig(1), 74=orig(74)=orig(2)!
  assert.equal(sMap.get(73).index, druidPvp.slot.find((s) => s.id === 73).index);
  assert.equal(sMap.get(74).index, druidPvp.slot.find((s) => s.id === 74).index);

  // Must pass strict preset permutation validation (D5)
  const preset = makeBasePreset({
    activeClass: "druid",
    activeSpec: "balance",
    mode: "pvp",
    spellSwaps: { "druid/balance/pvp": afterForm },
  });
  assert.equal(
    codec.validatePreset(preset, { index: INDEX, codes: CODES, profile: druidPvp }).ok,
    true
  );
});

test("F6 + F7: validatePreset rejects absent profile slots and Mage 66 -> 1 Check A flip", () => {
  // F6: Warrior has no slot 80; swap cycle referencing absent slot 80 must be rejected
  const warriorPvp = getProfile("warrior", "arms", "pvp");
  const absentSlotPreset = makeBasePreset({
    activeClass: "warrior",
    activeSpec: "arms",
    mode: "pvp",
    spellSwaps: { "warrior/arms/pvp": { "1": 80, "80": 1 } },
  });
  const absentRes = codec.validatePreset(absentSlotPreset, {
    index: INDEX,
    codes: CODES,
    profile: warriorPvp,
  });
  assert.equal(absentRes.ok, false);
  assert.ok(absentRes.errors.some((e) => e.includes("absent from profile")));

  // F7: Mage slot 66 -> 1 Check A flip rejected directly through validatePreset
  const magePvp = getProfile("mage", "arcane", "pvp");
  const mageBadPreset = makeBasePreset({
    activeClass: "mage",
    activeSpec: "arcane",
    mode: "pvp",
    spellSwaps: { "mage/arcane/pvp": { "1": 66, "66": 1 } },
  });
  const mageRes = codec.validatePreset(mageBadPreset, {
    index: INDEX,
    codes: CODES,
    profile: magePvp,
  });
  assert.equal(mageRes.ok, false);
  assert.ok(mageRes.errors.some((e) => e.includes("Check A macro-modifier flip")));
});
