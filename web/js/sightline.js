const SAMPLES = 28;
const NEAREST = 0.12;
const CLEARANCE = 0.07;
const LOWEST_PITCH = 12;
const SAME = 0.01;
const RAD = Math.PI / 180;

function clearPitch(transform, terrain, pitch) {
  if (pitch <= LOWEST_PITCH) return pitch;
  const center = transform.center;
  const camera = transform.getCameraLngLat();
  const span = Math.hypot(camera.lng - center.lng, camera.lat - center.lat);
  const height = transform.getCameraAltitude() - transform.elevation;
  if (!(span > 0) || !(height > 0)) return pitch;
  const distance = height / Math.cos(transform.pitch * RAD);
  const reach = distance * Math.sin(pitch * RAD);
  const stretch = Math.sin(pitch * RAD) / Math.sin(transform.pitch * RAD);
  let steepest = 0;
  for (let i = 0; i <= SAMPLES; i += 1) {
    const f = NEAREST + ((1 - NEAREST) * i) / SAMPLES;
    const point = center.constructor.convert([
      center.lng + (camera.lng - center.lng) * f * stretch,
      center.lat + (camera.lat - center.lat) * f * stretch,
    ]);
    const ground = terrain.getElevationForLngLatZoom(point, transform.zoom) + CLEARANCE * distance * f;
    steepest = Math.max(steepest, (ground - transform.elevation) / (f * reach));
  }
  if (steepest <= 0) return pitch;
  return Math.max(LOWEST_PITCH, Math.min(pitch, Math.atan(1 / steepest) / RAD));
}

export function createSightline(map) {
  let wanted = null;
  let held = null;
  let given = null;

  const update = (pushed) => {
    if (!map.terrain) return {};
    const transform = map._requestedCameraState ?? pushed;
    const asked = transform.pitch;
    const untouched = [held, given].some((p) => p !== null && Math.abs(asked - p) < SAME);
    if (!untouched || wanted === null) wanted = asked;
    if (transform.pitch < 1) {
      given = asked;
      return { pitch: asked, zoom: transform.zoom };
    }
    given = clearPitch(transform, map.terrain, wanted);
    return { pitch: given, zoom: transform.zoom };
  };
  const hold = () => { held = map.getPitch(); };
  const settle = () => {
    if (!map.terrain || map.isMoving() || map.getPitch() < 1) return;
    const clear = clearPitch(map.transform, map.terrain, map.getPitch());
    if (map.getPitch() - clear > 0.5) map.easeTo({ duration: 250 });
  };

  return {
    start() {
      wanted = held = given = null;
      map.transformCameraUpdate = update;
      map.on("moveend", hold);
      map.on("idle", settle);
    },
    stop() {
      map.transformCameraUpdate = null;
      map.off("moveend", hold);
      map.off("idle", settle);
    },
  };
}
