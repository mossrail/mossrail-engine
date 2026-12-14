/** Optional browser accessibility-safe routing; an accepted request is not hardware proof. */
export function dispatchHaptic(event, {enabled = true, vibrate} = {}) {
  const done = (triggered, reason) => ({triggered, reason});
  if (enabled !== true) return done(false, "disabled");
  if (event === null || typeof event !== "object" ||
      (event.reduced !== undefined && typeof event.reduced !== "boolean")) {
    return done(false, "invalid-event");
  }
  if (event.reduced) return done(false, "reduced");
  const raw = event.pattern;
  if (!Array.isArray(raw) || raw.length < 1 || raw.length > 9 || raw.length % 2 === 0) {
    return done(false, "invalid-pattern");
  }
  const pattern = [];
  let total = 0;
  let pulse = false;
  for (let i = 0; i < raw.length; i++) {
    const n = raw[i];
    if (!Number.isSafeInteger(n) || n < 0 || n > 200) return done(false, "invalid-pattern");
    total += n;
    if (i % 2 === 0 && n > 0) pulse = true;
    pattern.push(n);
  }
  if (total > 500 || !pulse) return done(false, "invalid-pattern");

  try {
    let adapter = vibrate;
    if (adapter === undefined) {
      const api = globalThis.navigator;
      if (typeof api?.vibrate !== "function") return done(false, "unavailable");
      adapter = api.vibrate.bind(api);
    }
    if (typeof adapter !== "function") return done(false, "unavailable");
    return adapter(pattern) === true ? done(true, "accepted") : done(false, "rejected");
  } catch {
    return done(false, "failed");
  }
}

const SHAKE_X = [1, -1, .72, -.64, .43, -.36, .22, -.12];
const SHAKE_Y = [-.38, .52, -.56, .32, -.24, .19, -.08, .06];
const SQUASH = [1, -.52, .42, -.26, .20, -.14, .08, -.05];
const NEUTRAL = Object.freeze({shakeX: 0, shakeY: 0, scaleX: 1, scaleY: 1});

/** tick is elapsed simulation ticks after impact, never browser wall time. */
export function impactPose(tick, amplitude, reduced = false) {
  if (!Number.isSafeInteger(tick) || tick < 0 || !Number.isFinite(amplitude) ||
      amplitude < 0 || amplitude > 64 || typeof reduced !== "boolean") {
    throw new RangeError("invalid impact pose parameters");
  }
  if (reduced || tick >= SHAKE_X.length || amplitude === 0) return {...NEUTRAL};
  const decay = ((SHAKE_X.length - tick) / SHAKE_X.length) ** 2;
  const scaleX = 1 + Math.min(.22, amplitude / 100) * SQUASH[tick] * decay;
  return {
    shakeX: amplitude * SHAKE_X[tick] * decay,
    shakeY: amplitude * SHAKE_Y[tick] * decay,
    scaleX,
    scaleY: 1 / scaleX,
  };
}
