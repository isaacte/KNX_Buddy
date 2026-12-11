// Iconos de dispositivo en coordenadas de pantalla (el grupo contenedor anula el zoom).
/* global Konva */

const COLORS = {
  light: "#d97706",
  blind: "#0369a1",
  switch: "#334155",
};

function lightIcon(device, runtime) {
  const group = new Konva.Group();
  const on = Boolean(runtime?.on);
  const level = runtime?.level ?? (on ? 100 : 0);
  const fill = on ? `rgba(250, 204, 21, ${0.35 + 0.65 * (level / 100)})` : "#ffffff";
  if (device.subtype === "DIMMABLE") {
    group.add(new Konva.Circle({ radius: 14, stroke: COLORS.light, strokeWidth: 1, dash: [3, 2] }));
  }
  group.add(new Konva.Circle({ radius: 11, fill, stroke: COLORS.light, strokeWidth: 2 }));
  const d = 7.5;
  group.add(new Konva.Line({ points: [-d, -d, d, d], stroke: COLORS.light, strokeWidth: 1.5 }));
  group.add(new Konva.Line({ points: [-d, d, d, -d], stroke: COLORS.light, strokeWidth: 1.5 }));
  return group;
}

function blindIcon(device, runtime) {
  const group = new Konva.Group();
  group.add(new Konva.Rect({ x: -11, y: -11, width: 22, height: 22, fill: "#ffffff", stroke: COLORS.blind, strokeWidth: 2 }));
  const position = runtime?.position; // 0 = abierta, 100 = cerrada (Fase 2)
  if (typeof position === "number" && position > 0) {
    group.add(new Konva.Rect({ x: -10, y: -10, width: 20, height: (20 * position) / 100, fill: "rgba(3,105,161,0.35)" }));
  }
  group.add(new Konva.Line({ points: [-5, -2, 0, -7, 5, -2], closed: true, fill: COLORS.blind }));
  group.add(new Konva.Line({ points: [-5, 2, 0, 7, 5, 2], closed: true, fill: COLORS.blind }));
  return group;
}

function switchIcon(device) {
  const group = new Konva.Group();
  const keys = Math.max(1, device.buttons_count || 1);
  const rows = Math.ceil(keys / 2);
  const cols = keys === 1 ? 1 : 2;
  const size = 26;
  group.add(
    new Konva.Rect({ x: -size / 2, y: -size / 2, width: size, height: size, cornerRadius: 4, fill: "#ffffff", stroke: COLORS.switch, strokeWidth: 2 }),
  );
  const pad = 4;
  const gap = 2;
  const w = (size - pad * 2 - gap * (cols - 1)) / cols;
  const h = (size - pad * 2 - gap * (rows - 1)) / rows;
  for (let i = 0; i < keys; i++) {
    const col = cols === 1 ? 0 : i % 2;
    const row = cols === 1 ? 0 : Math.floor(i / 2);
    group.add(
      new Konva.Rect({
        x: -size / 2 + pad + col * (w + gap),
        y: -size / 2 + pad + row * (h + gap),
        width: w,
        height: h,
        cornerRadius: 1,
        fill: "#cbd5e1",
      }),
    );
  }
  return group;
}

export function iconFor(device, runtime) {
  if (device.device_type === "LOAD_LIGHT") return lightIcon(device, runtime);
  if (device.device_type === "LOAD_BLIND") return blindIcon(device, runtime);
  return switchIcon(device);
}
