// Stage Konva del cuadro: una fila por carril DIN, cuadrícula de 1U y módulos arrastrables con snap.
// Al arrastrar, el módulo se pinta en rojo si no cabe (mismas reglas que el servidor, ver layout.js).
/* global Konva */
import { channelLabel, channelMap, isActuator, placementError, usedModules } from "./layout.js";
import { sortedRails } from "./state.js";

export const CELL = 36; // px por módulo U
const LEFT = 84; // columna de etiquetas de fila
const TOP = 16;
const MODULE_H = 112;
const ROW_H = MODULE_H + 64;
const RAIL_Y = 40; // perfil DIN detrás de los módulos

const COLORS = {
  PROTECTION: { fill: "#f8fafc", stroke: "#94a3b8" },
  RCD: { fill: "#fefce8", stroke: "#ca8a04" },
  SPD: { fill: "#fff7ed", stroke: "#ea580c" },
  ACTUATOR: { fill: "#e0f2fe", stroke: "#0284c7" },
  SYSTEM: { fill: "#dcfce7", stroke: "#16a34a" },
};
const colorOf = (m) => COLORS[m.subtype] ?? COLORS[m.device_type] ?? COLORS.PROTECTION;

function ratingText(m) {
  if (m.device_type !== "PROTECTION") return "";
  const amps = m.rated_current_a != null ? `${Number(m.rated_current_a)}A` : "";
  if (m.subtype === "MCB") return amps ? `C${Number(m.rated_current_a)}` : "MT";
  if (m.subtype === "RCD") return `${amps} 30mA`.trim();
  if (m.subtype === "RCBO") return `C${amps} 30mA`;
  if (m.subtype === "SPD") return "SPD";
  return amps;
}

