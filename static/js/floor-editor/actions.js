// Órdenes del editor: llaman a la API y aplican la respuesta al store. El panel y el canvas solo usan esto.
import { api } from "../core/api.js";
import { emit } from "../core/bus.js";
import { removeDevice, replaceAction, upsert } from "../core/store.js";

const NO_SELECTION = { deviceId: null, buttonId: null, pressType: null };

export function createActions(store) {
  return {
    async load(floorId) {
      const data = await api.get(`/floors/${floorId}/canvas`);
      return data;
    },

    select(deviceId, buttonId = null) {
      store.apply({ selection: deviceId ? { deviceId, buttonId, pressType: null } : NO_SELECTION });
    },

    setHighlight(sourceId, deviceIds) {
      const current = store.state.highlight;
      const same =
        current.sourceId === sourceId &&
        current.deviceIds.length === deviceIds.length &&
        current.deviceIds.every((id, i) => id === deviceIds[i]);
      if (!same) store.apply({ highlight: { sourceId, deviceIds: [...deviceIds] } });
    },

    async placeDevice(catalogDeviceId, x, y, roomId = null) {
      const floorId = store.state.floor.id;
      const { device, buttons } = await api.post(`/floors/${floorId}/devices`, {
        catalog_device_id: catalogDeviceId,
        x: Math.round(x * 10) / 10,
        y: Math.round(y * 10) / 10,
        room_id: roomId,
      });
      store.apply(upsert("devices", device));
      if (buttons.length) store.apply(upsert("buttons", ...buttons));
      this.select(device.id);
      return device;
    },

    async moveDevice(deviceId, x, y) {
      const before = store.state.devices[deviceId];
      try {
        const device = await api.patch(`/devices/${deviceId}`, { x: Math.round(x * 10) / 10, y: Math.round(y * 10) / 10 });
        store.apply(upsert("devices", device));
      } catch (error) {
        store.apply(upsert("devices", { ...before })); // fuerza redibujo en la posición anterior
        emit("error", error.message);
      }
    },

    async updateDevice(deviceId, patch) {
      const device = await api.patch(`/devices/${deviceId}`, patch);
      store.apply(upsert("devices", device));
      return device;
    },

    async deleteDevice(deviceId) {
      await api.del(`/devices/${deviceId}`);
      store.apply(removeDevice(deviceId));
    },

    async saveButtonLabel(buttonId, label) {
      const button = await api.patch(`/buttons/${buttonId}`, { label });
      store.apply(upsert("buttons", button));
    },

    async saveAction(buttonId, pressType, draft) {
      const body = {
        action_type: draft.action_type,
        target_ids: draft.action_type === "SCENE" ? [] : draft.target_ids,
        scene_id: draft.action_type === "SCENE" ? draft.scene_id : null,
      };
      const action = await api.put(`/buttons/${buttonId}/actions/${pressType}`, body);
      store.apply(replaceAction(buttonId, pressType, action));
      return action;
    },

    async clearAction(buttonId, pressType) {
      await api.del(`/buttons/${buttonId}/actions/${pressType}`);
      store.apply(replaceAction(buttonId, pressType, null));
    },

    async saveScene(scene) {
      const body = { name: scene.name, number: scene.number || null, targets: scene.targets };
      const projectId = store.state.floor.project_id;
      const saved = scene.id ? await api.put(`/scenes/${scene.id}`, body) : await api.post(`/projects/${projectId}/scenes`, body);
      store.apply(upsert("scenes", saved));
      return saved;
    },

    async deleteScene(sceneId) {
      await api.del(`/scenes/${sceneId}`);
      store.apply((state) => {
        const scenes = { ...state.scenes };
        delete scenes[sceneId];
        // Las acciones SCENE de esa escena se borran en cascada en el servidor.
        const actions = Object.fromEntries(Object.entries(state.actions).filter(([, a]) => a.scene_id !== sceneId));
        return { scenes, actions };
      });
    },
  };
}
