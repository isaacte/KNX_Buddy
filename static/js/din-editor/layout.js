// Reglas del cuadro DIN en el cliente: espejo de apps/panel/services/{layout,assignment}.py.
// Sirven para el rechazo visual en vivo (arrastrar en rojo) y para rellenar selectores; el servidor
// vuelve a validar todo y es quien manda (tests en tests/test_panel_layout.py).

export const RAIL_CAPACITIES = [12, 18, 24];

export const channelLabel = (channel) => (channel >= 1 && channel <= 26 ? String.fromCharCode(64 + channel) : String(channel));

export const isActuator = (m) => m?.device_type === "ACTUATOR";
export const isProtection = (m) => m?.device_type === "PROTECTION";
export const isLoadProtection = (m) => isProtection(m) && (m.subtype === "MCB" || m.subtype === "RCBO");

// ---- Huecos -------------------------------------------------------------------------------

export function railModules(state, railId, excludeId = null) {
  return Object.values(state.modules)
    .filter((m) => m.rail_id === railId && m.id !== excludeId)
    .sort((a, b) => a.position - b.position);
}

export function segments(state, railId, excludeId = null) {
  return railModules(state, railId, excludeId).map((m) => [m.position, m.position + m.width]);
}

export function freeGaps(state, rail, excludeId = null) {
  const gaps = [];
  let cursor = 0;
  for (const [start, end] of segments(state, rail.id, excludeId)) {
    if (start > cursor) gaps.push([cursor, start - cursor]);
    cursor = Math.max(cursor, end);
  }
  if (cursor < rail.capacity_modules) gaps.push([cursor, rail.capacity_modules - cursor]);
  return gaps;
}

export function usedModules(state, railId) {
  return railModules(state, railId).reduce((sum, m) => sum + m.width, 0);
}

export function firstFit(state, rail, width, excludeId = null) {
  const gap = freeGaps(state, rail, excludeId).find(([, size]) => size >= width);
  return gap ? gap[0] : null;
}

// null si cabe; si no, el motivo (mismo texto que el servidor, más o menos).
export function placementError(state, rail, width, position, excludeId = null) {
  if (position < 0 || position + width > rail.capacity_modules) {
    return `No cabe: ${width}U desde la posición ${position + 1} supera los ${rail.capacity_modules}U del carril.`;
  }
  for (const [start, end] of segments(state, rail.id, excludeId)) {
    if (position < end && start < position + width) return `Se solapa con el módulo de las posiciones ${start + 1}–${end}.`;
  }
  return null;
}

// ---- Canales ------------------------------------------------------------------------------

const BLIND_ACTUATORS = new Set(["SHUTTER", "MULTIFUNCTION"]);
const DIMMER_ACTUATORS = new Set(["DIMMING"]);
const SWITCH_ACTUATORS = new Set(["SWITCHING", "MULTIFUNCTION"]);

export const isBlindLoad = (load) => load?.device_type === "LOAD_BLIND";

export function compatibleSubtypes(load) {
  if (isBlindLoad(load)) return BLIND_ACTUATORS;
  if (load.subtype === "DIMMABLE") return DIMMER_ACTUATORS;
  return SWITCH_ACTUATORS;
}

export const isCompatible = (load, actuator) => isActuator(actuator) && compatibleSubtypes(load).has(actuator.subtype);

export const spanFor = (load, actuator) => (isBlindLoad(load) ? actuator.blind_channel_span || 1 : 1);

// {canal: {loadId, primary}} incluido el segundo canal reservado de las persianas de 2 salidas.
export function channelMap(state, actuator, excludeLoadId = null) {
  const used = {};
  for (const a of Object.values(state.assignments)) {
    if (a.actuator_id !== actuator.id || a.load_id === excludeLoadId) continue;
    for (let i = 0; i < (a.span || 1); i++) used[a.channel + i] = { loadId: a.load_id, primary: i === 0 };
  }
  return used;
}

export function freeChannels(state, actuator, span = 1, excludeLoadId = null) {
  const total = actuator.channels_count;
  const used = channelMap(state, actuator, excludeLoadId);
  const result = [];
  for (let c = 1; c + span - 1 <= total; c += span > 1 ? span : 1) {
    let free = true;
    for (let i = 0; i < span; i++) if (used[c + i]) free = false;
    if (free) result.push(c);
  }
  return result;
}

export function actuatorsFor(state, load) {
  return Object.values(state.modules)
    .filter((m) => isCompatible(load, m))
    .map((m) => ({ module: m, free: freeChannels(state, m, spanFor(load, m), load.id) }))
    .sort((a, b) => a.module.code.localeCompare(b.module.code, "es", { numeric: true }));
}
