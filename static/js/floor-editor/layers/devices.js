// Capa 3+4: dispositivos de la planta con su etiqueta (código corto). Arrastrables en modo diseño.
// Icono y etiqueta mantienen tamaño constante en pantalla (escala inversa al zoom).
/* global Konva */
import { floorDevices } from "../../core/store.js";
import { iconFor } from "./icons.js";

export function createDevicesLayer(store, { onSelect, onMove, onHover, planSize }) {
  const layer = new Konva.Layer();
  const groups = new Map();

  const inverse = () => 1 / (store.state.view.scale || 1);

  const render = (state) => {
    layer.destroyChildren();
    groups.clear();
    const design = state.mode === "design";
    for (const device of floorDevices(state)) {
      const group = new Konva.Group({
        x: device.x,
        y: device.y,
        scaleX: inverse(),
        scaleY: inverse(),
        draggable: design,
        name: "device",
        id: `device-${device.id}`,
      });
      if (state.selection.deviceId === device.id) {
        group.add(new Konva.Circle({ radius: 19, stroke: "#0ea5e9", strokeWidth: 3, fill: "rgba(14,165,233,0.12)" }));
      }
      group.add(iconFor(device, state.runtime[device.id]));
      const label = new Konva.Label({ y: 18, opacity: 0.95 });
      label.add(new Konva.Tag({ fill: "#ffffff", stroke: "#e2e8f0", strokeWidth: 1, cornerRadius: 3 }));
      label.add(
        new Konva.Text({ text: device.code, fontSize: 11, fontFamily: "ui-monospace, monospace", padding: 2, fill: "#0f172a" }),
      );
      label.offsetX(label.width() / 2);
      group.add(label);

      group.on("mouseenter", () => {
        layer.getStage().container().style.cursor = design ? "move" : "pointer";
        onHover?.(device.id);
      });
      group.on("mouseleave", () => {
        layer.getStage().container().style.cursor = "";
        onHover?.(null);
      });
      group.on("click tap", (event) => {
        event.cancelBubble = true;
        onSelect(device.id);
      });
      group.on("dragend", () => {
        const { width, height } = planSize();
        const x = Math.max(0, Math.min(width, group.x()));
        const y = Math.max(0, Math.min(height, group.y()));
        group.position({ x, y });
        onMove(device.id, x, y);
      });
      layer.add(group);
      groups.set(device.id, group);
    }
    layer.batchDraw();
  };

  const rescale = () => {
    const s = inverse();
    for (const group of groups.values()) group.scale({ x: s, y: s });
    layer.batchDraw();
  };

  store.subscribe((state, previous) => {
    if (
      state.devices !== previous.devices ||
      state.floor !== previous.floor ||
      state.selection.deviceId !== previous.selection.deviceId ||
      state.runtime !== previous.runtime ||
      state.mode !== previous.mode
    ) {
      render(state);
    } else if (state.view.scale !== previous.view.scale) {
      rescale();
    }
  });
  render(store.state);
  return layer;
}
