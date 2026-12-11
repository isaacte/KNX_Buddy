// Estado del canvas, normalizado y sin dependencias (PLAN.md §5).
//
// Las capas Konva y el panel Alpine se suscriben y se redibujan desde aquí; nunca guardan estado
// propio. `mode` y `runtime` existen ya para la Fase 2 (simulador): en la Fase 1 mode = "design"
// y runtime = {} siempre, pero las capas ya leen runtime si trae datos.

export const LOAD_TYPES = new Set(["LOAD_LIGHT", "LOAD_BLIND"]);
export const PRESS_TYPES = ["SHORT", "LONG"];

export function createStore(initial) {
  let state = initial;
  const listeners = new Set();
  return {
    get state() {
      return state;
    },
    // patch: objeto parcial o función (state) => objeto parcial. Sustituye claves de primer nivel.
    apply(patch) {
      const partial = typeof patch === "function" ? patch(state) : patch;
      if (!partial) return;
      const previous = state;
      state = { ...state, ...partial };
      for (const listener of listeners) listener(state, previous);
    },
    subscribe(listener) {
      listeners.add(listener);
      return () => listeners.delete(listener);
    },
  };
}

const byId = (items) => Object.fromEntries(items.map((item) => [item.id, item]));

export function emptyState() {
  return {
    mode: "design", // "design" | "simulate" (Fase 2)
    ready: false,
    floor: null,
    rooms: {},
    devices: {},
    buttons: {},
    actions: {},
    scenes: {},
    catalog: {},
    selection: { deviceId: null, buttonId: null, pressType: null },
    highlight: { sourceId: null, deviceIds: [] },
    view: { scale: 1 },
    runtime: {}, // Fase 2: {deviceId: {on, level, position, moving}}
  };
}

export function fromCanvas(data) {
  return {
    ready: true,
    floor: data.floor,
    rooms: byId(data.rooms),
    devices: byId(data.devices),
    buttons: byId(data.buttons),
    actions: byId(data.actions),
    scenes: byId(data.scenes),
    catalog: byId(data.catalog),
  };
}

// ---- Parches de colecciones -------------------------------------------------------------

export const upsert = (collection, ...items) => (state) => {
  const next = { ...state[collection] };
  for (const item of items) next[item.id] = item;
  return { [collection]: next };
};

export const remove = (collection, ...ids) => (state) => {
  const next = { ...state[collection] };
  for (const id of ids) delete next[id];
  return { [collection]: next };
};

// Al borrar un dispositivo desaparecen sus teclas, sus acciones y su presencia en acciones/escenas.
export const removeDevice = (deviceId) => (state) => {
  const buttonIds = new Set(
    Object.values(state.buttons)
      .filter((b) => b.device_id === deviceId)
      .map((b) => b.id),
  );
  const buttons = Object.fromEntries(Object.entries(state.buttons).filter(([, b]) => !buttonIds.has(b.id)));
  const actions = {};
  for (const action of Object.values(state.actions)) {
    if (buttonIds.has(action.button_id)) continue;
    actions[action.id] = { ...action, target_ids: action.target_ids.filter((id) => id !== deviceId) };
  }
  const scenes = {};
  for (const scene of Object.values(state.scenes)) {
    scenes[scene.id] = { ...scene, targets: scene.targets.filter((t) => t.device_id !== deviceId) };
  }
  const devices = { ...state.devices };
  delete devices[deviceId];
  const selection = state.selection.deviceId === deviceId ? { deviceId: null, buttonId: null, pressType: null } : state.selection;
  return { devices, buttons, actions, scenes, selection, highlight: { sourceId: null, deviceIds: [] } };
};

// Sustituye la acción (button, press) por `action` (o la quita si es null).
export const replaceAction = (buttonId, pressType, action) => (state) => {
  const actions = Object.fromEntries(
    Object.entries(state.actions).filter(([, a]) => !(a.button_id === buttonId && a.press_type === pressType)),
  );
  if (action) actions[action.id] = action;
  return { actions };
};

// ---- Selectores ---------------------------------------------------------------------------

export const isLoad = (device) => LOAD_TYPES.has(device?.device_type);
export const isSwitch = (device) => device?.device_type === "INPUT_SWITCH";
export const isLight = (device) => device?.device_type === "LOAD_LIGHT";
export const isBlind = (device) => device?.device_type === "LOAD_BLIND";
export const isDimmable = (device) => device?.subtype === "DIMMABLE";

const byCode = (a, b) => a.code.localeCompare(b.code, "es", { numeric: true });

export function floorDevices(state) {
  if (!state.floor) return [];
  return Object.values(state.devices)
    .filter((d) => d.floor_id === state.floor.id)
    .sort(byCode);
}

export function projectLoads(state) {
  return Object.values(state.devices).filter(isLoad).sort(byCode);
}

export function buttonsOf(state, deviceId) {
  return Object.values(state.buttons)
    .filter((b) => b.device_id === deviceId)
    .sort((a, b) => a.index - b.index);
}

export function actionFor(state, buttonId, pressType) {
  return Object.values(state.actions).find((a) => a.button_id === buttonId && a.press_type === pressType) ?? null;
}

// Cargas que mueve una acción (directas o vía escena). Port de mapping.affected_device_ids.
export function actionTargets(state, action) {
  if (!action) return [];
  if (action.action_type === "SCENE") {
    return (state.scenes[action.scene_id]?.targets ?? []).map((t) => t.device_id);
  }
  return action.target_ids;
}

export function affectedIds(state, buttonId, pressType = null) {
  const presses = pressType ? [pressType] : PRESS_TYPES;
  const ids = [];
  for (const press of presses) {
    for (const id of actionTargets(state, actionFor(state, buttonId, press))) {
      if (!ids.includes(id)) ids.push(id);
    }
  }
  return ids;
}

export function switchAffectedIds(state, deviceId) {
  const ids = new Set();
  for (const button of buttonsOf(state, deviceId)) {
    for (const id of affectedIds(state, button.id)) ids.add(id);
  }
  return [...ids];
}

// Teclas que controlan una carga: [{button, device, action}] (para "Controlada por").
export function controllersOf(state, loadId) {
  const result = [];
  for (const action of Object.values(state.actions)) {
    if (!actionTargets(state, action).includes(loadId)) continue;
    const button = state.buttons[action.button_id];
    const device = button && state.devices[button.device_id];
    if (device) result.push({ button, device, action });
  }
  return result.sort((a, b) => byCode(a.device, b.device) || a.button.index - b.button.index);
}

// Cargas compatibles con un tipo de acción (espejo de mapping.validate_action).
export function compatibleLoads(state, actionType) {
  const loads = projectLoads(state);
  switch (actionType) {
    case "TOGGLE":
      return loads.filter(isLight);
    case "DIM_UP":
    case "DIM_DOWN":
      return loads.filter((d) => isLight(d) && isDimmable(d));
    case "BLIND_UP":
    case "BLIND_DOWN":
      return loads.filter(isBlind);
    case "ON":
    case "OFF":
      return loads;
    default:
      return [];
  }
}
