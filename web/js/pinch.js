export function installPinchZoom(map) {
  const el = map.getCanvasContainer();
  let startZoom = null;
  let lastCtrlWheel = 0;
  el.addEventListener("wheel", (e) => { if (e.ctrlKey) lastCtrlWheel = performance.now(); }, { capture: true, passive: true });
  const anchor = (e) => {
    const r = el.getBoundingClientRect();
    return map.unproject([e.clientX - r.left, e.clientY - r.top]);
  };
  el.addEventListener("gesturestart", (e) => {
    e.preventDefault();
    startZoom = map.getZoom();
  });
  el.addEventListener("gesturechange", (e) => {
    e.preventDefault();
    if (startZoom === null || performance.now() - lastCtrlWheel < 150 || !(e.scale > 0)) return;
    const zoom = Math.min(map.getMaxZoom(), Math.max(map.getMinZoom(), startZoom + Math.log2(e.scale)));
    map.easeTo({ zoom, around: anchor(e), duration: 0 });
  });
  el.addEventListener("gestureend", (e) => {
    e.preventDefault();
    startZoom = null;
  });
}