export function createDinStage(container, store, { onSelect, onMove, onHover }) {
  const stage = new Konva.Stage({ container, width: container.clientWidth, height: 400 });
  const gridLayer = new Konva.Layer({ listening: false });
  const moduleLayer = new Konva.Layer();
  const ghostLayer = new Konva.Layer({ listening: false });
  stage.add(gridLayer, moduleLayer, ghostLayer);

  const rows = () => sortedRails(store.state);
  const contentSize = () => {
    const rails = rows();
    const maxCap = Math.max(18, ...rails.map((r) => r.capacity_modules));
    return { width: LEFT + maxCap * CELL + 24, height: TOP + Math.max(rails.length, 1) * ROW_H };
  };
  const rowY = (index) => TOP + index * ROW_H + 18;

  const fitWidth = () => {
    const { width, height } = contentSize();
    const scale = Math.min(1.25, Math.max(0.4, (container.clientWidth - 4) / width));
    stage.scale({ x: scale, y: scale });
    stage.size({ width: Math.max(container.clientWidth, width * scale), height: height * scale });
    if (store.state.view.scale !== scale) store.apply({ view: { scale } });
  };

  // Carril y posición (snap a 1U) bajo un punto en coordenadas de contenido.
  const slotAt = (x, y, width) => {
    const rails = rows();
    if (!rails.length) return null;
    const index = Math.max(0, Math.min(rails.length - 1, Math.floor((y - TOP) / ROW_H)));
    const position = Math.round((x - LEFT) / CELL - width / 2);
    return { rail: rails[index], index, position };
  };

  // ---- Rejilla y carriles ------------------------------------------------------------------
  const drawGrid = (state) => {
    gridLayer.destroyChildren();
    rows().forEach((rail, index) => {
      const y = rowY(index);
      const used = usedModules(state, rail.id);
      gridLayer.add(
        new Konva.Text({ x: 8, y: y + 30, text: `Fila ${rail.order}`, fontSize: 14, fontStyle: "bold", fill: "#334155" }),
        new Konva.Text({
          x: 8,
          y: y + 50,
          text: `${used}/${rail.capacity_modules}U`,
          fontSize: 12,
          fill: used >= rail.capacity_modules ? "#b91c1c" : "#64748b",
        }),
      );
      const w = rail.capacity_modules * CELL;
      gridLayer.add(new Konva.Rect({ x: LEFT - 6, y: y - 6, width: w + 12, height: MODULE_H + 12, fill: "#e2e8f0", cornerRadius: 4 }));
      gridLayer.add(new Konva.Rect({ x: LEFT - 6, y: y + RAIL_Y, width: w + 12, height: 22, fill: "#cbd5e1", stroke: "#94a3b8" }));
      for (let i = 0; i < rail.capacity_modules; i++) {
        gridLayer.add(
          new Konva.Rect({ x: LEFT + i * CELL + 1, y, width: CELL - 2, height: MODULE_H, stroke: "#cbd5e1", dash: [3, 3] }),
          new Konva.Text({ x: LEFT + i * CELL, y: y + MODULE_H + 8, width: CELL, align: "center", text: String(i + 1), fontSize: 10, fill: "#94a3b8" }),
        );
      }
    });
  };

  // ---- Módulos -----------------------------------------------------------------------------
  const drawModule = (m, x, y, state) => {
    const w = m.width * CELL - 2;
    const c = colorOf(m);
    const selected = state.selection.moduleId === m.id;
    const highlighted = state.highlight.moduleIds.includes(m.id);
    const group = new Konva.Group({ x, y, draggable: true, id: `module-${m.id}` });
    group.add(
      new Konva.Rect({
        name: "body",
        x: 1,
        width: w,
        height: MODULE_H,
        fill: c.fill,
        stroke: selected ? "#0ea5e9" : highlighted ? "#f59e0b" : c.stroke,
        strokeWidth: selected || highlighted ? 3 : 1.5,
        cornerRadius: 3,
        shadowColor: highlighted ? "#f59e0b" : "#000",
        shadowBlur: highlighted ? 12 : 2,
        shadowOpacity: highlighted ? 0.8 : 0.15,
      }),
    );
    group.add(
      new Konva.Text({ x: 1, y: 6, width: w, align: "center", text: m.code, fontSize: 13, fontStyle: "bold", fill: "#0f172a" }),
    );
    if (m.device_type === "PROTECTION") {
      // Maneta y calibre
      group.add(new Konva.Rect({ x: 1 + w / 2 - 6, y: 30, width: 12, height: 26, fill: "#334155", cornerRadius: 2 }));
      group.add(new Konva.Text({ x: 1, y: 64, width: w, align: "center", text: ratingText(m), fontSize: 11, fill: "#334155" }));
      const count = Object.values(state.assignments).filter((a) => a.protection_id === m.id).length;
      if (count) {
        group.add(
          new Konva.Text({ x: 1, y: 92, width: w, align: "center", text: `${count} carga${count > 1 ? "s" : ""}`, fontSize: 10, fill: "#64748b" }),
        );
      }
    } else {
      group.add(
        new Konva.Text({ x: 4, y: 24, width: w - 6, text: m.model_name, fontSize: 10, fill: "#334155", height: 26, ellipsis: true, wrap: "word" }),
      );
    }
    if (isActuator(m)) {
      // Una celda por canal: verde = ocupado, verde claro = reservado (persiana de 2 salidas), gris = libre
      const used = channelMap(state, m);
      const size = 13;
      const perRow = Math.max(1, Math.floor((w - 6) / (size + 2)));
      for (let ch = 1; ch <= m.channels_count; ch++) {
        const col = (ch - 1) % perRow;
        const row = Math.floor((ch - 1) / perRow);
        const use = used[ch];
        const cell = new Konva.Group({ x: 4 + col * (size + 2), y: 56 + row * (size + 2) });
        cell.add(
          new Konva.Rect({
            width: size,
            height: size,
            fill: use ? (use.primary ? "#16a34a" : "#86efac") : "#f1f5f9",
            stroke: "#94a3b8",
            strokeWidth: 0.5,
            cornerRadius: 2,
          }),
          new Konva.Text({ width: size, height: size, align: "center", verticalAlign: "middle", text: channelLabel(ch), fontSize: 8, fill: use ? "#fff" : "#64748b" }),
        );
        group.add(cell);
      }
    }

    const body = group.findOne(".body");
    const original = { x, y };
    group.on("click tap", (e) => {
      e.cancelBubble = true;
      onSelect(m.id);
    });
    group.on("mouseenter", () => {
      container.style.cursor = "grab";
      onHover?.(m.id);
    });
    group.on("mouseleave", () => {
      container.style.cursor = "";
      onHover?.(null);
    });
    group.on("dragstart", () => {
      dragging = true; // no redibujar mientras se arrastra: destruiría el nodo que se está moviendo
      group.moveToTop();
    });
    group.on("dragmove", () => {
      const slot = slotAt(group.x() + (m.width * CELL) / 2, group.y() + MODULE_H / 2, m.width);
      if (!slot) return;
      group.position({ x: LEFT + slot.position * CELL, y: rowY(slot.index) });
      const error = placementError(store.state, slot.rail, m.width, slot.position, m.id);
      body.fill(error ? "#fecaca" : c.fill);
      body.stroke(error ? "#dc2626" : "#0ea5e9");
      group.setAttr("slot", { ...slot, error });
    });
    group.on("dragend", () => {
      dragging = false;
      const slot = group.getAttr("slot");
      const unchanged = !slot || (slot.rail.id === m.rail_id && slot.position === m.position);
      if (!slot || slot.error || unchanged) {
        if (slot?.error) onMove(null, null, null, slot.error);
        group.position(original);
        render(store.state);
        return;
      }
      onMove(m.id, slot.rail.id, slot.position);
    });
    return group;
  };

  const drawModules = (state) => {
    moduleLayer.destroyChildren();
    rows().forEach((rail, index) => {
      for (const m of Object.values(state.modules)) {
        if (m.rail_id === rail.id) moduleLayer.add(drawModule(m, LEFT + m.position * CELL, rowY(index), state));
      }
    });
  };

  let dragging = false;
  const render = (state) => {
    if (dragging) return;
    fitWidth();
    drawGrid(state);
    drawModules(state);
  };

  // ---- Fantasma al arrastrar desde la paleta ------------------------------------------------
  const contentPoint = (domEvent) => {
    stage.setPointersPositions(domEvent);
    return stage.getRelativePointerPosition();
  };
  const slotFromDom = (domEvent, width) => {
    const p = contentPoint(domEvent);
    const slot = p && slotAt(p.x, p.y, width);
    if (!slot) return null;
    return { ...slot, error: placementError(store.state, slot.rail, width, slot.position) };
  };
  const showGhost = (domEvent, width) => {
    const slot = slotFromDom(domEvent, width);
    ghostLayer.destroyChildren();
    if (slot) {
      ghostLayer.add(
        new Konva.Rect({
          x: LEFT + slot.position * CELL + 1,
          y: rowY(slot.index),
          width: width * CELL - 2,
          height: MODULE_H,
          fill: slot.error ? "rgba(220,38,38,0.25)" : "rgba(14,165,233,0.25)",
          stroke: slot.error ? "#dc2626" : "#0ea5e9",
          dash: [6, 4],
        }),
      );
    }
    ghostLayer.batchDraw();
    return slot;
  };
  const hideGhost = () => {
    ghostLayer.destroyChildren();
    ghostLayer.batchDraw();
  };

  stage.on("click tap", (e) => {
    if (e.target === stage || e.target.getLayer() === gridLayer) onSelect(null);
  });
  store.subscribe((state, prev) => {
    if (
      state.rails !== prev.rails ||
      state.modules !== prev.modules ||
      state.assignments !== prev.assignments ||
      state.selection !== prev.selection ||
      state.highlight !== prev.highlight
    ) {
      render(state);
    }
  });
  new ResizeObserver(() => render(store.state)).observe(container.parentElement);

  return { stage, render, slotFromDom, showGhost, hideGhost };
}
