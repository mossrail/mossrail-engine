/* Local, optional accessibility preferences for the portable player. */
((global) => {
  "use strict";
  const STORAGE_KEY = "mossrail-accessibility-v1";
  const DEFAULT_KEYS = Object.freeze({
    ArrowLeft: 1, KeyA: 1, ArrowRight: 2, KeyD: 2, ArrowUp: 4, KeyW: 4,
    ArrowDown: 8, KeyS: 8, Space: 16, KeyE: 32
  });
  const DEFAULTS = Object.freeze({
    text_pct: 100, contrast: "default", color: "default",
    reduced_motion: false, limit_flashes: false, stable_view: false,
    captions: false, toggle_hold: false, speed_pct: 100, remap: DEFAULT_KEYS
  });
  const KEYS = Object.keys(DEFAULTS);
  const KEY_BITS = [1, 2, 4, 8, 16, 32];
  const BOOLEAN_KEYS = ["reduced_motion", "limit_flashes", "stable_view", "captions", "toggle_hold"];
  const CODE = /^(?:Key[A-Z]|Digit[0-9]|Arrow(?:Up|Down|Left|Right)|Space|Enter|Tab|Escape|Backspace|Delete|Insert|Home|End|PageUp|PageDown|(?:Shift|Control|Alt|Meta)(?:Left|Right)|Numpad(?:[0-9]|Add|Subtract|Multiply|Divide|Decimal|Enter)|F(?:[1-9]|1[0-9]|2[0-4])|(?:Bracket(?:Left|Right)|Minus|Equal|Semicolon|Quote|Backquote|Backslash|Comma|Period|Slash))$/;
  const MAX_BINDS = 64;
  const MAX_SAVE_LENGTH = 4096;
  const DEADZONE = 0.4;
  const owns = (object, key) => Object.prototype.hasOwnProperty.call(object, key);
  const record = (value) => value !== null && typeof value === "object" && !Array.isArray(value);
  const copy = (settings) => ({...settings, remap: {...settings.remap}});

  function validate(candidate) {
    if (!record(candidate) || Reflect.ownKeys(candidate).length !== KEYS.length ||
        !KEYS.every((key) => owns(candidate, key)) ||
        ![100, 125, 150].includes(candidate.text_pct) ||
        !["default", "high"].includes(candidate.contrast) ||
        !["default", "deuteranopia", "tritanopia"].includes(candidate.color) ||
        ![50, 75, 100].includes(candidate.speed_pct) ||
        !BOOLEAN_KEYS.every((key) => typeof candidate[key] === "boolean") ||
        !record(candidate.remap)) throw new TypeError("Invalid portable accessibility preferences.");
    const bindings = Object.entries(candidate.remap);
    if (bindings.length > MAX_BINDS || Reflect.ownKeys(candidate.remap).length !== bindings.length ||
        !bindings.every(([code, bit]) => CODE.exec(code)?.[0] === code && KEY_BITS.includes(bit)))
      throw new TypeError("Invalid portable keyboard bindings.");
    return copy(candidate);
  }

  function safeMask(pad) {
    if (!pad || pad.connected !== true || pad.mapping !== "standard") return 0;
    const buttons = pad.buttons || [], axes = pad.axes || [];
    const pressed = (n) => buttons[n]?.pressed === true;
    const boundedAxis = (n) => typeof axes[n] === "number" && axes[n] >= -1 && axes[n] <= 1 ? axes[n] : 0;
    const x = boundedAxis(0), y = boundedAxis(1);
    return ((pressed(14) || x <= -DEADZONE) ? 1 : 0) |
           ((pressed(15) || x >= DEADZONE) ? 2 : 0) |
           ((pressed(12) || y <= -DEADZONE) ? 4 : 0) |
           ((pressed(13) || y >= DEADZONE) ? 8 : 0) |
           (pressed(0) ? 16 : 0) | (pressed(2) ? 32 : 0);
  }

  function create(host = global) {
    let state = copy(DEFAULTS);
    const listeners = new Set();
    try {
      const raw = host.localStorage?.getItem(STORAGE_KEY);
      if (typeof raw === "string" && raw.length <= MAX_SAVE_LENGTH) state = validate(JSON.parse(raw));
    } catch (_) {
      // Private or unavailable browser storage never blocks local play.
    }
    const get = () => copy(state);
    function commit(next) {
      state = next;
      try { host.localStorage?.setItem(STORAGE_KEY, JSON.stringify(state)); } catch (_) {}
      for (const listener of [...listeners]) {
        try { listener(get()); } catch (_) {}
      }
      return get();
    }
    function set(patch) {
      if (!record(patch) || Reflect.ownKeys(patch).some((key) => !KEYS.includes(key)))
        throw new TypeError("Unknown portable accessibility preference.");
      return commit(validate({...state, ...patch}));
    }
    function key(code) {
      return typeof code === "string" && owns(state.remap, code) ? state.remap[code] : 0;
    }
    function pad() {
      try {
        const pads = host.navigator?.getGamepads?.();
        if (!pads || !Number.isInteger(pads.length) || pads.length < 0) return 0;
        for (let index = 0; index < Math.min(pads.length, 16); ++index) {
          const mask = safeMask(pads[index]);
          if (mask) return mask;
        }
      } catch (_) {}
      return 0;
    }
    function subscribe(listener) {
      if (typeof listener !== "function") throw new TypeError("Expected a preferences observer.");
      listeners.add(listener);
      return () => listeners.delete(listener);
    }
    return Object.freeze({get, set, reset: () => commit(copy(DEFAULTS)), key, pad, subscribe});
  }

  global.MossrailA11yPreferences = Object.freeze({create});
})(globalThis);
