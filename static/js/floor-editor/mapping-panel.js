// Componente Alpine de toda la página del editor: paleta, propiedades, mapeo de teclas y escenas.
// Lee del store (copia reactiva en `st`) y escribe solo a través de `actions`.
import { on } from "../core/bus.js";
import {
  PRESS_TYPES,
  actionFor,
  actionTargets,
  buttonsOf,
  compatibleLoads,
  controllersOf,
  emptyState,
  floorDevices,
  isLoad,
  isSwitch,
  projectLoads,
  switchAffectedIds,
} from "../core/store.js";

export const ACTION_TYPES = [
  ["TOGGLE", "Conmutar"],
  ["ON", "Encender / bajar"],
  ["OFF", "Apagar / subir"],
  ["DIM_UP", "Regular +"],
  ["DIM_DOWN", "Regular −"],
  ["BLIND_UP", "Subir persiana"],
  ["BLIND_DOWN", "Bajar persiana"],
  ["SCENE", "Escena"],
];
const ACTION_LABELS = Object.fromEntries(ACTION_TYPES);
export const PRESS_LABELS = { SHORT: "Corta", LONG: "Larga" };
const SCENE_COMMANDS = [
  ["ON", "Encender / bajar"],
  ["OFF", "Apagar / subir"],
  ["DIM_VALUE", "Regulación %"],
  ["BLIND_POSITION", "Posición %"],
];
const TYPE_LABELS = { LOAD_LIGHT: "Luces", LOAD_BLIND: "Persianas", INPUT_SWITCH: "Pulsadores" };

const emptyDraft = () => ({ action_type: "", target_ids: [], scene_id: null });
const draftFrom = (action) =>
  action ? { action_type: action.action_type, target_ids: [...action.target_ids], scene_id: action.scene_id } : emptyDraft();
const sameDraft = (a, b) =>
  a.action_type === b.action_type &&
  (a.scene_id ?? null) === (b.scene_id ?? null) &&
  [...a.target_ids].sort().join() === [...b.target_ids].sort().join();

