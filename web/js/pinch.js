const TWIST_THRESHOLD = 8;

export function installPinchZoom(map) {
  const el = map.getCanvasContainer();
  let startZoom = null;
  let startBearing = 0;
  let twistOffset = null;
  let lastCtrlWheel = 0;
  let touching = false;
  let ignoreGesture = false;
  const trackTouches = (e) => { touching = e.touches.length > 0; };
  for (const type of ["touchstart", "touchend", "touchcancel"]) {
    el.addEventListener(type, trackTouches, { capture: true, passive: true });
  }
  el.addEventListener("wheel", (e) => { if (e.ctrlKey) lastCtrlWheel = performance.now(); }, { capture: true, passive: true });
  const anchor = (e) => {
    const r = el.getBoundingClientRect();
    return map.unproject([e.clientX - r.left, e.clientY - r.top]);
  };
  el.addEventListener("gesturestart", (e) => {
    e.preventDefault();
    ignoreGesture = touching;
    startZoom = map.getZoom();
    startBearing = map.getBearing();
    twistOffset = null;
  });
  el.addEventListener("gesturechange", (e) => {
    e.preventDefault();
    if (ignoreGesture || startZoom === null || performance.now() - lastCtrlWheel < 150 || !(e.scale > 0)) return;
    const zoom = Math.min(map.getMaxZoom(), Math.max(map.getMinZoom(), startZoom + Math.log2(e.scale)));
    const twist = e.rotation || 0;
    if (twistOffset === null && Math.abs(twist) > TWIST_THRESHOLD) twistOffset = Math.sign(twist) * TWIST_THRESHOLD;
    const bearing = twistOffset === null ? startBearing : startBearing - (twist - twistOffset);
    map.easeTo({ zoom, bearing, around: anchor(e), duration: 0 });
  });
  el.addEventListener("gestureend", (e) => {
    e.preventDefault();
    ignoreGesture = false;
    startZoom = null;
  });
}
