const parts = new Map();

function publish(map) {
  const source = map.getSource("tool");
  if (!source) return;
  const features = [];
  for (const list of parts.values()) features.push(...list);
  source.setData({ type: "FeatureCollection", features });
}

export function setToolFeatures(map, name, features) {
  if (features.length) parts.set(name, features);
  else parts.delete(name);
  publish(map);
}

export function clearToolFeatures(map, name) {
  setToolFeatures(map, name, []);
}

export function line(coords, props = {}) {
  return { type: "Feature", properties: props, geometry: { type: "LineString", coordinates: coords } };
}

export function point(coord, props = {}) {
  return { type: "Feature", properties: props, geometry: { type: "Point", coordinates: coord } };
}
