// Stage Konva del plano: zoom con la rueda centrado en el cursor, pan arrastrando el fondo y "ajustar".
// Todas las capas trabajan en píxeles de la imagen original; el zoom/pan es la transformación del Stage.
/* global Konva */

const MIN_SCALE = 0.05;
const MAX_SCALE = 8;
const ZOOM_STEP = 1.12;
export const DEFAULT_SIZE = { width: 2000, height: 1400 }; // plano sin imagen

export function createStage(container, store) {
  const stage = new Konva.Stage({
    container,
    width: container.clientWidth,
    height: container.clientHeight,
    draggable: true, // pan; los dispositivos arrastrables tienen prioridad sobre el Stage
  });

  const setScale = (scale) => {
    stage.scale({ x: scale, y: scale });
    store.apply({ view: { scale } });
  };

  const planSize = () => {
    const floor = store.state.floor;
    return {
      width: floor?.image_width || DEFAULT_SIZE.width,
      height: floor?.image_height || DEFAULT_SIZE.height,
    };
  };

  const fit = () => {
    const { width, height } = planSize();
    const margin = 24;
    const scale = Math.min((stage.width() - margin * 2) / width, (stage.height() - margin * 2) / height);
    const clamped = Math.max(MIN_SCALE, Math.min(MAX_SCALE, scale));
    stage.position({ x: (stage.width() - width * clamped) / 2, y: (stage.height() - height * clamped) / 2 });
    setScale(clamped);
  };

  const zoomAt = (point, factor) => {
    const old = stage.scaleX();
    const scale = Math.max(MIN_SCALE, Math.min(MAX_SCALE, old * factor));
    const world = { x: (point.x - stage.x()) / old, y: (point.y - stage.y()) / old };
    stage.position({ x: point.x - world.x * scale, y: point.y - world.y * scale });
    setScale(scale);
  };

  stage.on("wheel", (event) => {
    event.evt.preventDefault();
    const pointer = stage.getPointerPosition();
    if (!pointer) return;
    zoomAt(pointer, event.evt.deltaY > 0 ? 1 / ZOOM_STEP : ZOOM_STEP);
  });

  stage.on("dragstart", (event) => {
    if (event.target === stage) container.style.cursor = "grabbing";
  });
  stage.on("dragend", (event) => {
    if (event.target === stage) container.style.cursor = "";
  });

  new ResizeObserver(() => {
    stage.size({ width: container.clientWidth, height: container.clientHeight });
  }).observe(container);

  const center = () => ({ x: stage.width() / 2, y: stage.height() / 2 });

  return {
    stage,
    fit,
    zoomIn: () => zoomAt(center(), ZOOM_STEP * ZOOM_STEP),
    zoomOut: () => zoomAt(center(), 1 / (ZOOM_STEP * ZOOM_STEP)),
    // Coordenadas de imagen a partir de un evento DOM (soltar desde la paleta).
    worldFromDomEvent(domEvent) {
      stage.setPointersPositions(domEvent);
      return stage.getRelativePointerPosition();
    },
    planSize,
  };
}
