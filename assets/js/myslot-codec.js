/* Pure-JS Myslot v42 codec, macro-modifier evaluator, Rev 3 preset tables,
 * input normalizer, and strict state/preset schema validator.
 * Zero dependencies, strict CSP safe (pure data codec, no DOM access).
 * Works identically in browsers (window.NemMyslotCodec) and Node.js (module.exports).
 */
(function (root, factory) {
  if (typeof module === "object" && module.exports) {
    module.exports = factory();
  } else {
    root.NemMyslotCodec = factory();
  }
})(typeof globalThis !== "undefined" ? globalThis : this, function () {
  "use strict";

  var MYSLOT_VERSION = 42;
  var HEADER = new Uint8Array([42, 86, 4, 22]);
  var STORAGE_KEY = "nem_keybind_builder_state_v1";
  var PRESET_SCHEMA = "nem-keybind-preset-v1";
  var MAX_PRESET_BYTES = 65536;
  var MAX_MACRO_BODY_BYTES = 255;
  var MAX_MACRO_NAME_BYTES = 16;
  var MAX_GENERAL_MACRO_ID = 120;
  var MIN_CHARACTER_MACRO_ID = 121;
  var MAX_CHARACTER_MACRO_ID = 150;
  var MAX_CHARACTER_MACROS = 30;

  var UNSAFE_PII_RE = /(?:MTSB|[A-Z]:\\|\bDavid\w*|kellogg|tichondrius|82593758|\d{8}#\d)/i;

  var MOD_ALT = 1;
  var MOD_CTRL = 2;
  var MOD_SHIFT = 4;
  var MOD_META = 8;
  var MOD_ORDER = Object.freeze(["ALT", "CTRL", "SHIFT"]);

  var MOD_BITS = Object.freeze({
    ALT: MOD_ALT,
    CTRL: MOD_CTRL,
    SHIFT: MOD_SHIFT,
    META: MOD_META,
  });

  // Canonical WoW modifier order (ALT-CTRL-SHIFT) and Myslot legacy mod codes (D4)
  var MOD_STRING_TO_CODE = Object.freeze({
    NONE: 0,
    SHIFT: 1,
    CTRL: 2,
    ALT: 3,
    META: 4,
    "CTRL-SHIFT": 107,
    "ALT-CTRL": 108,
    "ALT-SHIFT": 109,
    "ALT-CTRL-SHIFT": 110,
    CUSTOM: 255,
  });

  var MOD_CODE_TO_STRING = Object.freeze({
    0: "NONE",
    1: "SHIFT",
    2: "CTRL",
    3: "ALT",
    4: "META",
    100: "CTRL-SHIFT",
    101: "ALT-SHIFT",
    106: "ALT-CTRL",
    107: "CTRL-SHIFT",
    108: "ALT-CTRL",
    109: "ALT-SHIFT",
    110: "ALT-CTRL-SHIFT",
    111: "ALT-CTRL-SHIFT",
    112: "ALT-CTRL-SHIFT",
    113: "ALT-CTRL-SHIFT",
    114: "ALT-CTRL-SHIFT",
    115: "ALT-CTRL-SHIFT",
  });

  var REACH_PRESETS = Object.freeze({
    standard: Object.freeze({}),
    compact: Object.freeze({
      ACTIONBUTTON5: "ALT-S",
      ACTIONBUTTON6: "ALT-D",
      MULTIACTIONBAR1BUTTON5: "SHIFT-S",
      MULTIACTIONBAR1BUTTON6: "SHIFT-SPACE",
    }),
    wide: Object.freeze({
      MULTIACTIONBAR4BUTTON2: "7",
      MULTIACTIONBAR4BUTTON3: "8",
      MULTIACTIONBAR4BUTTON8: "9",
      MULTIACTIONBAR4BUTTON11: "0",
    }),
  });

  var SIDE2_PRESET = Object.freeze({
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
  });

  var HARDWARE_PRESETS = Object.freeze({
    mmo_f: Object.freeze({}),
    mmo_num: Object.freeze({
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
      MULTIACTIONBAR3BUTTON10: "CTRL-NUMPAD0",
      MULTIACTIONBAR3BUTTON11: "SHIFT-NUMPADMINUS",
      MULTIACTIONBAR3BUTTON12: "SHIFT-NUMPADPLUS",
    }),
    side2: SIDE2_PRESET,
    std2: Object.freeze(
      Object.assign({}, SIDE2_PRESET, {
        MULTIACTIONBAR2BUTTON7: "BUTTON3",
        MULTIACTIONBAR2BUTTON8: "U",
      })
    ),
  });

  var BROWSER_RESERVED_COMBOS = Object.freeze([
    "CTRL-T",
    "CTRL-W",
    "CTRL-N",
    "CTRL-SHIFT-T",
    "CTRL-SHIFT-N",
    "CTRL-TAB",
    "ALT-TAB",
  ]);

  // Note (D6): PrintScreen fires keyup-only on Windows/browsers; normalizeInputEvent
  // accepts both keyup and keydown for PrintScreen. Unmapped codes (Home, End,
  // Backspace, CapsLock, etc.) are explicitly rejected.
  var CODE_TO_WOW_KEY = Object.freeze({
    Digit0: "0",
    Digit1: "1",
    Digit2: "2",
    Digit3: "3",
    Digit4: "4",
    Digit5: "5",
    Digit6: "6",
    Digit7: "7",
    Digit8: "8",
    Digit9: "9",
    KeyA: "A",
    KeyB: "B",
    KeyC: "C",
    KeyD: "D",
    KeyE: "E",
    KeyF: "F",
    KeyG: "G",
    KeyH: "H",
    KeyI: "I",
    KeyJ: "J",
    KeyK: "K",
    KeyL: "L",
    KeyM: "M",
    KeyN: "N",
    KeyO: "O",
    KeyP: "P",
    KeyQ: "Q",
    KeyR: "R",
    KeyS: "S",
    KeyT: "T",
    KeyU: "U",
    KeyV: "V",
    KeyW: "W",
    KeyX: "X",
    KeyY: "Y",
    KeyZ: "Z",
    F1: "F1",
    F2: "F2",
    F3: "F3",
    F4: "F4",
    F5: "F5",
    F6: "F6",
    F7: "F7",
    F8: "F8",
    F9: "F9",
    F10: "F10",
    F11: "F11",
    F12: "F12",
    Backquote: "`",
    Minus: "-",
    Equal: "=",
    BracketLeft: "[",
    BracketRight: "]",
    Backslash: "\\",
    Comma: ",",
    Period: ".",
    Slash: "/",
    Space: "SPACE",
    Tab: "TAB",
    Enter: "ENTER",
    NumpadEnter: "ENTER",
    NumLock: "NUMLOCK",
    PageDown: "PAGEDOWN",
    PageUp: "PAGEUP",
    Delete: "DELETE",
    Insert: "INSERT",
    ArrowDown: "DOWN",
    ArrowRight: "RIGHT",
    ArrowUp: "UP",
    ArrowLeft: "LEFT",
    PrintScreen: "PRINTSCREEN",
    Numpad0: "NUMPAD0",
    Numpad1: "NUMPAD1",
    Numpad2: "NUMPAD2",
    Numpad3: "NUMPAD3",
    Numpad4: "NUMPAD4",
    Numpad5: "NUMPAD5",
    Numpad6: "NUMPAD6",
    Numpad7: "NUMPAD7",
    Numpad8: "NUMPAD8",
    Numpad9: "NUMPAD9",
    NumpadDecimal: "NUMPADDECIMAL",
    NumpadDivide: "NUMPADDIVIDE",
    NumpadMultiply: "NUMPADMULTIPLY",
    NumpadSubtract: "NUMPADMINUS",
    NumpadAdd: "NUMPADPLUS",
  });

  var BARE_MODIFIER_CODES = Object.freeze({
    ShiftLeft: true,
    ShiftRight: true,
    ControlLeft: true,
    ControlRight: true,
    AltLeft: true,
    AltRight: true,
  });

  var META_KEY_CODES = Object.freeze({
    MetaLeft: true,
    MetaRight: true,
    OSLeft: true,
    OSRight: true,
  });

  var FORBIDDEN_OBJECT_KEY_SET = new Set(["__proto__", "constructor", "prototype"]);

  var PRESET_REQUIRED_KEYS = Object.freeze([
    "schema",
    "activeClass",
    "activeSpec",
    "mode",
    "hardware",
    "reach",
    "includeSkyriding",
    "includeTrinket",
    "includeZLeave",
    "keyOverrides",
    "spellSwaps",
  ]);

  var STATE_ALLOWED_KEYS = Object.freeze([
    "schemaVersion",
    "activeClass",
    "activeSpec",
    "compareClass",
    "compareSpec",
    "mode",
    "hardware",
    "reach",
    "includeSkyriding",
    "includeTrinket",
    "includeZLeave",
    "keyOverrides",
    "spellSwaps",
    "bar1Page",
    "zoneFilter",
    "onlyDiffs",
    "showSecondaryBars",
  ]);

  // --- UTF-8 & Base64 helpers ---

  var textEncoder = new TextEncoder();
  var textDecoder = new TextDecoder("utf-8", { fatal: true });

  function utf8Encode(str) {
    return textEncoder.encode(String(str));
  }

  function utf8Decode(bytes) {
    return textDecoder.decode(bytes);
  }

  function utf8ByteLength(str) {
    return utf8Encode(str).length;
  }

  var B64_ALPHABET = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
  var B64_LOOKUP = new Int16Array(128).fill(-1);
  for (var bi = 0; bi < B64_ALPHABET.length; bi++) {
    B64_LOOKUP[B64_ALPHABET.charCodeAt(bi)] = bi;
  }

  function base64Encode(bytes) {
    var out = [];
    var len = bytes.length;
    for (var i = 0; i < len; i += 3) {
      var b0 = bytes[i];
      var b1 = i + 1 < len ? bytes[i + 1] : 0;
      var b2 = i + 2 < len ? bytes[i + 2] : 0;
      var triple = (b0 << 16) | (b1 << 8) | b2;
      out.push(
        B64_ALPHABET[(triple >> 18) & 63],
        B64_ALPHABET[(triple >> 12) & 63],
        i + 1 < len ? B64_ALPHABET[(triple >> 6) & 63] : "=",
        i + 2 < len ? B64_ALPHABET[triple & 63] : "="
      );
    }
    return out.join("");
  }

  function base64Decode(str) {
    var clean = str.replace(/\s+/g, "");
    if (clean.length % 4 !== 0) {
      throw new Error("Invalid Base64 length");
    }
    var pad = clean.endsWith("==") ? 2 : clean.endsWith("=") ? 1 : 0;
    var outLen = (clean.length / 4) * 3 - pad;
    var out = new Uint8Array(outLen);
    var oi = 0;
    for (var i = 0; i < clean.length; i += 4) {
      var c0 = clean.charCodeAt(i);
      var c1 = clean.charCodeAt(i + 1);
      var c2 = clean.charCodeAt(i + 2);
      var c3 = clean.charCodeAt(i + 3);
      var v0 = c0 < 128 ? B64_LOOKUP[c0] : -1;
      var v1 = c1 < 128 ? B64_LOOKUP[c1] : -1;
      var v2 = c2 === 61 ? 0 : c2 < 128 ? B64_LOOKUP[c2] : -1;
      var v3 = c3 === 61 ? 0 : c3 < 128 ? B64_LOOKUP[c3] : -1;
      if (v0 < 0 || v1 < 0 || v2 < 0 || v3 < 0) {
        throw new Error("Invalid Base64 character");
      }
      var triple = (v0 << 18) | (v1 << 12) | (v2 << 6) | v3;
      if (oi < outLen) out[oi++] = (triple >> 16) & 255;
      if (oi < outLen) out[oi++] = (triple >> 8) & 255;
      if (oi < outLen) out[oi++] = triple & 255;
    }
    return out;
  }

  function wrap60(str) {
    var lines = [];
    for (var i = 0; i < str.length; i += 60) {
      lines.push(str.slice(i, i + 60));
    }
    return lines.join("\n");
  }

  // --- IEEE CRC-32 ---

  var CRC32_TABLE = (function () {
    var table = new Uint32Array(256);
    for (var n = 0; n < 256; n++) {
      var c = n;
      for (var k = 0; k < 8; k++) {
        c = (c & 1) !== 0 ? 0xedb88320 ^ (c >>> 1) : c >>> 1;
      }
      table[n] = c >>> 0;
    }
    return table;
  })();

  function crc32(bytes) {
    var c = 0xffffffff;
    for (var i = 0; i < bytes.length; i++) {
      c = CRC32_TABLE[(c ^ bytes[i]) & 0xff] ^ (c >>> 8);
    }
    return (c ^ 0xffffffff) >>> 0;
  }

  function checksum(bodyBytes) {
    var buf = new Uint8Array(8 + bodyBytes.length);
    buf.set(HEADER, 0);
    // bytes 4..7 are 0
    buf.set(bodyBytes, 8);
    var sum = crc32(buf);
    return new Uint8Array([
      (sum >>> 24) & 0xff,
      (sum >>> 16) & 0xff,
      (sum >>> 8) & 0xff,
      sum & 0xff,
    ]);
  }

  function bytesToHex(bytes) {
    var out = "";
    for (var i = 0; i < bytes.length; i++) {
      out += bytes[i].toString(16).padStart(2, "0");
    }
    return out;
  }

  // --- Proto2 Writer / Reader (Myslot v42 exact schema) ---

  function ProtoWriter() {
    this.chunks = [];
    this.length = 0;
  }

  ProtoWriter.prototype.pushByte = function (b) {
    var a = new Uint8Array([b & 0xff]);
    this.chunks.push(a);
    this.length += 1;
  };

  ProtoWriter.prototype.pushBytes = function (bytes) {
    if (bytes.length === 0) return;
    this.chunks.push(bytes);
    this.length += bytes.length;
  };

  ProtoWriter.prototype.writeVarint = function (value) {
    var v = value >>> 0;
    var tmp = [];
    while (v > 0x7f) {
      tmp.push((v & 0x7f) | 0x80);
      v = v >>> 7;
    }
    tmp.push(v & 0x7f);
    this.pushBytes(new Uint8Array(tmp));
  };

  ProtoWriter.prototype.writeTag = function (fieldNumber, wireType) {
    this.writeVarint(((fieldNumber << 3) | wireType) >>> 0);
  };

  ProtoWriter.prototype.writeUint32 = function (fieldNumber, value) {
    this.writeTag(fieldNumber, 0);
    this.writeVarint(value >>> 0);
  };

  ProtoWriter.prototype.writeString = function (fieldNumber, str) {
    var bytes = utf8Encode(str);
    this.writeTag(fieldNumber, 2);
    this.writeVarint(bytes.length);
    this.pushBytes(bytes);
  };

  ProtoWriter.prototype.writeMessage = function (fieldNumber, msgBytes) {
    this.writeTag(fieldNumber, 2);
    this.writeVarint(msgBytes.length);
    this.pushBytes(msgBytes);
  };

  ProtoWriter.prototype.toBytes = function () {
    var out = new Uint8Array(this.length);
    var offset = 0;
    for (var i = 0; i < this.chunks.length; i++) {
      out.set(this.chunks[i], offset);
      offset += this.chunks[i].length;
    }
    return out;
  };

  function encodeSlotProto(slot) {
    var w = new ProtoWriter();
    w.writeUint32(1, slot.id);
    w.writeUint32(2, slot.type);
    w.writeUint32(3, slot.index);
    if (Object.prototype.hasOwnProperty.call(slot, "strindex") && slot.strindex !== undefined) {
      w.writeString(4, slot.strindex);
    }
    return w.toBytes();
  }

  function encodeKeyProto(k) {
    var w = new ProtoWriter();
    w.writeUint32(1, k.key);
    w.writeUint32(2, k.mod);
    if (Object.prototype.hasOwnProperty.call(k, "modmask") && k.modmask !== undefined) {
      w.writeUint32(3, k.modmask);
    }
    if (Object.prototype.hasOwnProperty.call(k, "keycode") && k.keycode !== undefined) {
      w.writeString(15, k.keycode);
    }
    return w.toBytes();
  }

  function encodeBindProto(bind) {
    var w = new ProtoWriter();
    w.writeUint32(1, bind.id);
    if (bind.key1) {
      w.writeMessage(2, encodeKeyProto(bind.key1));
    }
    if (bind.key2) {
      w.writeMessage(3, encodeKeyProto(bind.key2));
    }
    if (Array.isArray(bind.keys)) {
      for (var i = 0; i < bind.keys.length; i++) {
        w.writeMessage(4, encodeKeyProto(bind.keys[i]));
      }
    }
    if (Object.prototype.hasOwnProperty.call(bind, "command") && bind.command !== undefined) {
      w.writeString(15, bind.command);
    }
    return w.toBytes();
  }

  function encodeMacroProto(macro) {
    var w = new ProtoWriter();
    w.writeString(1, macro.name);
    w.writeString(2, macro.body);
    w.writeUint32(3, macro.id);
    w.writeString(4, macro.icon);
    return w.toBytes();
  }

  function encodeClickBindingProto(cb) {
    var w = new ProtoWriter();
    w.writeUint32(1, cb.type);
    w.writeUint32(2, cb.actionID);
    if (Object.prototype.hasOwnProperty.call(cb, "button") && cb.button !== undefined) {
      w.writeString(3, cb.button);
    }
    if (Object.prototype.hasOwnProperty.call(cb, "modifiers") && cb.modifiers !== undefined) {
      w.writeUint32(4, cb.modifiers);
    }
    return w.toBytes();
  }

  function encodeCVarProto(cv) {
    var w = new ProtoWriter();
    if (Object.prototype.hasOwnProperty.call(cv, "name") && cv.name !== undefined) {
      w.writeString(1, cv.name);
    }
    if (Object.prototype.hasOwnProperty.call(cv, "value") && cv.value !== undefined) {
      w.writeString(2, cv.value);
    }
    return w.toBytes();
  }

  function encodeCharactorProto(msg) {
    var w = new ProtoWriter();
    var i;
    var slots = Array.isArray(msg.slot) ? msg.slot : [];
    for (i = 0; i < slots.length; i++) {
      w.writeMessage(1, encodeSlotProto(slots[i]));
    }
    var binds = Array.isArray(msg.bind) ? msg.bind : [];
    for (i = 0; i < binds.length; i++) {
      w.writeMessage(2, encodeBindProto(binds[i]));
    }
    var macros = Array.isArray(msg.macro) ? msg.macro : [];
    for (i = 0; i < macros.length; i++) {
      w.writeMessage(3, encodeMacroProto(macros[i]));
    }
    if (Array.isArray(msg.petslot)) {
      for (i = 0; i < msg.petslot.length; i++) {
        w.writeMessage(4, encodeSlotProto(msg.petslot[i]));
      }
    }
    if (typeof msg.cooldownManager === "string") {
      w.writeString(5, msg.cooldownManager);
    }
    if (Array.isArray(msg.clickBinding)) {
      for (i = 0; i < msg.clickBinding.length; i++) {
        w.writeMessage(6, encodeClickBindingProto(msg.clickBinding[i]));
      }
    }
    if (Array.isArray(msg.cvar)) {
      for (i = 0; i < msg.cvar.length; i++) {
        w.writeMessage(7, encodeCVarProto(msg.cvar[i]));
      }
    }
    // Always #14 ver = 42; NEVER emit #15 name.
    w.writeUint32(14, MYSLOT_VERSION);
    return w.toBytes();
  }

  function ProtoReader(bytes) {
    this.bytes = bytes;
    this.pos = 0;
  }

  ProtoReader.prototype.eof = function () {
    return this.pos >= this.bytes.length;
  };

  ProtoReader.prototype.readVarint = function () {
    var result = 0;
    var shift = 0;
    while (this.pos < this.bytes.length) {
      var b = this.bytes[this.pos++];
      result = (result | ((b & 0x7f) << shift)) >>> 0;
      if ((b & 0x80) === 0) return result;
      shift += 7;
      if (shift > 35) throw new Error("Varint overflow");
    }
    throw new Error("Truncated varint");
  };

  ProtoReader.prototype.readLengthDelimited = function () {
    var len = this.readVarint();
    if (this.pos + len > this.bytes.length) {
      throw new Error("Truncated length-delimited field");
    }
    var slice = this.bytes.subarray(this.pos, this.pos + len);
    this.pos += len;
    return slice;
  };

  ProtoReader.prototype.skip = function (wireType) {
    if (wireType === 0) {
      this.readVarint();
    } else if (wireType === 1) {
      this.pos += 8;
    } else if (wireType === 2) {
      this.readLengthDelimited();
    } else if (wireType === 5) {
      this.pos += 4;
    } else {
      throw new Error("Unsupported wire type: " + wireType);
    }
  };

  function decodeSlotProto(bytes) {
    var r = new ProtoReader(bytes);
    var out = {};
    while (!r.eof()) {
      var tag = r.readVarint();
      var fn = tag >>> 3;
      var wt = tag & 7;
      if (fn === 1 && wt === 0) out.id = r.readVarint();
      else if (fn === 2 && wt === 0) out.type = r.readVarint();
      else if (fn === 3 && wt === 0) out.index = r.readVarint();
      else if (fn === 4 && wt === 2) out.strindex = utf8Decode(r.readLengthDelimited());
      else r.skip(wt);
    }
    return out;
  }

  function decodeKeyProto(bytes) {
    var r = new ProtoReader(bytes);
    var out = {};
    while (!r.eof()) {
      var tag = r.readVarint();
      var fn = tag >>> 3;
      var wt = tag & 7;
      if (fn === 1 && wt === 0) out.key = r.readVarint();
      else if (fn === 2 && wt === 0) out.mod = r.readVarint();
      else if (fn === 3 && wt === 0) out.modmask = r.readVarint();
      else if (fn === 15 && wt === 2) out.keycode = utf8Decode(r.readLengthDelimited());
      else r.skip(wt);
    }
    return out;
  }

  function decodeBindProto(bytes) {
    var r = new ProtoReader(bytes);
    var out = {};
    while (!r.eof()) {
      var tag = r.readVarint();
      var fn = tag >>> 3;
      var wt = tag & 7;
      if (fn === 1 && wt === 0) out.id = r.readVarint();
      else if (fn === 2 && wt === 2) out.key1 = decodeKeyProto(r.readLengthDelimited());
      else if (fn === 3 && wt === 2) out.key2 = decodeKeyProto(r.readLengthDelimited());
      else if (fn === 4 && wt === 2) {
        if (!out.keys) out.keys = [];
        out.keys.push(decodeKeyProto(r.readLengthDelimited()));
      } else if (fn === 15 && wt === 2) out.command = utf8Decode(r.readLengthDelimited());
      else r.skip(wt);
    }
    return out;
  }

  function decodeMacroProto(bytes) {
    var r = new ProtoReader(bytes);
    var out = {};
    while (!r.eof()) {
      var tag = r.readVarint();
      var fn = tag >>> 3;
      var wt = tag & 7;
      if (fn === 1 && wt === 2) out.name = utf8Decode(r.readLengthDelimited());
      else if (fn === 2 && wt === 2) out.body = utf8Decode(r.readLengthDelimited());
      else if (fn === 3 && wt === 0) out.id = r.readVarint();
      else if (fn === 4 && wt === 2) out.icon = utf8Decode(r.readLengthDelimited());
      else r.skip(wt);
    }
    return out;
  }

  function decodeCharactorProto(bytes) {
    var r = new ProtoReader(bytes);
    var out = { slot: [], bind: [], macro: [], ver: 0 };
    while (!r.eof()) {
      var tag = r.readVarint();
      var fn = tag >>> 3;
      var wt = tag & 7;
      if (fn === 1 && wt === 2) out.slot.push(decodeSlotProto(r.readLengthDelimited()));
      else if (fn === 2 && wt === 2) out.bind.push(decodeBindProto(r.readLengthDelimited()));
      else if (fn === 3 && wt === 2) out.macro.push(decodeMacroProto(r.readLengthDelimited()));
      else if (fn === 14 && wt === 0) out.ver = r.readVarint();
      else if (fn === 15 && wt === 2) out.name = utf8Decode(r.readLengthDelimited());
      else r.skip(wt);
    }
    return out;
  }

  function extractPayload(text) {
    var lines = String(text).split(/\r?\n/);
    var parts = [];
    for (var i = 0; i < lines.length; i++) {
      var line = lines[i];
      if (!line.startsWith("#") && !line.startsWith("@")) {
        parts.push(line.trim());
      }
    }
    return parts.join("");
  }

  function encodeMyslot(msg, options) {
    var opts = options || {};
    var bodyBytes = encodeCharactorProto(msg);
    var crcBytes = checksum(bodyBytes);
    var rawBytes = new Uint8Array(8 + bodyBytes.length);
    rawBytes.set(HEADER, 0);
    rawBytes.set(crcBytes, 4);
    rawBytes.set(bodyBytes, 8);
    var b64 = base64Encode(rawBytes);
    var commentLines = ["# Myslot (https://myslot.net)"];
    if (Array.isArray(opts.headerComments)) {
      for (var i = 0; i < opts.headerComments.length; i++) {
        var c = String(opts.headerComments[i]).replace(/[\r\n]+/g, " ").trim();
        if (c) commentLines.push("# " + c);
      }
    }
    var text = commentLines.join("\n") + "\n" + wrap60(b64) + "\n# END OF MYSLOT\n";
    return {
      text: text,
      base64: b64,
      crc32Hex: bytesToHex(crcBytes),
      bodyBytes: bodyBytes,
      rawBytes: rawBytes,
    };
  }

  function decodeMyslot(text) {
    var b64 = extractPayload(text);
    var raw = base64Decode(b64);
    if (raw.length < 8) {
      throw new Error("Invalid Myslot payload: too short");
    }
    for (var i = 0; i < 4; i++) {
      if (raw[i] !== HEADER[i]) {
        throw new Error("Invalid Myslot header");
      }
    }
    var body = raw.subarray(8);
    var expected = checksum(body);
    for (var j = 0; j < 4; j++) {
      if (raw[4 + j] !== expected[j]) {
        throw new Error("Invalid Myslot CRC-32 checksum");
      }
    }
    var msg = decodeCharactorProto(body);
    if (msg.ver !== MYSLOT_VERSION) {
      throw new Error("Unsupported Myslot version: " + msg.ver);
    }
    return msg;
  }

  // --- Codes.json Lookup & Key / Modifier Normalization (D4) ---

  function buildCodesLookup(codes) {
    if (!Array.isArray(codes) || codes.length !== 3) {
      throw new Error("Codes.json must be a 3-element array [COMMAND, KEY, MOD]");
    }
    var cmdById = Object.create(null);
    var idByCmd = Object.create(null);
    var keyById = Object.create(null);
    var idByKey = Object.create(null);
    var modById = Object.create(null);
    var idByMod = Object.create(null);

    var k;
    for (k in codes[0]) {
      if (Object.prototype.hasOwnProperty.call(codes[0], k)) {
        cmdById[Number(k)] = codes[0][k];
        idByCmd[codes[0][k]] = Number(k);
      }
    }
    for (k in codes[1]) {
      if (Object.prototype.hasOwnProperty.call(codes[1], k)) {
        keyById[Number(k)] = codes[1][k];
        idByKey[codes[1][k]] = Number(k);
      }
    }
    for (k in codes[2]) {
      if (Object.prototype.hasOwnProperty.call(codes[2], k)) {
        modById[Number(k)] = codes[2][k];
        idByMod[codes[2][k]] = Number(k);
      }
    }
    return {
      cmdById: cmdById,
      idByCmd: idByCmd,
      keyById: keyById,
      idByKey: idByKey,
      modById: modById,
      idByMod: idByMod,
    };
  }

  function maskToModString(mask) {
    if (!mask) return "NONE";
    var parts = [];
    if (mask & MOD_ALT) parts.push("ALT");
    if (mask & MOD_CTRL) parts.push("CTRL");
    if (mask & MOD_SHIFT) parts.push("SHIFT");
    if (mask & MOD_META) parts.push("META");
    return parts.join("-");
  }

  function parseWoWKey(keyStr) {
    if (typeof keyStr !== "string" || keyStr.length === 0) return null;
    if (keyStr === "UNBOUND") {
      return { unbound: true, mods: [], modmask: 0, baseKey: "", canonical: "UNBOUND" };
    }
    var rest = keyStr;
    var modmask = 0;
    while (true) {
      var dashIdx = rest.indexOf("-");
      if (dashIdx <= 0 || dashIdx === rest.length - 1) break;
      var prefix = rest.slice(0, dashIdx);
      if (!Object.prototype.hasOwnProperty.call(MOD_BITS, prefix)) break;
      var bit = MOD_BITS[prefix];
      if ((modmask & bit) !== 0) return null; // duplicate modifier
      modmask |= bit;
      rest = rest.slice(dashIdx + 1);
    }
    if (!rest) return null;
    var mods = [];
    if (modmask & MOD_ALT) mods.push("ALT");
    if (modmask & MOD_CTRL) mods.push("CTRL");
    if (modmask & MOD_SHIFT) mods.push("SHIFT");
    if (modmask & MOD_META) mods.push("META");
    var canonical = mods.length > 0 ? mods.join("-") + "-" + rest : rest;
    return {
      unbound: false,
      mods: mods,
      modmask: modmask,
      baseKey: rest,
      canonical: canonical,
    };
  }

  function addModifierToKey(keyStr, modName) {
    var parsed = parseWoWKey(keyStr);
    if (!parsed || parsed.unbound) return null;
    var bit = MOD_BITS[modName];
    if (!bit) return null;
    var nextMask = parsed.modmask | bit;
    var prefix = maskToModString(nextMask);
    return prefix === "NONE" ? parsed.baseKey : prefix + "-" + parsed.baseKey;
  }

  function isForbiddenKey(keyStr) {
    if (!keyStr || keyStr === "UNBOUND") return false;
    var parsed = parseWoWKey(keyStr);
    if (!parsed) return true;
    if ((parsed.modmask & MOD_META) !== 0 || parsed.baseKey === "META") return true;
    if (parsed.canonical === "ALT-F4") return true;
    return false;
  }

  function encodeModString(modStr) {
    if (!modStr || modStr === "NONE") {
      return { mod: 0, modmask: 0 };
    }
    var parts = modStr.split("-");
    var mask = 0;
    for (var i = 0; i < parts.length; i++) {
      var b = MOD_BITS[parts[i]];
      if (!b || (mask & b) !== 0) {
        throw new Error("Invalid modifier string: " + modStr);
      }
      mask |= b;
    }
    var canonical = maskToModString(mask);
    var code = Object.prototype.hasOwnProperty.call(MOD_STRING_TO_CODE, canonical)
      ? MOD_STRING_TO_CODE[canonical]
      : MOD_STRING_TO_CODE.CUSTOM;
    return { mod: code, modmask: mask };
  }

  function decodeKeyObjToString(keyObj, lookup) {
    if (!keyObj) return null;
    var baseKey =
      keyObj.key === 0
        ? keyObj.keycode
        : Object.prototype.hasOwnProperty.call(lookup.keyById, keyObj.key)
          ? lookup.keyById[keyObj.key]
          : null;
    if (!baseKey) return null;
    var modStr;
    if (Object.prototype.hasOwnProperty.call(keyObj, "modmask") && keyObj.modmask !== undefined) {
      modStr = maskToModString(keyObj.modmask);
    } else if (Object.prototype.hasOwnProperty.call(MOD_CODE_TO_STRING, keyObj.mod)) {
      modStr = MOD_CODE_TO_STRING[keyObj.mod];
    } else if (Object.prototype.hasOwnProperty.call(lookup.modById, keyObj.mod)) {
      modStr = lookup.modById[keyObj.mod];
    } else {
      modStr = "NONE";
    }
    return modStr === "NONE" ? baseKey : modStr + "-" + baseKey;
  }

  function encodeKeyStringToObj(keyStr, lookup) {
    var parsed = parseWoWKey(keyStr);
    if (!parsed || parsed.unbound) {
      throw new Error("Cannot encode invalid or UNBOUND key: " + keyStr);
    }
    var modStr = maskToModString(parsed.modmask);
    var modEncoded = encodeModString(modStr);
    var hasKeyId = Object.prototype.hasOwnProperty.call(lookup.idByKey, parsed.baseKey);
    var out = {
      key: hasKeyId ? lookup.idByKey[parsed.baseKey] : 0,
      mod: modEncoded.mod,
      modmask: modEncoded.modmask,
    };
    if (!hasKeyId) {
      out.keycode = parsed.baseKey;
    }
    return out;
  }

  function resolveBindCommand(bindObj, lookup) {
    if (bindObj.id === 65535) {
      return bindObj.command;
    }
    return lookup.cmdById[bindObj.id] || null;
  }

  function slotIdToCommand(slotId) {
    if (slotId >= 1 && slotId <= 12) return "ACTIONBUTTON" + slotId;
    if (slotId >= 25 && slotId <= 36) return "MULTIACTIONBAR3BUTTON" + (slotId - 24);
    if (slotId >= 37 && slotId <= 48) return "MULTIACTIONBAR4BUTTON" + (slotId - 36);
    if (slotId >= 49 && slotId <= 60) return "MULTIACTIONBAR2BUTTON" + (slotId - 48);
    if (slotId >= 61 && slotId <= 72) return "MULTIACTIONBAR1BUTTON" + (slotId - 60);
    if (slotId >= 73 && slotId <= 120) return "ACTIONBUTTON" + (((slotId - 1) % 12) + 1);
    if (slotId >= 121 && slotId <= 132) return "ACTIONBUTTON" + (slotId - 120);
    return null;
  }

  // --- Preset Resolution, Slot Toggles & Spell Swap Mirroring ---

  function extractBaseBinds(profile, codes) {
    var lookup = buildCodesLookup(codes);
    var baseBinds = Object.create(null);
    var binds = Array.isArray(profile.bind) ? profile.bind : [];
    for (var i = 0; i < binds.length; i++) {
      var cmd = resolveBindCommand(binds[i], lookup);
      if (!cmd) continue;
      if (binds[i].key1) {
        var keyStr = decodeKeyObjToString(binds[i].key1, lookup);
        if (keyStr) baseBinds[cmd] = keyStr;
      }
    }
    return baseBinds;
  }

  function resolveEffectiveBinds(profile, codes, options) {
    var opts = options || {};
    var hardware = opts.hardware || "mmo_f";
    var reach = opts.reach || "standard";
    var keyOverrides = opts.keyOverrides || {};
    var includeZLeave = opts.includeZLeave === true;
    var isYSyOverflow = opts.isYSyOverflow === true;

    var hwTable = HARDWARE_PRESETS[hardware];
    var reachTable = REACH_PRESETS[reach];
    if (!hwTable) throw new Error("Unknown hardware preset: " + hardware);
    if (!reachTable) throw new Error("Unknown reach preset: " + reach);

    var baseBinds = extractBaseBinds(profile, codes);
    var effective = Object.create(null);
    var cmds = Object.keys(baseBinds);
    for (var i = 0; i < cmds.length; i++) {
      var cmd = cmds[i];
      if (cmd === "MULTIACTIONBAR4BUTTON10" && !includeZLeave && !isYSyOverflow) {
        continue;
      }
      if (Object.prototype.hasOwnProperty.call(keyOverrides, cmd)) {
        effective[cmd] = keyOverrides[cmd];
      } else if (Object.prototype.hasOwnProperty.call(hwTable, cmd)) {
        effective[cmd] = hwTable[cmd];
      } else if (Object.prototype.hasOwnProperty.call(reachTable, cmd)) {
        effective[cmd] = reachTable[cmd];
      } else {
        effective[cmd] = baseBinds[cmd];
      }
    }
    return effective;
  }

  function sameSlotContent(a, b) {
    if (!a || !b) return false;
    return (
      a.type === b.type &&
      a.index === b.index &&
      (a.strindex || "") === (b.strindex || "")
    );
  }

  function isOmittedSlotId(slotId, opts) {
    var o = opts || {};
    var includeZLeave = o.includeZLeave === true;
    var includeSkyriding = o.includeSkyriding !== false;
    var includeTrinket = o.includeTrinket !== false;
    var isYSyOverflow = o.isYSyOverflow === true;
    if (!includeZLeave && !isYSyOverflow && slotId === 46) return true;
    if (!includeTrinket && slotId === 43) return true;
    if (!includeSkyriding && slotId >= 121 && slotId <= 126) return true;
    return false;
  }

  function computeNextSpellSwaps(profile, currentSwaps, slotA, slotB, options) {
    var opts = options || {};
    var next = Object.assign({}, currentSwaps && typeof currentSwaps === "object" ? currentSwaps : {});

    // Materialize mirrored Druid form-page cycles before swapping a form-page slot (F5)
    if (opts.mirrorFormPages === true) {
      var pages = [];
      if (slotA >= 73 && slotA <= 120) pages.push(Math.floor((slotA - 73) / 12) * 12 + 73);
      if (slotB >= 73 && slotB <= 120) {
        var pb = Math.floor((slotB - 73) / 12) * 12 + 73;
        if (pages.indexOf(pb) === -1) pages.push(pb);
      }
      for (var pi = 0; pi < pages.length; pi++) {
        var pageStart = pages[pi];
        for (var k = 1; k <= 12; k++) {
          var baseKey = String(k);
          var pageSlot = pageStart + k - 1;
          var pageKey = String(pageSlot);
          if (
            Object.prototype.hasOwnProperty.call(next, baseKey) &&
            !Object.prototype.hasOwnProperty.call(next, pageKey)
          ) {
            var baseSrc = Number(next[baseKey]);
            if (baseSrc >= 1 && baseSrc <= 12) {
              next[pageKey] = pageStart + baseSrc - 1;
            }
          }
        }
      }
    }

    var keyA = String(slotA);
    var keyB = String(slotB);
    var srcA = Object.prototype.hasOwnProperty.call(next, keyA) ? Number(next[keyA]) : slotA;
    var srcB = Object.prototype.hasOwnProperty.call(next, keyB) ? Number(next[keyB]) : slotB;

    next[keyA] = srcB;
    next[keyB] = srcA;

    // Prune identity entries ONLY when they are not explicitly overriding a Bar 1 mirror
    var isMirroredFormSlot = function (sid) {
      if (opts.mirrorFormPages !== true || sid < 73 || sid > 120) return false;
      var bId = ((sid - 73) % 12) + 1;
      return Object.prototype.hasOwnProperty.call(next, String(bId));
    };
    if (next[keyA] === slotA && !isMirroredFormSlot(slotA)) delete next[keyA];
    if (next[keyB] === slotB && !isMirroredFormSlot(slotB)) delete next[keyB];

    return next;
  }

  function applySpellSwaps(profile, spellSwaps, options) {
    var opts = options || {};
    var swaps = spellSwaps && typeof spellSwaps === "object" ? spellSwaps : {};
    var mirrorFormPages = opts.mirrorFormPages === true;
    var classSlug = opts.classSlug || "";
    var mode = opts.mode || "";

    var origById = new Map();
    var slots = Array.isArray(profile.slot) ? profile.slot : [];
    for (var i = 0; i < slots.length; i++) {
      origById.set(slots[i].id, slots[i]);
    }

    // Build mapping destSlotId -> sourceSlotId
    var sourceMap = new Map();
    var explicitTargets = new Set();
    var swapKeys = Object.keys(swaps);
    for (var k = 0; k < swapKeys.length; k++) {
      var destId = Number(swapKeys[k]);
      var srcId = Number(swaps[swapKeys[k]]);
      if (Number.isInteger(destId) && Number.isInteger(srcId) && origById.has(srcId)) {
        sourceMap.set(destId, srcId);
        explicitTargets.add(destId);
      }
    }

    // Mirror Bar 1 swaps (1..12) to Bonus Mirror (127..132), Druid Forms (73..120),
    // and non-override Rogue Stealth slots (73..84).
    var isRogue = classSlug === "rogue";
    for (var baseId = 1; baseId <= 12; baseId++) {
      if (!sourceMap.has(baseId)) continue;
      var mirroredSrcId = sourceMap.get(baseId);

      // 1. Bonus Mirror (slots 7..12 -> 127..132)
      if (baseId >= 7 && baseId <= 12) {
        var bonusId = baseId + 120;
        if (origById.has(bonusId) && !explicitTargets.has(bonusId)) {
          sourceMap.set(bonusId, mirroredSrcId);
        }
      }

      // 2. Druid Form Pages (73..120)
      if (mirrorFormPages) {
        for (var p = 0; p < 4; p++) {
          var formId = baseId + 72 + p * 12;
          if (origById.has(formId) && !explicitTargets.has(formId)) {
            sourceMap.set(formId, mirroredSrcId);
          }
        }
      } else if (isRogue || (origById.has(baseId + 72) && !origById.has(baseId + 84))) {
        // 3. Rogue Stealth page (73..84): preserve overrides (81, 82, PvP 77, or any
        // slot whose base content differs from Bar 1 baseId).
        var stealthId = baseId + 72;
        if (origById.has(stealthId) && !explicitTargets.has(stealthId)) {
          var isKnownOverride =
            stealthId === 81 ||
            stealthId === 82 ||
            (mode === "pvp" && stealthId === 77);
          var differsFromBase = !sameSlotContent(
            origById.get(stealthId),
            origById.get(baseId)
          );
          if (!isKnownOverride && !differsFromBase) {
            sourceMap.set(stealthId, mirroredSrcId);
          }
        }
      }
    }

    var newSlots = [];
    var slotOrigins = new Map();
    for (var s = 0; s < slots.length; s++) {
      var sid = slots[s].id;
      var src = sourceMap.has(sid) ? sourceMap.get(sid) : sid;
      var srcSlot = origById.get(src);
      var cloned = {
        id: sid,
        type: srcSlot.type,
        index: srcSlot.index,
      };
      if (Object.prototype.hasOwnProperty.call(srcSlot, "strindex") && srcSlot.strindex !== undefined) {
        cloned.strindex = srcSlot.strindex;
      }
      newSlots.push(cloned);
      slotOrigins.set(sid, src);
    }

    return {
      slots: newSlots,
      slotOrigins: slotOrigins,
    };
  }

  // --- Per-Macro [mod] / [nomod] Evaluator (KB-F4) ---

  function normalizeCondModToken(tok) {
    var t = tok.toLowerCase();
    if (t === "shift" || t === "lshift" || t === "rshift") return "SHIFT";
    if (t === "ctrl" || t === "lctrl" || t === "rctrl") return "CTRL";
    if (t === "alt" || t === "lalt" || t === "ralt") return "ALT";
    if (t === "meta" || t === "lmeta" || t === "rmeta") return "META";
    return null;
  }

  function parseMacroModConditionals(body) {
    var clauses = [];
    if (typeof body !== "string" || !body) return clauses;
    var lines = body.split(/\r?\n/);
    for (var i = 0; i < lines.length; i++) {
      var line = lines[i].trim();
      if (!line || (!line.startsWith("/") && !line.startsWith("#"))) continue;
      var bracketRe = /\[([^\]]*)\]/g;
      var bm;
      while ((bm = bracketRe.exec(line)) !== null) {
        var parts = bm[1].split(",");
        for (var p = 0; p < parts.length; p++) {
          var raw = parts[p].trim();
          var m = /^(no)?mod(?:ifier)?(?::([a-z/]+))?$/i.exec(raw);
          if (!m) continue;
          var negated = Boolean(m[1]);
          var targets;
          if (!m[2]) {
            targets = ["SHIFT", "CTRL", "ALT"];
          } else {
            var segs = m[2].split("/");
            targets = [];
            for (var s = 0; s < segs.length; s++) {
              var norm = normalizeCondModToken(segs[s]);
              if (norm && targets.indexOf(norm) === -1) {
                targets.push(norm);
              }
            }
          }
          if (targets.length > 0) {
            clauses.push({
              raw: raw,
              negated: negated,
              targets: targets,
              bare: !m[2],
              line: i + 1,
            });
          }
        }
      }
    }
    return clauses;
  }

  function evalClauseForModSet(clause, modSet) {
    var anyHeld = false;
    for (var i = 0; i < clause.targets.length; i++) {
      if (modSet.has(clause.targets[i])) {
        anyHeld = true;
        break;
      }
    }
    return clause.negated ? !anyHeld : anyHeld;
  }

  function evaluateMacroModifierImpact(profile, effectiveBinds, spellSwaps, codes, options) {
    var opts = options || {};
    var includeZLeave = opts.includeZLeave === true;
    var includeSkyriding = opts.includeSkyriding !== false;
    var includeTrinket = opts.includeTrinket !== false;
    var isYSyOverflow = opts.isYSyOverflow === true;

    var baseBinds = opts.baseBinds || extractBaseBinds(profile, codes);
    var baseBoundKeySet = new Set();
    var baseCmds = Object.keys(baseBinds);
    for (var bi = 0; bi < baseCmds.length; bi++) {
      var bk = baseBinds[baseCmds[bi]];
      if (bk && bk !== "UNBOUND") {
        var bp = parseWoWKey(bk);
        if (bp && !bp.unbound) baseBoundKeySet.add(bp.canonical);
      }
    }

    var effectiveKeyToCommands = new Map();
    var effCmds = Object.keys(effectiveBinds);
    for (var ei = 0; ei < effCmds.length; ei++) {
      var eCmd = effCmds[ei];
      var eKey = effectiveBinds[eCmd];
      if (!eKey || eKey === "UNBOUND") continue;
      var ep = parseWoWKey(eKey);
      if (!ep || ep.unbound) continue;
      if (!effectiveKeyToCommands.has(ep.canonical)) {
        effectiveKeyToCommands.set(ep.canonical, []);
      }
      effectiveKeyToCommands.get(ep.canonical).push(eCmd);
    }

    var macrosById = new Map();
    var macros = Array.isArray(profile.macro) ? profile.macro : [];
    for (var mi = 0; mi < macros.length; mi++) {
      macrosById.set(macros[mi].id, macros[mi]);
    }

    var swapped = applySpellSwaps(profile, spellSwaps, opts);
    var flips = [];
    var shadows = [];
    var unboundMacroSlots = [];

    for (var si = 0; si < swapped.slots.length; si++) {
      var slot = swapped.slots[si];
      var sid = slot.id;
      if (!includeZLeave && !isYSyOverflow && sid === 46) continue;
      if (!includeSkyriding && sid >= 121 && sid <= 126) continue;
      if (!includeTrinket && sid === 43) continue;
      if (slot.type !== 3) continue;

      var macro = macrosById.get(slot.index);
      if (!macro) continue;
      var clauses = parseMacroModConditionals(macro.body);
      if (clauses.length === 0) continue;

      var origSlotId = swapped.slotOrigins.get(sid);
      var origCmd = slotIdToCommand(origSlotId);
      var destCmd = slotIdToCommand(sid);
      if (!origCmd || !destCmd) continue;

      var baseKey = baseBinds[origCmd];
      var finalKey = effectiveBinds[destCmd];
      if (!finalKey || finalKey === "UNBOUND") {
        unboundMacroSlots.push({
          slotId: sid,
          originSlotId: origSlotId,
          command: destCmd,
          macroId: macro.id,
          macroName: macro.name,
        });
        continue;
      }
      if (!baseKey || baseKey === "UNBOUND") continue;

      var baseParsed = parseWoWKey(baseKey);
      var finalParsed = parseWoWKey(finalKey);
      if (!baseParsed || !finalParsed) continue;

      var baseMods = new Set(baseParsed.mods);
      var finalMods = new Set(finalParsed.mods);

      // Check A: Direct Modifier Truth-Value Flip (Hard Block)
      for (var ci = 0; ci < clauses.length; ci++) {
        var cl = clauses[ci];
        var beforeVal = evalClauseForModSet(cl, baseMods);
        var afterVal = evalClauseForModSet(cl, finalMods);
        if (beforeVal !== afterVal) {
          flips.push({
            check: "A",
            slotId: sid,
            originSlotId: origSlotId,
            originCommand: origCmd,
            command: destCmd,
            macroId: macro.id,
            macroName: macro.name,
            baseKey: baseParsed.canonical,
            finalKey: finalParsed.canonical,
            clause: cl.raw,
            before: beforeVal,
            after: afterVal,
          });
        }
      }

      // Check B: Unpaired-Branch Modifier Shadow (Conflict Error)
      var testedMods = new Set();
      for (var c2 = 0; c2 < clauses.length; c2++) {
        for (var t = 0; t < clauses[c2].targets.length; t++) {
          var tm = clauses[c2].targets[t];
          if (tm === "SHIFT" || tm === "CTRL" || tm === "ALT") {
            testedMods.add(tm);
          }
        }
      }

      testedMods.forEach(function (m) {
        if (baseMods.has(m)) return;
        var baseModKey = addModifierToKey(baseParsed.canonical, m);
        if (!baseModKey || baseBoundKeySet.has(baseModKey)) return;
        var finalModKey = addModifierToKey(finalParsed.canonical, m);
        if (!finalModKey) return;
        var claimants = effectiveKeyToCommands.get(finalModKey) || [];
        var shadowCmds = claimants.filter(function (c) {
          return c !== destCmd;
        });
        if (shadowCmds.length > 0) {
          shadows.push({
            check: "B",
            slotId: sid,
            originSlotId: origSlotId,
            originCommand: origCmd,
            command: destCmd,
            macroId: macro.id,
            macroName: macro.name,
            modifier: m,
            baseKey: baseParsed.canonical,
            finalKey: finalParsed.canonical,
            shadowKey: finalModKey,
            shadowedBy: shadowCmds,
          });
        }
      });
    }

    return {
      ok: flips.length === 0 && shadows.length === 0,
      flips: flips,
      shadows: shadows,
      unboundMacroSlots: unboundMacroSlots,
    };
  }

  // --- Profile Assembly & Fail-Closed Pre-Encode Validation ---

  function checkDuplicateKeysInMap(cmdToKey) {
    var seen = new Map();
    var duplicates = [];
    var cmds = Object.keys(cmdToKey);
    for (var i = 0; i < cmds.length; i++) {
      var cmd = cmds[i];
      var raw = cmdToKey[cmd];
      if (!raw || raw === "UNBOUND") continue;
      var parsed = parseWoWKey(raw);
      if (!parsed || parsed.unbound) continue;
      var key = parsed.canonical;
      if (seen.has(key)) {
        duplicates.push({
          key: key,
          commands: [seen.get(key), cmd],
        });
      } else {
        seen.set(key, cmd);
      }
    }
    return duplicates;
  }

  function buildAndValidateProfile(profile, codes, options) {
    var opts = options || {};
    var lookup = buildCodesLookup(codes);
    var includeZLeave = opts.includeZLeave === true;
    var includeSkyriding = opts.includeSkyriding !== false;
    var includeTrinket = opts.includeTrinket !== false;
    var isYSyOverflow = opts.isYSyOverflow === true;
    var keyOverrides = opts.keyOverrides || {};
    var spellSwaps = opts.spellSwaps || {};
    var errors = [];

    // 1. Validate keyOverrides for forbidden keys and duplicates (D3)
    var overrideCmds = Object.keys(keyOverrides);
    for (var oi = 0; oi < overrideCmds.length; oi++) {
      var oCmd = overrideCmds[oi];
      var oKey = keyOverrides[oCmd];
      if (isForbiddenKey(oKey)) {
        errors.push("Forbidden key in keyOverrides[" + oCmd + "]: " + oKey);
      }
    }
    var overrideDups = checkDuplicateKeysInMap(keyOverrides);
    for (var od = 0; od < overrideDups.length; od++) {
      errors.push(
        "Duplicate key in keyOverrides: " +
          overrideDups[od].key +
          " (" +
          overrideDups[od].commands.join(", ") +
          ")"
      );
    }

    // 2. Resolve effective binds
    var effectiveBinds = resolveEffectiveBinds(profile, codes, opts);
    var effCmds = Object.keys(effectiveBinds);
    for (var ei = 0; ei < effCmds.length; ei++) {
      var eKey = effectiveBinds[effCmds[ei]];
      if (isForbiddenKey(eKey)) {
        errors.push("Forbidden effective bind on " + effCmds[ei] + ": " + eKey);
      }
    }
    var effDups = checkDuplicateKeysInMap(effectiveBinds);
    for (var ed = 0; ed < effDups.length; ed++) {
      errors.push(
        "Duplicate effective bind key: " +
          effDups[ed].key +
          " (" +
          effDups[ed].commands.join(", ") +
          ")"
      );
    }

    // 3. Evaluate macro modifier safety (Check A + Check B)
    var modImpact = evaluateMacroModifierImpact(profile, effectiveBinds, spellSwaps, codes, opts);
    if (modImpact.flips.length > 0) {
      for (var f = 0; f < modImpact.flips.length; f++) {
        var fl = modImpact.flips[f];
        errors.push(
          "Check A macro-modifier flip on slot " +
            fl.slotId +
            " (" +
            fl.macroName +
            "): [" +
            fl.clause +
            "] changed under " +
            fl.baseKey +
            " -> " +
            fl.finalKey
        );
      }
    }
    if (modImpact.shadows.length > 0) {
      for (var sh = 0; sh < modImpact.shadows.length; sh++) {
        var sv = modImpact.shadows[sh];
        errors.push(
          "Check B modifier shadow on slot " +
            sv.slotId +
            " (" +
            sv.macroName +
            "): " +
            sv.shadowKey +
            " shadowed by " +
            sv.shadowedBy.join(", ")
        );
      }
    }

    // 4. Validate spellSwaps against profile existence (F6) and omitted slots (F1)
    var profileSlotIds = new Set();
    var origSlots = Array.isArray(profile.slot) ? profile.slot : [];
    for (var ps = 0; ps < origSlots.length; ps++) {
      profileSlotIds.add(origSlots[ps].id);
    }
    var swapKeys = Object.keys(spellSwaps);
    for (var sk = 0; sk < swapKeys.length; sk++) {
      var destId = Number(swapKeys[sk]);
      var srcId = Number(spellSwaps[swapKeys[sk]]);
      if (!profileSlotIds.has(destId) || !profileSlotIds.has(srcId)) {
        errors.push(
          "spellSwaps references slot ID absent from profile: " + destId + " -> " + srcId
        );
      }
      if (isOmittedSlotId(destId, opts) || isOmittedSlotId(srcId, opts)) {
        errors.push(
          "Cannot swap omitted slot (" + destId + " <-> " + srcId + "): enable the slot toggle first"
        );
      }
    }

    // 5. Assemble slots (with swaps + toggles)
    var swapped = applySpellSwaps(profile, spellSwaps, opts);
    var zLeaveMacroId = null;
    if (!includeZLeave && !isYSyOverflow) {
      var origSlot46 = origSlots.find(function (s) {
        return s.id === 46;
      });
      if (origSlot46 && origSlot46.type === 3) {
        var candMacro = (profile.macro || []).find(function (m) {
          return m.id === origSlot46.index && m.name === "zLeave";
        });
        if (candMacro) zLeaveMacroId = candMacro.id;
      }
    }

    var finalSlots = [];
    for (var si = 0; si < swapped.slots.length; si++) {
      var sl = swapped.slots[si];
      if (isOmittedSlotId(sl.id, opts)) continue;
      finalSlots.push(sl);
    }

    // 5. Assemble binds (preserving exact original Key object when unmodified)
    var baseBinds = extractBaseBinds(profile, codes);
    var finalBinds = [];
    var rawBinds = Array.isArray(profile.bind) ? profile.bind : [];
    for (var bi = 0; bi < rawBinds.length; bi++) {
      var rb = rawBinds[bi];
      var cmd = resolveBindCommand(rb, lookup);
      if (!cmd) continue;
      if (!Object.prototype.hasOwnProperty.call(effectiveBinds, cmd)) continue;
      var targetKey = effectiveBinds[cmd];
      if (!targetKey || targetKey === "UNBOUND") continue;

      if (UNSAFE_PII_RE.test(cmd)) {
        errors.push("Unsafe/PII pattern in bind command: " + cmd);
      }

      if (targetKey === baseBinds[cmd]) {
        // Exact unmodified bind preserves original optional modmask presence
        finalBinds.push(rb);
      } else {
        var newBind = {
          id: rb.id,
          key1: encodeKeyStringToObj(targetKey, lookup),
        };
        if (Object.prototype.hasOwnProperty.call(rb, "command") && rb.command !== undefined) {
          newBind.command = rb.command;
        }
        if (newBind.key1.keycode && UNSAFE_PII_RE.test(newBind.key1.keycode)) {
          errors.push("Unsafe/PII pattern in keycode: " + newBind.key1.keycode);
        }
        finalBinds.push(newBind);
      }
    }

    // 6. Assemble & validate macros
    var finalMacros = [];
    var charMacroCount = 0;
    var rawMacros = Array.isArray(profile.macro) ? profile.macro : [];
    for (var mi = 0; mi < rawMacros.length; mi++) {
      var mac = rawMacros[mi];
      if (zLeaveMacroId !== null && mac.id === zLeaveMacroId) continue;

      var idNum = mac.id;
      if (
        !Number.isInteger(idNum) ||
        idNum < 1 ||
        idNum > MAX_CHARACTER_MACRO_ID
      ) {
        errors.push("Macro ID out of bounds (1..150): " + idNum);
      } else if (idNum >= MIN_CHARACTER_MACRO_ID) {
        charMacroCount++;
      }

      if (utf8ByteLength(mac.name) > MAX_MACRO_NAME_BYTES) {
        errors.push("Macro name exceeds 16 UTF-8 bytes: " + mac.name);
      }
      if (utf8ByteLength(mac.body) > MAX_MACRO_BODY_BYTES) {
        errors.push("Macro body exceeds 255 UTF-8 bytes: " + mac.name);
      }
      if (UNSAFE_PII_RE.test(mac.name) || UNSAFE_PII_RE.test(mac.body)) {
        errors.push("Unsafe/PII pattern detected in macro: " + mac.name);
      }
      finalMacros.push(mac);
    }

    if (charMacroCount > MAX_CHARACTER_MACROS) {
      errors.push("Character macro count exceeds 30: " + charMacroCount);
    }

    // Pre-encode invariant (F1): every exported macro slot must reference an exported macro ID
    var exportedMacroIds = new Set();
    for (var em = 0; em < finalMacros.length; em++) {
      exportedMacroIds.add(finalMacros[em].id);
    }
    for (var fs = 0; fs < finalSlots.length; fs++) {
      if (finalSlots[fs].type === 3 && !exportedMacroIds.has(finalSlots[fs].index)) {
        errors.push(
          "Slot " +
            finalSlots[fs].id +
            " references omitted or missing macro ID " +
            finalSlots[fs].index
        );
      }
    }

    var msg = {
      ver: MYSLOT_VERSION,
      slot: finalSlots,
      bind: finalBinds,
      macro: finalMacros,
    };

    return {
      ok: errors.length === 0,
      errors: errors,
      modImpact: modImpact,
      effectiveBinds: effectiveBinds,
      message: msg,
    };
  }

  function encodeProfile(profile, codes, options) {
    var built = buildAndValidateProfile(profile, codes, options);
    if (!built.ok) {
      var err = new Error("Pre-encode validation failed: " + built.errors.join("; "));
      err.validationErrors = built.errors;
      err.modImpact = built.modImpact;
      throw err;
    }
    var encoded = encodeMyslot(built.message, options);
    return Object.assign({}, encoded, {
      effectiveBinds: built.effectiveBinds,
      modImpact: built.modImpact,
      message: built.message,
    });
  }

  // --- Pure Input Event Normalizer (KB-F7, D4, D6) ---

  function normalizeInputEvent(ev) {
    if (!ev || typeof ev !== "object") return null;
    var type = ev.type || "keydown";

    // Reject Meta/Win/Cmd everywhere
    if (ev.metaKey === true) {
      return { blocked: "META" };
    }

    var baseKey = null;

    if (type === "wheel") {
      if (typeof ev.deltaY !== "number" || ev.deltaY === 0) return null;
      baseKey = ev.deltaY < 0 ? "MOUSEWHEELUP" : "MOUSEWHEELDOWN";
    } else if (type === "mousedown") {
      if (ev.button === 0 || ev.button === 2) return null;
      if (ev.button === 1) baseKey = "BUTTON3";
      else if (ev.button === 3) baseKey = "BUTTON4";
      else if (ev.button === 4) baseKey = "BUTTON5";
      else return { unsupported: true, reason: "UNMAPPED_BUTTON", button: ev.button };
    } else {
      var code = ev.code;
      if (typeof code !== "string" || !code) return null;
      if (code === "Escape") return { cancelled: true };
      if (Object.prototype.hasOwnProperty.call(META_KEY_CODES, code)) {
        return { blocked: "META" };
      }
      if (Object.prototype.hasOwnProperty.call(BARE_MODIFIER_CODES, code)) {
        return null;
      }
      if (!Object.prototype.hasOwnProperty.call(CODE_TO_WOW_KEY, code)) {
        return { unsupported: true, reason: "UNMAPPED_CODE", code: code };
      }
      baseKey = CODE_TO_WOW_KEY[code];
    }

    var alt = Boolean(ev.altKey);
    var ctrl = Boolean(ev.ctrlKey);
    var shift = Boolean(ev.shiftKey);
    var modmask = (alt ? MOD_ALT : 0) | (ctrl ? MOD_CTRL : 0) | (shift ? MOD_SHIFT : 0);
    var modStr = maskToModString(modmask);
    var key = modStr === "NONE" ? baseKey : modStr + "-" + baseKey;

    if (key === "ALT-F4") {
      return { blocked: "ALT-F4" };
    }

    var modEncoded = encodeModString(modStr);
    return {
      key: key,
      baseKey: baseKey,
      mod: modStr,
      modCode: modEncoded.mod,
      modmask: modEncoded.modmask,
      reserved: BROWSER_RESERVED_COMBOS.indexOf(key) !== -1,
    };
  }

  // --- Strict State & Preset Schema Validation (KB-F8, D3, D5) ---

  function isPlainObject(val) {
    if (val === null || typeof val !== "object" || Array.isArray(val)) return false;
    var proto = Object.getPrototypeOf(val);
    return proto === Object.prototype || proto === null;
  }

  function hasForbiddenKeys(obj) {
    if (!obj || typeof obj !== "object") return false;
    var keys = Object.getOwnPropertyNames(obj);
    for (var i = 0; i < keys.length; i++) {
      if (FORBIDDEN_OBJECT_KEY_SET.has(keys[i])) {
        return keys[i];
      }
    }
    return false;
  }

  function buildIndexLookup(indexDoc) {
    var classMap = Object.create(null);
    var classes = (indexDoc && Array.isArray(indexDoc.classes)) ? indexDoc.classes : [];
    for (var i = 0; i < classes.length; i++) {
      var cls = classes[i];
      var specSet = Object.create(null);
      var specs = Array.isArray(cls.specs) ? cls.specs : [];
      for (var s = 0; s < specs.length; s++) {
        specSet[specs[s].slug] = true;
      }
      classMap[cls.slug] = specSet;
    }
    return classMap;
  }

  function validateKeyOverridesObject(keyOverrides, lookup, errors) {
    if (!isPlainObject(keyOverrides)) {
      errors.push("keyOverrides must be a plain object");
      return;
    }
    var badKey = hasForbiddenKeys(keyOverrides);
    if (badKey) {
      errors.push("Forbidden key in keyOverrides: " + badKey);
      return;
    }
    var cmds = Object.keys(keyOverrides);
    for (var i = 0; i < cmds.length; i++) {
      var cmd = cmds[i];
      if (!Object.prototype.hasOwnProperty.call(lookup.idByCmd, cmd)) {
        errors.push("Unknown command in keyOverrides: " + cmd);
        continue;
      }
      var val = keyOverrides[cmd];
      if (typeof val !== "string" || !val) {
        errors.push("Invalid key value in keyOverrides[" + cmd + "]");
        continue;
      }
      if (val === "UNBOUND") continue;
      if (isForbiddenKey(val)) {
        errors.push("Forbidden key in keyOverrides[" + cmd + "]: " + val);
        continue;
      }
      var parsed = parseWoWKey(val);
      if (!parsed || parsed.unbound || parsed.canonical !== val) {
        errors.push("Non-canonical or invalid key in keyOverrides[" + cmd + "]: " + val);
        continue;
      }
      if (!Object.prototype.hasOwnProperty.call(lookup.idByKey, parsed.baseKey)) {
        errors.push("Unknown key token in keyOverrides[" + cmd + "]: " + parsed.baseKey);
      }
    }

    var dups = checkDuplicateKeysInMap(keyOverrides);
    for (var d = 0; d < dups.length; d++) {
      errors.push(
        "Duplicate bound key in keyOverrides: " +
          dups[d].key +
          " (" +
          dups[d].commands.join(", ") +
          ")"
      );
    }
  }

  function validateSpellSwapsObject(spellSwaps, classMap, errors) {
    if (!isPlainObject(spellSwaps)) {
      errors.push("spellSwaps must be a plain object");
      return;
    }
    var badScope = hasForbiddenKeys(spellSwaps);
    if (badScope) {
      errors.push("Forbidden key in spellSwaps: " + badScope);
      return;
    }
    var scopes = Object.keys(spellSwaps);
    for (var i = 0; i < scopes.length; i++) {
      var scopeKey = scopes[i];
      var segs = scopeKey.split("/");
      if (
        segs.length !== 3 ||
        !Object.prototype.hasOwnProperty.call(classMap, segs[0]) ||
        !Object.prototype.hasOwnProperty.call(classMap[segs[0]], segs[1]) ||
        (segs[2] !== "pvp" && segs[2] !== "pve")
      ) {
        errors.push("Invalid spellSwaps scope key: " + scopeKey);
        continue;
      }
      var mapObj = spellSwaps[scopeKey];
      if (!isPlainObject(mapObj)) {
        errors.push("spellSwaps[" + scopeKey + "] must be a plain object");
        continue;
      }
      var badSlotKey = hasForbiddenKeys(mapObj);
      if (badSlotKey) {
        errors.push("Forbidden key in spellSwaps[" + scopeKey + "]: " + badSlotKey);
        continue;
      }
      var destSet = new Set();
      var srcSet = new Set();
      var slotKeys = Object.keys(mapObj);
      var validEntries = true;
      for (var j = 0; j < slotKeys.length; j++) {
        var sk = slotKeys[j];
        if (!/^[1-9]\d*$/.test(sk)) {
          errors.push("Invalid slot ID key in spellSwaps[" + scopeKey + "]: " + sk);
          validEntries = false;
          continue;
        }
        var destId = Number(sk);
        var srcId = mapObj[sk];
        if (
          !Number.isInteger(srcId) ||
          destId < 1 ||
          destId > 132 ||
          srcId < 1 ||
          srcId > 132
        ) {
          errors.push("Slot ID out of range in spellSwaps[" + scopeKey + "]: " + sk + " -> " + srcId);
          validEntries = false;
          continue;
        }
        destSet.add(destId);
        if (srcSet.has(srcId)) {
          errors.push("Duplicate source slot in spellSwaps[" + scopeKey + "]: " + srcId);
          validEntries = false;
        }
        srcSet.add(srcId);
      }
      // Permutation check (D5): destination slot set must equal source slot set
      if (validEntries) {
        if (destSet.size !== srcSet.size) {
          errors.push("spellSwaps[" + scopeKey + "] is not a valid permutation");
        } else {
          destSet.forEach(function (dId) {
            if (!srcSet.has(dId)) {
              errors.push("spellSwaps[" + scopeKey + "] is not a valid permutation (missing " + dId + ")");
            }
          });
        }
      }
    }
  }

  function validatePreset(input, context) {
    var ctx = context || {};
    var errors = [];
    var parsedObj;

    if (typeof input === "string") {
      if (utf8ByteLength(input) > MAX_PRESET_BYTES) {
        return { ok: false, errors: ["Preset exceeds maximum size of 65,536 UTF-8 bytes"], value: null };
      }
      try {
        parsedObj = JSON.parse(input);
      } catch (e) {
        return { ok: false, errors: ["Malformed JSON: " + e.message], value: null };
      }
    } else if (isPlainObject(input)) {
      var serialized = JSON.stringify(input);
      if (utf8ByteLength(serialized) > MAX_PRESET_BYTES) {
        return { ok: false, errors: ["Preset exceeds maximum size of 65,536 UTF-8 bytes"], value: null };
      }
      parsedObj = input;
    } else {
      return { ok: false, errors: ["Preset must be a JSON string or plain object"], value: null };
    }

    if (!isPlainObject(parsedObj)) {
      return { ok: false, errors: ["Preset root must be a plain object"], value: null };
    }

    var forbiddenRoot = hasForbiddenKeys(parsedObj);
    if (forbiddenRoot) {
      return { ok: false, errors: ["Forbidden key in preset: " + forbiddenRoot], value: null };
    }

    var allowedSet = new Set(PRESET_REQUIRED_KEYS);
    var actualKeys = Object.keys(parsedObj);
    for (var ak = 0; ak < actualKeys.length; ak++) {
      if (!allowedSet.has(actualKeys[ak])) {
        errors.push("Unknown preset key: " + actualKeys[ak]);
      }
    }
    for (var rk = 0; rk < PRESET_REQUIRED_KEYS.length; rk++) {
      if (!Object.prototype.hasOwnProperty.call(parsedObj, PRESET_REQUIRED_KEYS[rk])) {
        errors.push("Missing required preset key: " + PRESET_REQUIRED_KEYS[rk]);
      }
    }
    if (errors.length > 0) {
      return { ok: false, errors: errors, value: null };
    }

    var classMap = buildIndexLookup(ctx.index);
    var lookup = buildCodesLookup(ctx.codes);

    if (parsedObj.schema !== PRESET_SCHEMA) {
      errors.push("Invalid preset schema: " + parsedObj.schema);
    }
    if (
      typeof parsedObj.activeClass !== "string" ||
      !Object.prototype.hasOwnProperty.call(classMap, parsedObj.activeClass)
    ) {
      errors.push("Unknown activeClass: " + parsedObj.activeClass);
    } else if (
      typeof parsedObj.activeSpec !== "string" ||
      !Object.prototype.hasOwnProperty.call(classMap[parsedObj.activeClass], parsedObj.activeSpec)
    ) {
      errors.push("Unknown activeSpec: " + parsedObj.activeSpec);
    }

    if (parsedObj.mode !== "pvp" && parsedObj.mode !== "pve") {
      errors.push("Invalid mode: " + parsedObj.mode);
    }
    if (!Object.prototype.hasOwnProperty.call(HARDWARE_PRESETS, parsedObj.hardware)) {
      errors.push("Unknown hardware preset: " + parsedObj.hardware);
    }
    if (!Object.prototype.hasOwnProperty.call(REACH_PRESETS, parsedObj.reach)) {
      errors.push("Unknown reach preset: " + parsedObj.reach);
    }
    if (typeof parsedObj.includeSkyriding !== "boolean") {
      errors.push("includeSkyriding must be boolean");
    }
    if (typeof parsedObj.includeTrinket !== "boolean") {
      errors.push("includeTrinket must be boolean");
    }
    if (typeof parsedObj.includeZLeave !== "boolean") {
      errors.push("includeZLeave must be boolean");
    }

    validateKeyOverridesObject(parsedObj.keyOverrides, lookup, errors);
    validateSpellSwapsObject(parsedObj.spellSwaps, classMap, errors);

    if (errors.length === 0 && ctx.profile) {
      var scopeKey = parsedObj.activeClass + "/" + parsedObj.activeSpec + "/" + parsedObj.mode;
      var overflowClasses = (ctx.index && ctx.index.ySyOverflowClasses) || [];
      var mirrorClasses = (ctx.index && ctx.index.mirrorFormPagesClasses) || [];
      var clsEntry = (ctx.index && ctx.index.classes || []).find(function (c) {
        return c.slug === parsedObj.activeClass;
      });
      var clsName = clsEntry ? clsEntry.name : "";
      var built = buildAndValidateProfile(ctx.profile, ctx.codes, {
        hardware: parsedObj.hardware,
        reach: parsedObj.reach,
        keyOverrides: parsedObj.keyOverrides,
        spellSwaps: parsedObj.spellSwaps[scopeKey] || {},
        includeSkyriding: parsedObj.includeSkyriding,
        includeTrinket: parsedObj.includeTrinket,
        includeZLeave: parsedObj.includeZLeave,
        isYSyOverflow: overflowClasses.indexOf(clsName) !== -1,
        mirrorFormPages: mirrorClasses.indexOf(clsName) !== -1,
        classSlug: parsedObj.activeClass,
        mode: parsedObj.mode,
      });
      if (!built.ok) {
        errors = errors.concat(built.errors);
      }
    }

    return {
      ok: errors.length === 0,
      errors: errors,
      value: errors.length === 0 ? parsedObj : null,
    };
  }

  function validateBuilderState(input, context) {
    var ctx = context || {};
    var errors = [];
    var obj = input;

    if (typeof input === "string") {
      try {
        obj = JSON.parse(input);
      } catch (e) {
        return { ok: false, errors: ["Malformed state JSON: " + e.message], value: null };
      }
    }
    if (!isPlainObject(obj)) {
      return { ok: false, errors: ["State must be a plain object"], value: null };
    }
    var bad = hasForbiddenKeys(obj);
    if (bad) {
      return { ok: false, errors: ["Forbidden key in state: " + bad], value: null };
    }

    var allowed = new Set(STATE_ALLOWED_KEYS);
    var keys = Object.keys(obj);
    for (var i = 0; i < keys.length; i++) {
      if (!allowed.has(keys[i])) {
        errors.push("Unknown state key: " + keys[i]);
      }
    }
    if (obj.schemaVersion !== 1) {
      errors.push("Invalid schemaVersion: " + obj.schemaVersion);
    }

    var classMap = buildIndexLookup(ctx.index);
    var lookup = buildCodesLookup(ctx.codes);

    if (!Object.prototype.hasOwnProperty.call(classMap, obj.activeClass)) {
      errors.push("Unknown activeClass: " + obj.activeClass);
    } else if (!Object.prototype.hasOwnProperty.call(classMap[obj.activeClass], obj.activeSpec)) {
      errors.push("Unknown activeSpec: " + obj.activeSpec);
    }
    if (!Object.prototype.hasOwnProperty.call(classMap, obj.compareClass)) {
      errors.push("Unknown compareClass: " + obj.compareClass);
    } else if (!Object.prototype.hasOwnProperty.call(classMap[obj.compareClass], obj.compareSpec)) {
      errors.push("Unknown compareSpec: " + obj.compareSpec);
    }
    if (obj.mode !== "pvp" && obj.mode !== "pve") {
      errors.push("Invalid mode: " + obj.mode);
    }
    if (!Object.prototype.hasOwnProperty.call(HARDWARE_PRESETS, obj.hardware)) {
      errors.push("Unknown hardware preset: " + obj.hardware);
    }
    if (!Object.prototype.hasOwnProperty.call(REACH_PRESETS, obj.reach)) {
      errors.push("Unknown reach preset: " + obj.reach);
    }
    if (typeof obj.includeSkyriding !== "boolean") errors.push("includeSkyriding must be boolean");
    if (typeof obj.includeTrinket !== "boolean") errors.push("includeTrinket must be boolean");
    if (typeof obj.includeZLeave !== "boolean") errors.push("includeZLeave must be boolean");

    validateKeyOverridesObject(obj.keyOverrides, lookup, errors);
    validateSpellSwapsObject(obj.spellSwaps, classMap, errors);

    return {
      ok: errors.length === 0,
      errors: errors,
      value: errors.length === 0 ? obj : null,
    };
  }

  function clearOverridesForPresetChange(keyOverrides, presetType, presetName) {
    var table =
      presetType === "hardware"
        ? HARDWARE_PRESETS[presetName]
        : presetType === "reach"
          ? REACH_PRESETS[presetName]
          : null;
    if (!table) {
      throw new Error("Unknown preset: " + presetType + "/" + presetName);
    }
    var src = keyOverrides && typeof keyOverrides === "object" ? keyOverrides : {};
    var nextOverrides = {};
    var clearedCommands = [];
    var cmds = Object.keys(src);
    for (var i = 0; i < cmds.length; i++) {
      var cmd = cmds[i];
      if (Object.prototype.hasOwnProperty.call(table, cmd)) {
        clearedCommands.push(cmd);
      } else {
        nextOverrides[cmd] = src[cmd];
      }
    }
    return {
      nextOverrides: nextOverrides,
      clearedCommands: clearedCommands,
    };
  }

  return Object.freeze({
    MYSLOT_VERSION: MYSLOT_VERSION,
    HEADER: HEADER,
    STORAGE_KEY: STORAGE_KEY,
    PRESET_SCHEMA: PRESET_SCHEMA,
    MAX_PRESET_BYTES: MAX_PRESET_BYTES,
    UNSAFE_PII_RE: UNSAFE_PII_RE,
    MOD_ALT: MOD_ALT,
    MOD_CTRL: MOD_CTRL,
    MOD_SHIFT: MOD_SHIFT,
    MOD_META: MOD_META,
    MOD_ORDER: MOD_ORDER,
    MOD_STRING_TO_CODE: MOD_STRING_TO_CODE,
    MOD_CODE_TO_STRING: MOD_CODE_TO_STRING,
    REACH_PRESETS: REACH_PRESETS,
    HARDWARE_PRESETS: HARDWARE_PRESETS,
    BROWSER_RESERVED_COMBOS: BROWSER_RESERVED_COMBOS,
    CODE_TO_WOW_KEY: CODE_TO_WOW_KEY,
    utf8ByteLength: utf8ByteLength,
    crc32: crc32,
    checksum: checksum,
    encodeMyslot: encodeMyslot,
    decodeMyslot: decodeMyslot,
    buildCodesLookup: buildCodesLookup,
    parseWoWKey: parseWoWKey,
    addModifierToKey: addModifierToKey,
    isForbiddenKey: isForbiddenKey,
    encodeModString: encodeModString,
    decodeKeyObjToString: decodeKeyObjToString,
    encodeKeyStringToObj: encodeKeyStringToObj,
    slotIdToCommand: slotIdToCommand,
    extractBaseBinds: extractBaseBinds,
    resolveEffectiveBinds: resolveEffectiveBinds,
    isOmittedSlotId: isOmittedSlotId,
    computeNextSpellSwaps: computeNextSpellSwaps,
    applySpellSwaps: applySpellSwaps,
    parseMacroModConditionals: parseMacroModConditionals,
    evaluateMacroModifierImpact: evaluateMacroModifierImpact,
    buildAndValidateProfile: buildAndValidateProfile,
    encodeProfile: encodeProfile,
    normalizeInputEvent: normalizeInputEvent,
    validatePreset: validatePreset,
    validateBuilderState: validateBuilderState,
    clearOverridesForPresetChange: clearOverridesForPresetChange,
  });
});
