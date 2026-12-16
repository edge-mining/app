import { defineStore } from "pinia";
import { ref } from "vue";
import type { MinerAction, MinerActionHook, MinerActionHookInput } from "../models/minerHook";
import { MinerHookService } from "../services/minerHookService";

export const useMinerHookStore = defineStore("minerHook", () => {
  const service = new MinerHookService();

  // State: the hooks of every miner
  const hooks = ref<MinerActionHook[]>([]);

  function hooksOf(minerId: string): MinerActionHook[] {
    return hooks.value.filter((h) => h.miner_id === minerId);
  }

  // Actions
  function loadHooks() {
    return service.getAllHooks().then((response) => {
      hooks.value = response;
    });
  }

  function loadMinerHooks(minerId: string) {
    return service.getMinerHooks(minerId).then((response) => {
      hooks.value = [...hooks.value.filter((h) => h.miner_id !== minerId), ...response];
      return response;
    });
  }

  function addHook(minerId: string, hook: MinerActionHookInput) {
    return service.addHook(minerId, hook).then((created) => {
      hooks.value = [...hooks.value, created];
      return created;
    });
  }

  function updateHook(hookId: string, hook: MinerActionHookInput) {
    return service.updateHook(hookId, hook).then((updated) => {
      hooks.value = hooks.value.map((h) => (h.id === hookId ? updated : h));
      return updated;
    });
  }

  function deleteHook(hookId: string) {
    return service.deleteHook(hookId).then((deleted) => {
      hooks.value = hooks.value.filter((h) => h.id !== hookId);
      return deleted;
    });
  }

  function dryRun(hookId: string, action?: MinerAction) {
    return service.dryRun(hookId, action);
  }

  return {
    // STATE
    hooks,
    // GETTERS
    hooksOf,
    // ACTIONS
    loadHooks,
    loadMinerHooks,
    addHook,
    updateHook,
    deleteHook,
    dryRun,
  };
});
