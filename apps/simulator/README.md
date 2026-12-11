# Simulador (Fase 2) · solo esqueleto

Esta app no tiene modelos ni endpoints todavía. Lo que deja preparado la Fase 1:

- `apps.design.services.mapping.resolve_press(button, press, state)` traduce una pulsación en
  `Command(target_id, function, value, scene_id)`; el simulador no reimplementa reglas de mapeo.
- `/api/v1/sim/` está montado (router vacío en `api.py`).
- El estado del canvas (`static/js/core/store.js`, M3) tendrá `mode` y `runtime` desde el principio.

Diseño completo en `PLAN.md` §8.
