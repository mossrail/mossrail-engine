'use strict';
/* Small deterministic workload for exercising the actual Oficina raster runtime.
   Host-dependent timings are observations, not conformance targets. */
const { profileTicks } = require('./perf-sampler.cjs');
const { inverseRgba } = require('./raster-web-runtime.js');
const count = process.argv.length === 3 && /^[1-9][0-9]*$/.test(process.argv[2]) ? Number(process.argv[2])
  : process.argv.length === 2 ? 360 : NaN;
if (!Number.isSafeInteger(count) || count < 1 || count > 100000) {
  process.stderr.write('Usage: node tools/profile-raster.cjs [1–100000 samples]\n');
  process.exit(2);
}
const w = 48, h = 40, n = w * h;
const pixels = new Uint8ClampedArray(n * 4), dest = new Uint8ClampedArray(n * 4);
for (let i=0;i<n;i++) {
  pixels[i*4] = (47*i)%251; pixels[i*4+1] = (19*i)%251; pixels[i*4+2] = (83*i)%251;
  pixels[i*4+3] = i%13===0 ? 0 : 255;
}
const fields = Array.from({length:16}, (_, t) => {
  const flow = new Float32Array(n * 2);
  for (let i=0;i<n;i++) {
    flow[i*2] = ((t+(i%w))%11-5)/3;
    flow[i*2+1] = ((t+(Math.floor(i/w)))%9-4)/4;
  }
  return { bx:0,by:0,bw:w,bh:h,land:h-1,pixels,flow,width:w };
});
process.stdout.write(profileTicks(input => inverseRgba(input,dest),Array.from({length:count},(_,i)=>fields[i%fields.length])));
