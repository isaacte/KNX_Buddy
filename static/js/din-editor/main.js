// Arranque del diseñador de cuadro DIN. Se carga como módulo antes de Alpine (ver base.html).
/* global Alpine */
import { emit } from "../core/bus.js";
import { createStore } from "../core/store.js";
import { createActions } from "./actions.js";
import { panelEditorComponent } from "./panel.js";
import { createDinStage } from "./stage.js";
import { emptyState } from "./state.js";

const root = document.getElementById("panel-editor");
const panelId = Number(root.dataset.panelId);
const container = document.getElementById("din-canvas");

export const store = createStore(emptyState());
const actions = createActions(store);

// El canvas habla con el panel Alpine solo a través del store y del bus (no a través del objeto
// del componente: Alpine lo envuelve en un proxy reactivo y escribir en el original no repinta).
const canvas = createDinStage(container, store, {
  onSelect: (id) => actions.select(id),
  onMove: (id, railId, position, error) => {
    if (error) return emit("error", error);
    actions.moveModule(id, railId, position).catch(() => {});
  },
});

document.addEventListener("alpine:init", () => {
  Alpine.data("panelEditor", () => panelEditorComponent(store, actions, canvas));
});

actions.load(panelId).catch((error) => {
  root.dataset.error = error.message;
  container.textContent = `No se pudo cargar el cuadro: ${error.message}`;
});

window.knxPanel = { store, actions, canvas };
