// Componente Alpine del diseñador de cuadro: paleta, carriles, cargas pendientes y detalle del módulo.
// Lee del store (copia reactiva en `st`) y escribe solo a través de `actions`.
import { on } from "../core/bus.js";
import {
  RAIL_CAPACITIES,
  actuatorsFor,
  channelLabel,
  channelMap,
  firstFit,
  freeChannels,
  isActuator,
  isCompatible,
  isLoadProtection,
  isProtection,
  spanFor,
} from "./layout.js";
import { assignedLoads, emptyState, pendingLoads, protections, sortedRails } from "./state.js";

const TYPE_LABELS = { PROTECTION: "Protecciones", ACTUATOR: "Actuadores KNX", SYSTEM: "Sistema KNX" };
const SUBTYPE_LABELS = {
  MCB: "Magnetotérmico",
  RCD: "Diferencial",
  RCBO: "Magnetotérmico-diferencial",
  SPD: "Sobretensiones",
  SWITCHING: "Actuador de conmutación",
  DIMMING: "Actuador de regulación",
  SHUTTER: "Actuador de persianas",
  MULTIFUNCTION: "Actuador multifunción",
  POWER_SUPPLY: "Fuente de alimentación KNX",
  IP_INTERFACE: "Interfaz IP",
  IP_ROUTER: "Router IP",
};
const byCode = (a, b) => a.code.localeCompare(b.code, "es", { numeric: true });

