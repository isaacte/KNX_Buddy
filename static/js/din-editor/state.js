// Estado normalizado del diseñador de cuadro (se guarda en un store de core/store.js).
const byId = (items, key = "id") => Object.fromEntries(items.map((item) => [item[key], item]));

export function emptyState() {
  return {
    ready: false,
    panel: null,
    panels: [],
    rails: {},
    modules: {}, // de todos los cuadros del proyecto (una carga puede ir a otro cuadro)
    assignments: {}, // por load_id
    loads: {},
    catalog: {},
    selection: { moduleId: null },
    highlight: { moduleIds: [], kind: null }, // kind: "target" | "protection"
    view: { scale: 1 },
  };
}

export function fromLayout(data) {
  return {
    ready: true,
    panel: data.panel,
    panels: data.panels,
    rails: byId(data.rails),
    modules: byId(data.modules),
    assignments: byId(data.assignments, "load_id"),
    loads: byId(data.loads),
    catalog: byId(data.catalog),
  };
}

const byCode = (a, b) => a.code.localeCompare(b.code, "es", { numeric: true });

export const sortedRails = (state) => Object.values(state.rails).sort((a, b) => a.order - b.order);
export const panelModules = (state) => Object.values(state.modules).filter((m) => state.rails[m.rail_id]);
export const pendingLoads = (state) => Object.values(state.loads).filter((l) => !state.assignments[l.id]).sort(byCode);
export const assignedLoads = (state) => Object.values(state.loads).filter((l) => state.assignments[l.id]).sort(byCode);
export const protections = (state) => Object.values(state.modules).filter((m) => m.device_type === "PROTECTION").sort(byCode);
