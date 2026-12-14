'use strict';
/* Per-tick synchronous sampling for Oficina Node runtime and adapters.
   Export JSONL after the run to keep serialisation and I/O outside the sample. */
const limit = 100000;
function profileTicks(update, inputs) {
  if (typeof update !== 'function' || !Array.isArray(inputs) || !inputs.length || inputs.length > limit)
    throw new TypeError('Expected synchronous update and 1–100000 input ticks');
  const measured = new Array(inputs.length);
  for (let tick = 0; tick < inputs.length; tick++) {
    const input = inputs[tick];
    const start = process.hrtime.bigint();
    const result = update(input, tick);
    const stop = process.hrtime.bigint();
    if (result !== null && result !== undefined && typeof result.then === 'function')
      throw new TypeError('Async updates are not a synchronous update cost');
    const duration_ns = Number(stop - start);
    if (!Number.isSafeInteger(duration_ns) || duration_ns < 0) throw new RangeError('Invalid measured duration');
    measured[tick] = {tick, duration_ns};
  }
  return measured.map(row => JSON.stringify(row)).join('\n') + '\n';
}
module.exports = Object.freeze({profileTicks});