export function floorEditorComponent(store, actions, canvas) {
  return {
    st: emptyState(),
    tab: "device",
    message: "",
    messageKind: "error",
    activeRoomId: "",
    paletteFilter: "",
    deviceForm: { code: "", label: "", room_id: "" },
    deviceError: "",
    drafts: { SHORT: emptyDraft(), LONG: emptyDraft() },
    pressErrors: { SHORT: "", LONG: "" },
    saving: { SHORT: false, LONG: false },
    buttonLabel: "",
    sceneEdit: null,
    sceneError: "",
    hovering: false,

    actionTypes: ACTION_TYPES,
    pressTypes: PRESS_TYPES,
    pressLabels: PRESS_LABELS,
    sceneCommands: SCENE_COMMANDS,

    init() {
      this.st = store.state;
      store.subscribe((state, previous) => {
        this.st = state;
        if (state.selection.deviceId !== previous.selection.deviceId) this.resetDeviceForm();
        if (state.selection.buttonId !== previous.selection.buttonId) this.resetDrafts();
        if (!this.hovering) this.refreshHighlight();
      });
      on("error", (text) => this.flash(text));
    },

    // ---- Lecturas ---------------------------------------------------------------------------
    get floorDevices() {
      return floorDevices(this.st);
    },
    get selected() {
      return this.st.devices[this.st.selection.deviceId] ?? null;
    },
    get selectedButton() {
      return this.st.buttons[this.st.selection.buttonId] ?? null;
    },
    get floorRooms() {
      return Object.values(this.st.rooms)
        .filter((r) => r.floor_id === this.st.floor?.id)
        .sort((a, b) => a.code.localeCompare(b.code));
    },
    get paletteGroups() {
      const q = this.paletteFilter.trim().toLowerCase();
      const groups = {};
      for (const item of Object.values(this.st.catalog)) {
        const text = `${item.manufacturer} ${item.reference} ${item.name}`.toLowerCase();
        if (q && !text.includes(q)) continue;
        (groups[item.device_type] ??= []).push(item);
      }
      return ["LOAD_LIGHT", "LOAD_BLIND", "INPUT_SWITCH"]
        .filter((t) => groups[t])
        .map((t) => ({ type: t, label: TYPE_LABELS[t], items: groups[t] }));
    },
    get scenes() {
      return Object.values(this.st.scenes).sort((a, b) => a.number - b.number);
    },
    get loads() {
      return projectLoads(this.st);
    },
    isSwitch,
    isLoad,
    buttons(deviceId) {
      return buttonsOf(this.st, deviceId);
    },
    action(buttonId, press) {
      return actionFor(this.st, buttonId, press);
    },
    roomName(id) {
      const room = this.st.rooms[id];
      return room ? room.name : "Sin estancia";
    },
    floorTag(device) {
      return device.floor_id === this.st.floor?.id ? "" : " · otra planta";
    },
    deviceKind(device) {
      if (device.device_type === "LOAD_LIGHT") return device.subtype === "DIMMABLE" ? "Luz regulable" : "Luz on/off";
      if (device.device_type === "LOAD_BLIND") return "Persiana";
      return `Pulsador ${device.buttons_count} teclas`;
    },
    summary(buttonId, press) {
      const action = this.action(buttonId, press);
      if (!action) return "—";
      const label = ACTION_LABELS[action.action_type];
      if (action.action_type === "SCENE") return `${label}: ${this.st.scenes[action.scene_id]?.name ?? "?"}`;
      const n = action.target_ids.length;
      if (n === 1) return `${label} ${this.st.devices[action.target_ids[0]]?.code ?? ""}`;
      return `${label} ×${n}`;
    },
    controllers() {
      return this.selected ? controllersOf(this.st, this.selected.id) : [];
    },
    candidates(press) {
      return compatibleLoads(this.st, this.drafts[press].action_type);
    },
    isDirty(press) {
      return !sameDraft(this.drafts[press], draftFrom(this.action(this.st.selection.buttonId, press)));
    },

    // ---- Mensajes ---------------------------------------------------------------------------
    flash(text, kind = "error") {
      this.message = text;
      this.messageKind = kind;
      clearTimeout(this._flashTimer);
      this._flashTimer = setTimeout(() => (this.message = ""), 5000);
    },

    // ---- Selección y resaltado ----------------------------------------------------------------
    select(deviceId) {
      actions.select(deviceId);
    },
    selectButton(buttonId) {
      const same = this.st.selection.buttonId === buttonId;
      actions.select(this.st.selection.deviceId, same ? null : buttonId);
    },
    // Resaltado "en reposo": lo que está seleccionado (con los borradores sin guardar).
    refreshHighlight() {
      const sel = this.selected;
      if (!sel) return actions.setHighlight(null, []);
      if (this.selectedButton) {
        const ids = new Set();
        for (const press of PRESS_TYPES) for (const id of this.draftTargets(press)) ids.add(id);
        return actions.setHighlight(sel.id, [...ids]);
      }
      if (isSwitch(sel)) return actions.setHighlight(sel.id, switchAffectedIds(this.st, sel.id));
      // Carga seleccionada: resaltar los pulsadores que la controlan.
      return actions.setHighlight(sel.id, [...new Set(this.controllers().map((c) => c.device.id))]);
    },
    draftTargets(press) {
      const draft = this.drafts[press];
      if (draft.action_type === "SCENE") return (this.st.scenes[draft.scene_id]?.targets ?? []).map((t) => t.device_id);
      return draft.target_ids;
    },
    hoverButton(buttonId, press = null) {
      this.hovering = true;
      const ids = [];
      for (const p of press ? [press] : PRESS_TYPES) {
        for (const id of actionTargets(this.st, actionFor(this.st, buttonId, p))) if (!ids.includes(id)) ids.push(id);
      }
      actions.setHighlight(this.st.buttons[buttonId]?.device_id ?? null, ids);
    },
    hoverDraft(press) {
      this.hovering = true;
      actions.setHighlight(this.st.selection.deviceId, this.draftTargets(press));
    },
    hoverScene(scene) {
      this.hovering = true;
      actions.setHighlight(null, scene.targets.map((t) => t.device_id));
    },
    hoverDevice(deviceId) {
      if (!deviceId) return this.hoverEnd();
      const device = this.st.devices[deviceId];
      if (!device) return;
      this.hovering = true;
      if (isSwitch(device)) actions.setHighlight(device.id, switchAffectedIds(this.st, device.id));
      else actions.setHighlight(null, [device.id]);
    },
    hoverEnd() {
      this.hovering = false;
      this.refreshHighlight();
    },

    // ---- Paleta -------------------------------------------------------------------------------
    paletteDragStart(event, item) {
      event.dataTransfer.setData("application/x-knx-catalog", String(item.id));
      event.dataTransfer.effectAllowed = "copy";
    },
    async dropOnCanvas(event) {
      const id = Number(event.dataTransfer.getData("application/x-knx-catalog"));
      if (!id) return;
      const point = canvas.worldFromDomEvent(event);
      await this.place(id, point);
    },
    async placeAtCenter(item) {
      await this.place(item.id, canvas.viewCenter());
    },
    async place(catalogId, point) {
      try {
        await actions.placeDevice(catalogId, point.x, point.y, this.activeRoomId ? Number(this.activeRoomId) : null);
      } catch (error) {
        this.flash(error.message);
      }
    },
    fit() {
      canvas.fit();
    },
    zoomIn() {
      canvas.zoomIn();
    },
    zoomOut() {
      canvas.zoomOut();
    },

    // ---- Propiedades del dispositivo ----------------------------------------------------------
    resetDeviceForm() {
      const d = this.selected;
      this.deviceError = "";
      this.deviceForm = d ? { code: d.code, label: d.label, room_id: d.room_id ?? "" } : { code: "", label: "", room_id: "" };
      if (d) this.tab = "device";
    },
    async saveDevice(field) {
      const d = this.selected;
      if (!d) return;
      const value = this.deviceForm[field];
      const current = field === "room_id" ? (d.room_id ?? "") : d[field];
      if (String(value) === String(current)) return;
      const patch = field === "room_id" ? { room_id: value === "" ? null : Number(value) } : { [field]: value };
      try {
        this.deviceError = "";
        await actions.updateDevice(d.id, patch);
      } catch (error) {
        this.resetDeviceForm(); // vuelve a los valores guardados…
        this.deviceError = error.message; // …y explica por qué
      }
    },
    async regenerateCode() {
      try {
        const device = await actions.updateDevice(this.selected.id, { regenerate_code: true });
        this.deviceForm.code = device.code;
      } catch (error) {
        this.deviceError = error.message;
      }
    },
    async deleteSelected() {
      const d = this.selected;
      if (!d || !window.confirm(`¿Borrar ${d.code}? Se quitará de todas las teclas y escenas.`)) return;
      try {
        await actions.deleteDevice(d.id);
      } catch (error) {
        this.flash(error.message);
      }
    },

    // ---- Mapeo de teclas ------------------------------------------------------------------------
    resetDrafts() {
      const id = this.st.selection.buttonId;
      this.drafts = { SHORT: draftFrom(this.action(id, "SHORT")), LONG: draftFrom(this.action(id, "LONG")) };
      this.pressErrors = { SHORT: "", LONG: "" };
      this.buttonLabel = this.selectedButton?.label ?? "";
    },
    changeActionType(press) {
      const draft = this.drafts[press];
      // Al cambiar de tipo se conservan solo las cargas compatibles.
      const allowed = new Set(compatibleLoads(this.st, draft.action_type).map((d) => d.id));
      draft.target_ids = draft.target_ids.filter((id) => allowed.has(id));
      if (draft.action_type !== "SCENE") draft.scene_id = null;
      else if (!draft.scene_id && this.scenes.length) draft.scene_id = this.scenes[0].id;
      this.pressErrors[press] = "";
      this.refreshHighlight();
    },
    toggleTarget(press, deviceId) {
      const ids = this.drafts[press].target_ids;
      const i = ids.indexOf(deviceId);
      if (i >= 0) ids.splice(i, 1);
      else ids.push(deviceId);
      this.refreshHighlight();
    },
    selectAll(press, onlyLights = false) {
      const list = this.candidates(press).filter((d) => !onlyLights || d.device_type === "LOAD_LIGHT");
      this.drafts[press].target_ids = list.map((d) => d.id);
      this.refreshHighlight();
    },
    selectNone(press) {
      this.drafts[press].target_ids = [];
      this.refreshHighlight();
    },
    // Atajo "Apagar todo": OFF sobre todas las luces del proyecto.
    allOff(press) {
      this.drafts[press] = { action_type: "OFF", target_ids: this.loads.filter((d) => d.device_type === "LOAD_LIGHT").map((d) => d.id), scene_id: null };
      this.refreshHighlight();
    },
    async savePress(press) {
      const buttonId = this.st.selection.buttonId;
      const draft = this.drafts[press];
      this.saving[press] = true;
      this.pressErrors[press] = "";
      try {
        if (!draft.action_type) await actions.clearAction(buttonId, press);
        else await actions.saveAction(buttonId, press, draft);
        this.drafts[press] = draftFrom(this.action(buttonId, press));
      } catch (error) {
        this.pressErrors[press] = error.message;
      } finally {
        this.saving[press] = false;
        this.refreshHighlight();
      }
    },
    revertPress(press) {
      this.drafts[press] = draftFrom(this.action(this.st.selection.buttonId, press));
      this.pressErrors[press] = "";
      this.refreshHighlight();
    },
    async saveButtonLabel() {
      const button = this.selectedButton;
      if (!button || button.label === this.buttonLabel.trim()) return;
      try {
        await actions.saveButtonLabel(button.id, this.buttonLabel.trim());
      } catch (error) {
        this.flash(error.message);
      }
    },

    // ---- Escenas ------------------------------------------------------------------------------
    newScene() {
      this.sceneError = "";
      this.sceneEdit = { id: null, name: "", number: null, targets: [] };
    },
    editScene(scene) {
      this.sceneError = "";
      this.sceneEdit = { id: scene.id, name: scene.name, number: scene.number, targets: scene.targets.map((t) => ({ ...t })) };
    },
    addSceneTarget() {
      const used = new Set(this.sceneEdit.targets.map((t) => t.device_id));
      const next = this.loads.find((d) => !used.has(d.id));
      if (next) this.sceneEdit.targets.push({ device_id: next.id, command: "OFF", value: null });
    },
    addAllLightsOff() {
      const used = new Set(this.sceneEdit.targets.map((t) => t.device_id));
      for (const d of this.loads) {
        if (d.device_type === "LOAD_LIGHT" && !used.has(d.id)) this.sceneEdit.targets.push({ device_id: d.id, command: "OFF", value: null });
      }
    },
    sceneCommandNeedsValue(command) {
      return command === "DIM_VALUE" || command === "BLIND_POSITION";
    },
    async saveScene() {
      this.sceneError = "";
      const edit = this.sceneEdit;
      const payload = {
        ...edit,
        number: edit.number ? Number(edit.number) : null,
        targets: edit.targets.map((t) => ({
          device_id: Number(t.device_id),
          command: t.command,
          value: this.sceneCommandNeedsValue(t.command) ? Number(t.value ?? 0) : null,
        })),
      };
      try {
        await actions.saveScene(payload);
        this.sceneEdit = null;
        this.flash("Escena guardada.", "ok");
      } catch (error) {
        this.sceneError = error.message;
      }
    },
    async deleteScene(scene) {
      if (!window.confirm(`¿Borrar la escena «${scene.name}»? Las teclas que la usan quedarán sin acción.`)) return;
      try {
        await actions.deleteScene(scene.id);
        this.sceneEdit = null;
      } catch (error) {
        this.flash(error.message);
      }
    },
  };
}
