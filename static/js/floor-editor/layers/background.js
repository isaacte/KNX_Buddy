// Capa 1: imagen del plano, bloqueada (listening: false). Sin imagen, una cuadrícula de referencia.
/* global Konva */
import { DEFAULT_SIZE } from "../stage.js";

export function createBackgroundLayer(store, onLoaded) {
  const layer = new Konva.Layer({ listening: false });
  let currentUrl;

  const drawGrid = (width, height) => {
    layer.add(new Konva.Rect({ width, height, fill: "#ffffff", stroke: "#cbd5e1" }));
    for (let x = 100; x < width; x += 100) {
      layer.add(new Konva.Line({ points: [x, 0, x, height], stroke: "#f1f5f9" }));
    }
    for (let y = 100; y < height; y += 100) {
      layer.add(new Konva.Line({ points: [0, y, width, y], stroke: "#f1f5f9" }));
    }
    layer.add(
      new Konva.Text({
        x: 0,
        y: height / 2 - 20,
        width,
        align: "center",
        text: "Esta planta no tiene plano. Súbelo desde «Cambiar plano».",
        fontSize: 28,
        fill: "#94a3b8",
      }),
    );
  };

  const render = (state) => {
    const url = state.floor?.image_url ?? null;
    if (url === currentUrl) return;
    currentUrl = url;
    layer.destroyChildren();
    if (!url) {
      drawGrid(DEFAULT_SIZE.width, DEFAULT_SIZE.height);
      layer.batchDraw();
      onLoaded?.();
      return;
    }
    const image = new window.Image();
    image.onload = () => {
      const width = state.floor.image_width || image.naturalWidth;
      const height = state.floor.image_height || image.naturalHeight;
      layer.add(new Konva.Rect({ width, height, fill: "#ffffff" }));
      layer.add(new Konva.Image({ image, width, height }));
      layer.batchDraw();
      onLoaded?.();
    };
    image.src = url;
  };

  store.subscribe((state, previous) => {
    if (state.floor !== previous.floor) render(state);
  });
  render(store.state);
  return layer;
}
