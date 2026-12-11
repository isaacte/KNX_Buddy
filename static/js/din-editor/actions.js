// Órdenes del diseñador de cuadro: llaman a la API y aplican la respuesta al store.
import { api } from "../core/api.js";
import { emit } from "../core/bus.js";
import { remove, upsert } from "../core/store.js";
import { fromLayout } from "./state.js";

export function createActions(store) {
  const fail = (error) => {
    emit("error", error.message);
    throw error;
  };
  const setAssignment = (a) => (state) => ({ assignments: { ...state.assignments, [a.load_id]: a } });

  return {
    async load(panelId) {
      store.apply(fromLayout(await api.get(`/panels/${panelId}/layout`)));
    },
    // Recarga completa tras operaciones que afectan a varias colecciones en cascada.
    reload() {
      return this.load(store.state.panel.id);
    },

    select(moduleId) {
      store.apply({ selection: { moduleId: moduleId ?? null } });
    },
    highlight(moduleIds, kind = "target") {
      const current = store.state.highlight;
      if (current.kind === kind && current.moduleIds.join() === moduleIds.join()) return;
      store.apply({ highlight: { moduleIds, kind } });
    },

    // ---- Carriles ---------------------------------------------------------------------------
    async addRail(capacity) {
      const rail = await api.post(`/panels/${store.state.panel.id}/rails`, { capacity_modules: capacity }).catch(fail);
      store.apply(upsert("rails", rail));
    },
    async resizeRail(railId, capacity) {
      try {
        store.apply(upsert("rails", await api.patch(`/rails/${railId}`, { capacity_modules: capacity })));
      } catch (error) {
        store.apply(upsert("rails", { ...store.state.rails[railId] })); // devuelve el selector a su valor
        fail(error);
      }
    },
    async deleteRail(railId) {
      await api.del(`/rails/${railId}`).catch(fail);
      await this.reload(); // renumera filas y quita módulos y asignaciones en cascada
    },

    // ---- Módulos ----------------------------------------------------------------------------
    async placeModule(railId, catalogDeviceId, position = null) {
      const module = await api
        .post(`/rails/${railId}/modules`, { catalog_device_id: catalogDeviceId, position })
        .catch(fail);
      store.apply(upsert("modules", module));
      this.select(module.id);
      return module;
    },
    async moveModule(moduleId, railId, position) {
      const before = store.state.modules[moduleId];
      try {
        store.apply(upsert("modules", await api.patch(`/modules/${moduleId}`, { rail_id: railId, position })));
      } catch (error) {
        store.apply(upsert("modules", { ...before })); // redibuja en la posición anterior
        fail(error);
      }
    },
    async updateModule(moduleId, patch) {
      const module = await api.patch(`/modules/${moduleId}`, patch).catch(fail);
      store.apply(upsert("modules", module));
      return module;
    },
    async deleteModule(moduleId) {
      await api.del(`/modules/${moduleId}`).catch(fail);
      store.apply((state) => {
        const assignments = {};
        for (const a of Object.values(state.assignments)) {
          if (a.actuator_id === moduleId) continue;
          assignments[a.load_id] = a.protection_id === moduleId ? { ...a, protection_id: null } : a;
        }
        const modules = { ...state.modules };
        delete modules[moduleId];
        for (const m of Object.values(modules)) if (m.upstream_id === moduleId) modules[m.id] = { ...m, upstream_id: null };
        return { modules, assignments, selection: { moduleId: null } };
      });
    },

    // ---- Asignaciones -----------------------------------------------------------------------
    async assign(loadId, actuatorId, channel = null, protectionId = null) {
      const a = await api
        .put(`/loads/${loadId}/assignment`, { actuator_id: actuatorId, channel, protection_id: protectionId })
        .catch(fail);
      store.apply(setAssignment(a));
      return a;
    },
    async setProtection(loadId, protectionId) {
      const a = await api.put(`/loads/${loadId}/protection`, { protection_id: protectionId }).catch(fail);
      store.apply(setAssignment(a));
    },
    async unassign(loadId) {
      await api.del(`/loads/${loadId}/assignment`).catch(fail);
      store.apply(remove("assignments", loadId));
    },

    // ---- Cuadros ----------------------------------------------------------------------------
    async createPanel(name) {
      return api.post(`/projects/${store.state.panel.project_id}/panels`, { name }).catch(fail);
    },
    async renamePanel(name) {
      const panel = await api.patch(`/panels/${store.state.panel.id}`, { name }).catch(fail);
      store.apply((state) => ({ panel, panels: state.panels.map((p) => (p.id === panel.id ? panel : p)) }));
    },
  };
}