export function panelEditorComponent(store, actions, canvas) {
  return {
    st: emptyState(),
    tab: "pending",
    message: "",
    messageKind: "error",
    paletteFilter: "",
    capacities: RAIL_CAPACITIES,
    newRailCapacity: 18,
    openLoadId: null,
    form: { actuator_id: "", channel: "", protection_id: "" },
    moduleForm: { code: "", label: "" },
    channelPick: {}, // canal -> load_id elegido en la tabla del actuador
    dragItem: null,

    init() {
      this.st = store.state;
      store.subscribe((state, previous) => {
        this.st = state;
        if (state.selection.moduleId !== previous.selection.moduleId) this.resetModuleForm();
      });
      on("error", (text) => this.flash(text));
    },

    // ---- Lecturas ---------------------------------------------------------------------------
    get rails() {
      return sortedRails(this.st);
    },
    get pending() {
      return pendingLoads(this.st);
    },
    get assigned() {
      return assignedLoads(this.st);
    },
    get pendingByFloor() {
      const groups = {};
      for (const load of this.pending) (groups[load.floor_code] ??= []).push(load);
      return Object.entries(groups).map(([floor, loads]) => ({ floor, loads }));
    },
    get protections() {
      return protections(this.st).filter(isLoadProtection);
    },
    get allProtections() {
      return protections(this.st);
    },
    get selected() {
      return this.st.modules[this.st.selection.moduleId] ?? null;
    },
    get paletteGroups() {
      const q = this.paletteFilter.trim().toLowerCase();
      const groups = {};
      for (const item of Object.values(this.st.catalog)) {
        const text = `${item.manufacturer} ${item.reference} ${item.name}`.toLowerCase();
        if (q && !text.includes(q)) continue;
        (groups[item.device_type] ??= []).push(item);
      }
      return ["PROTECTION", "ACTUATOR", "SYSTEM"]
        .filter((t) => groups[t])
        .map((t) => ({ type: t, label: TYPE_LABELS[t], items: groups[t] }));
    },
    get stats() {
      const total = Object.keys(this.st.loads).length;
      const pending = this.pending.length;
      const unprotected = Object.values(this.st.assignments).filter((a) => !a.protection_id).length;
      return { total, pending, assigned: total - pending, unprotected };
    },

    isActuator,
    isProtection,
    channelLabel,
    subtypeLabel: (subtype) => SUBTYPE_LABELS[subtype] ?? subtype,
    loadKind(load) {
      if (load.device_type === "LOAD_BLIND") return "Persiana";
      return load.subtype === "DIMMABLE" ? "Luz regulable" : "Luz on/off";
    },
    moduleName(id) {
      const m = this.st.modules[id];
      if (!m) return "—";
      const local = this.st.rails[m.rail_id];
      const panel = this.st.panels.find((p) => p.id === m.panel_id);
      return local ? m.code : `${m.code} (${panel?.code ?? "otro cuadro"})`;
    },
    assignmentText(load) {
      const a = this.st.assignments[load.id];
      if (!a) return "";
      const span = a.span > 1 ? `+${channelLabel(a.channel + 1)}` : "";
      return `${this.moduleName(a.actuator_id)} · ${channelLabel(a.channel)}${span}`;
    },
    actuatorOptions(load) {
      return actuatorsFor(this.st, load);
    },
    channelOptions(load, actuatorId) {
      const m = this.st.modules[actuatorId];
      return m ? freeChannels(this.st, m, spanFor(load, m), load.id) : [];
    },
    channelText(load, actuatorId, ch) {
      const m = this.st.modules[actuatorId];
      return m && spanFor(load, m) > 1 ? `${channelLabel(ch)}+${channelLabel(ch + 1)}` : channelLabel(ch);
    },

    // Filas de la tabla de canales del actuador seleccionado.
    get channelRows() {
      const m = this.selected;
      if (!isActuator(m)) return [];
      const used = channelMap(this.st, m);
      const rows = [];
      for (let ch = 1; ch <= m.channels_count; ch++) {
        const use = used[ch];
        const load = use ? this.st.loads[use.loadId] : null;
        rows.push({ channel: ch, label: channelLabel(ch), load, primary: use?.primary ?? false, assignment: load ? this.st.assignments[load.id] : null });
      }
      return rows;
    },
    candidatesFor(channel) {
      const m = this.selected;
      return this.pending.filter((l) => isCompatible(l, m) && freeChannels(this.st, m, spanFor(l, m)).includes(channel));
    },
    get protectedLoads() {
      const m = this.selected;
      if (!m) return [];
      return Object.values(this.st.assignments)
        .filter((a) => a.protection_id === m.id)
        .map((a) => this.st.loads[a.load_id])
        .filter(Boolean)
        .sort(byCode);
    },
    get upstreamOptions() {
      const m = this.selected;
      return this.allProtections.filter((p) => p.id !== m?.id && p.subtype !== "SPD");
    },

    // ---- Mensajes ---------------------------------------------------------------------------
    flash(text, kind = "error") {
      this.message = text;
      this.messageKind = kind;
      clearTimeout(this._flashTimer);
      this._flashTimer = setTimeout(() => (this.message = ""), 4000);
    },
    async run(promise, ok) {
      try {
        const result = await promise;
        if (ok) this.flash(ok, "ok");
        return result;
      } catch {
        return null; // el error ya se mostró vía bus
      }
    },

    // ---- Paleta y carriles ------------------------------------------------------------------
    paletteDragStart(event, item) {
      this.dragItem = item;
      event.dataTransfer.setData("text/plain", String(item.id));
      event.dataTransfer.effectAllowed = "copy";
    },
    paletteDragOver(event) {
      if (this.dragItem) canvas.showGhost(event, this.dragItem.din_modules);
    },
    paletteDragEnd() {
      this.dragItem = null;
      canvas.hideGhost();
    },
    async dropOnCanvas(event) {
      const item = this.dragItem;
      canvas.hideGhost();
      this.dragItem = null;
      if (!item) return;
      const slot = canvas.slotFromDom(event, item.din_modules);
      if (!slot) return this.flash("Añade primero un carril.");
      if (slot.error) return this.flash(slot.error);
      await this.run(actions.placeModule(slot.rail.id, item.id, slot.position));
    },
    async placeFirstFit(item) {
      for (const rail of this.rails) {
        const position = firstFit(this.st, rail, item.din_modules);
        if (position !== null) return this.run(actions.placeModule(rail.id, item.id, position));
      }
      this.flash(`No hay ${item.din_modules}U libres seguidos en ningún carril. Añade un carril o amplíalo.`);
    },
    addRail() {
      return this.run(actions.addRail(Number(this.newRailCapacity)));
    },
    resizeRail(rail, value) {
      return this.run(actions.resizeRail(rail.id, Number(value)));
    },
    deleteRail(rail) {
      const n = Object.values(this.st.modules).filter((m) => m.rail_id === rail.id).length;
      if (n && !window.confirm(`La fila ${rail.order} tiene ${n} módulo(s). ¿Borrarla con ellos y sus asignaciones?`)) return;
      return this.run(actions.deleteRail(rail.id));
    },
    async newPanel() {
      const name = window.prompt("Nombre del nuevo cuadro", "Cuadro secundario");
      if (!name) return;
      const panel = await this.run(actions.createPanel(name));
      if (panel) window.location.href = `/cuadros/${panel.id}/`;
    },
    renamePanel(name) {
      if (name.trim() && name.trim() !== this.st.panel.name) this.run(actions.renamePanel(name.trim()));
    },

    // ---- Cargas pendientes ------------------------------------------------------------------
    openLoad(load) {
      if (this.openLoadId === load.id) {
        this.openLoadId = null;
        return;
      }
      this.openLoadId = load.id;
      const options = this.actuatorOptions(load).filter((o) => o.free.length);
      const first = options[0];
      this.form = {
        actuator_id: first ? String(first.module.id) : "",
        channel: first ? String(first.free[0]) : "",
        protection_id: this.protections.length === 1 ? String(this.protections[0].id) : "",
      };
    },
    pickActuator(load) {
      const free = this.channelOptions(load, Number(this.form.actuator_id));
      this.form.channel = free.length ? String(free[0]) : "";
    },
    async submitAssignment(load) {
      if (!this.form.actuator_id) return this.flash("Elige un actuador.");
      const ok = await this.run(
        actions.assign(
          load.id,
          Number(this.form.actuator_id),
          this.form.channel ? Number(this.form.channel) : null,
          this.form.protection_id ? Number(this.form.protection_id) : null,
        ),
        `${load.code} asignada.`,
      );
      if (ok) this.openLoadId = null;
    },
    // Al pasar por una carga pendiente se resaltan los actuadores compatibles con hueco; por una asignada, su actuador y su protección.
    hoverLoad(load) {
      const a = this.st.assignments[load.id];
      if (a) actions.highlight([a.actuator_id, a.protection_id].filter(Boolean));
      else actions.highlight(this.actuatorOptions(load).filter((o) => o.free.length).map((o) => o.module.id));
    },
    hoverEnd() {
      actions.highlight([]);
    },
    async autoAssignAll() {
      let done = 0;
      for (const load of this.pending) {
        const option = this.actuatorOptions(load).find((o) => o.free.length);
        if (!option) continue;
        const protection = this.protections.length === 1 ? this.protections[0].id : null;
        if (await this.run(actions.assign(load.id, option.module.id, option.free[0], protection))) done++;
      }
      const left = this.pending.length;
      this.flash(
        left ? `${done} asignadas; ${left} sin actuador compatible con canales libres.` : `${done} cargas asignadas.`,
        left ? "error" : "ok",
      );
    },

    // ---- Módulo seleccionado ----------------------------------------------------------------
    select(id) {
      actions.select(id);
      if (id) this.tab = "module";
    },
    resetModuleForm() {
      const m = this.selected;
      this.moduleForm = { code: m?.code ?? "", label: m?.label ?? "" };
      this.channelPick = {};
      if (m) this.tab = "module";
    },
    saveModule() {
      const m = this.selected;
      return this.run(actions.updateModule(m.id, { code: this.moduleForm.code, label: this.moduleForm.label }), "Guardado.");
    },
    setUpstream(value) {
      return this.run(actions.updateModule(this.selected.id, { upstream_id: value ? Number(value) : null }));
    },
    deleteSelected() {
      const m = this.selected;
      if (!m) return;
      const n = Object.values(this.st.assignments).filter((a) => a.actuator_id === m.id).length;
      const extra = n ? ` Sus ${n} carga(s) volverán a pendientes.` : "";
      if (!window.confirm(`¿Quitar ${m.code} del cuadro?${extra}`)) return;
      return this.run(actions.deleteModule(m.id));
    },
    assignToChannel(channel) {
      const loadId = Number(this.channelPick[channel]);
      if (!loadId) return;
      const protection = this.protections.length === 1 ? this.protections[0].id : null;
      this.channelPick[channel] = "";
      return this.run(actions.assign(loadId, this.selected.id, channel, protection));
    },
    unassign(load) {
      return this.run(actions.unassign(load.id));
    },
    setProtection(load, value) {
      return this.run(actions.setProtection(load.id, value ? Number(value) : null));
    },
  };
}
