// Arranque del editor de plano. Se carga como módulo antes de Alpine (ver base.html).
/* global Alpine */
import { createStore, emptyState, fromCanvas } from "../core/store.js";
import { createActions } from "./actions.js";
import { createBackgroundLayer } from "./layers/background.js";
import { createDevicesLayer } from "./layers/devices.js";
import { createHighlightLayer } from "./layers/highlight.js";
import { createRoomsLayer } from "./layers/rooms.js";
import { floorEditorComponent } from "./mapping-panel.js";
import { createStage } from "./stage.js";

const root = document.getElementById("floor-editor");
const floorId = Number(root.dataset.floorId);
const container = document.getElementById("floor-canvas");

export const store = createStore(emptyState());
const actions = createActions(store);
const canvas = createStage(container, store);

let component;
document.addEventListener("alpine:init", () => {
  Alpine.data("floorEditor", () => (component = floorEditorComponent(store, actions, canvas)));
});

let fitted = false;
const fitOnce = () => {
  if (!fitted && store.state.ready) {
    fitted = true;
    canvas.fit();
  }
};

canvas.stage.add(createBackgroundLayer(store, fitOnce));
canvas.stage.add(createRoomsLayer(store));
canvas.stage.add(createHighlightLayer(store));
canvas.stage.add(
  createDevicesLayer(store, {
    onSelect: (id) => actions.select(id),
    onMove: (id, x, y) => actions.moveDevice(id, x, y),
    onHover: (id) => component?.hoverDevice(id),
    planSize: canvas.planSize,
  }),
);
canvas.stage.on("click tap", (event) => {
  // El fondo no escucha eventos: un clic fuera de los dispositivos llega al propio Stage.
  if (event.target === canvas.stage) actions.select(null);
});

canvas.viewCenter = () => {
  const { stage } = canvas;
  const s = stage.scaleX();
  return { x: (stage.width() / 2 - stage.x()) / s, y: (stage.height() / 2 - stage.y()) / s };
};

actions
  .load(floorId)
  .then((data) => store.apply(fromCanvas(data)))
  .catch((error) => {
    root.dataset.error = error.message;
    container.textContent = `No se pudo cargar el plano: ${error.message}`;
  });

// Acceso para depurar desde la consola y para la Fase 2 (el simulador escribirá en store.runtime).
window.knxEditor = { store, actions, canvas };
