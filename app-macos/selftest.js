const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
for (let i = 0; i < 300 && !window.__me; i++) await sleep(200);
const me = window.__me;
if (!me) return "NOT READY visibility=" + document.visibilityState + " focus=" + document.hasFocus();
const settle = async (limit) => {
  const start = performance.now();
  while (me.map.isMoving() && performance.now() - start < limit) await sleep(100);
  return !me.map.isMoving();
};
const get = async (u) => {
  try {
    const r = await fetch(u);
    return r.status + " " + (r.headers.get("content-type") || "") + " " + (await r.arrayBuffer()).byteLength;
  } catch (e) {
    return "ERR " + e;
  }
};
me.map.jumpTo({ bearing: 0 });
me.map.rotateTo(135, { duration: 200 });
await settle(4000);
const flatBearing = me.map.getBearing();
const flatPitch = me.map.getPitch();
document.querySelector(".compass-btn").click();
await settle(4000);
const bearingAfterReset = me.map.getBearing();
const entered = await me.earth.enter();
await settle(8000);
const pitchAfterEnter = me.map.getPitch();
me.earth.toggleTilt();
await settle(4000);
const pitchAfterFlatten = me.map.getPitch();
me.earth.toggleTilt();
await settle(4000);
const pitchAfterTilt = me.map.getPitch();
me.map.jumpTo({ center: [-1.2367, -0.7256], zoom: 10.2, pitch: 62, bearing: 20 });
await settle(8000);
const gl = me.map.getCanvas();
return JSON.stringify({
  entered, active: me.earth.isActive(), terrain: !!me.map.getTerrain(), loaded: me.map.loaded(),
  flatBearing, flatPitch, bearingAfterReset,
  pitchAfterEnter, pitchAfterFlatten, pitchAfterTilt, pitchAfterJump: me.map.getPitch(),
  imagery: await get("tiles/imagery/10/508/513.webp"),
  imageryFmt: await get("tiles/imagery/11/1017/1027.webp"),
  dem: await get("tiles/terrain/10/508/513.png"),
  seaTile: await get("tiles/imagery/10/486/486.webp"),
  seaDem: await get("tiles/terrain/9/243/243.png"),
  earthJson: await get("tiles/earth.json"),
  canvas: gl.width + "x" + gl.height,
});
