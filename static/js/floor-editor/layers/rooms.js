// Capa 2: polígonos opcionales de estancias (Room.polygon), solo informativos.
/* global Konva */

export function createRoomsLayer(store) {
  const layer = new Konva.Layer({ listening: false });

  const render = (state) => {
    layer.destroyChildren();
    for (const room of Object.values(state.rooms)) {
      if (room.floor_id !== state.floor?.id || !Array.isArray(room.polygon) || room.polygon.length < 3) continue;
      layer.add(
        new Konva.Line({
          points: room.polygon.flat(),
          closed: true,
          fill: "rgba(14,165,233,0.05)",
          stroke: "rgba(14,165,233,0.4)",
          strokeWidth: 1,
          strokeScaleEnabled: false,
        }),
      );
    }
    layer.batchDraw();
  };

  store.subscribe((state, previous) => {
    if (state.rooms !== previous.rooms || state.floor !== previous.floor) render(state);
  });
  render(store.state);
  return layer;
}
