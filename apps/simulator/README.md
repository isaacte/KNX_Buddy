# Simulador (Fase 2) · solo esqueleto

Esta app no tiene modelos ni endpoints todavía. Lo que deja preparado la Fase 1:

- `apps.design.services.mapping.resolve_press(button, press, state)` traduce una pulsación en
  `Command(target_id, function, value, scene_id)`; el simulador no reimplementa reglas de mapeo.
- `/api/v1/sim/` está montado (router vacío en `api.py`).
- El estado del canvas (`static/js/core/store.js`) ya tiene `mode` ("design") y `runtime` ({}).
  Las capas Konva leen `runtime[deviceId]` si trae datos: `{on, level}` pinta la luz encendida y
  `{position}` (0–100) rellena la persiana. Con `mode !== "design"` los dispositivos dejan de ser arrastrables.
- El editor expone `window.knxEditor = {store, actions, canvas}`: el simulador puede montar su
  keypad y su motor sobre el mismo Stage escribiendo en `store.runtime` sin tocar las capas.
- Selectores reutilizables en `store.js`: `actionFor`, `actionTargets`, `affectedIds`, `buttonsOf`.

Diseño completo en `PLAN.md` §8.
