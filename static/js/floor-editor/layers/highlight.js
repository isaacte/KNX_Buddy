// Capa 5: halos sobre las cargas afectadas y líneas discontinuas desde el pulsador de origen.
// Solo lee `state.highlight`; quién lo rellena (hover de tecla, de pulsador, de escena) es cosa del panel.
/* global Konva */

export function createHighlightLayer(store) {
  const layer = new Konva.Layer({ listening: false });
  let pulse;

  const render = (state) => {
    pulse?.stop();
    layer.destroyChildren();
    const { sourceId, deviceIds } = state.highlight;
    const floorId = state.floor?.id;
    const s = 1 / (state.view.scale || 1);
    const source = state.devices[sourceId];
    const targets = deviceIds.map((id) => state.devices[id]).filter((d) => d && d.floor_id === floorId);
    const halos = [];

    for (const target of targets) {
      if (source && source.floor_id === floorId && source.id !== target.id) {
        layer.add(
          new Konva.Line({
            points: [source.x, source.y, target.x, target.y],
            stroke: "#f59e0b",
            strokeWidth: 2 * s,
            dash: [8 * s, 6 * s],
            opacity: 0.9,
          }),
        );
      }
    }
    for (const target of targets) {
      const halo = new Konva.Circle({
        x: target.x,
        y: target.y,
        radius: 24 * s,
        fill: "rgba(250, 204, 21, 0.35)",
        stroke: "#f59e0b",
        strokeWidth: 2 * s,
        shadowColor: "#f59e0b",
        shadowBlur: 12 * s,
      });
      layer.add(halo);
      halos.push(halo);
    }
    layer.batchDraw();

    if (halos.length) {
      pulse = new Konva.Animation((frame) => {
        const k = 1 + 0.12 * Math.sin(frame.time / 180);
        for (const halo of halos) halo.scale({ x: k, y: k });
      }, layer);
      pulse.start();
    }
  };

  store.subscribe((state, previous) => {
    if (
      state.highlight !== previous.highlight ||
      state.devices !== previous.devices ||
      state.view.scale !== previous.view.scale ||
      state.floor !== previous.floor
    ) {
      render(state);
    }
  });
  render(store.state);
  return layer;
}
