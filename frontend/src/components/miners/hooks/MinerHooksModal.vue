<script setup lang="ts">
/**
 * The automations of a miner: the hooks run before or after its actions,
 * with their last outcome, a dry run, and the editor.
 */
import { computed, ref, watch } from "vue";
import {
  PhCheckCircle,
  PhFlask,
  PhMinusCircle,
  PhPencil,
  PhPlus,
  PhRobot,
  PhTrash,
  PhWarningCircle,
  PhX,
  PhXCircle,
} from "@phosphor-icons/vue";
import type { Miner } from "../../../core/models/miner";
import {
  actionLabel,
  describeStep,
  describeTrigger,
  type HookExecutionReport,
  type HookRun,
  type HookStepOutcome,
  type MinerActionHook,
  type MinerActionHookInput,
} from "../../../core/models/minerHook";
import { useAppStore } from "../../../core/stores/appStore";
import { useMinerHookStore } from "../../../core/stores/minerHookStore";
import { useNotifierStore } from "../../../core/stores/notifierStore";
import { useOptimizationUnitStore } from "../../../core/stores/optimizationUnitStore";
import { usePolicyStore } from "../../../core/stores/policyStore";
import { apiErrorMessage } from "../../../core/utils/index";
import ConfirmDialog from "../../ConfirmDialog.vue";
import EdgeToggle from "../../EdgeToggle.vue";
import MinerHookEditor from "./MinerHookEditor.vue";

const props = defineProps<{
  open: boolean;
  miner: Miner | null;
}>();

const emit = defineEmits<{ close: [] }>();

const appStore = useAppStore();
const hookStore = useMinerHookStore();
const notifierStore = useNotifierStore();
const optimizationUnitStore = useOptimizationUnitStore();
const policyStore = usePolicyStore();

const editing = ref(false);
const editingHook = ref<MinerActionHook | null>(null);
const saving = ref(false);
const saveError = ref<string | null>(null);
const deletingHook = ref<MinerActionHook | null>(null);
const dryRuns = ref<Record<string, HookExecutionReport>>({});
const dryRunning = ref<string | null>(null);

const hooks = computed(() => (props.miner?.id ? hookStore.hooksOf(props.miner.id) : []));

watch(
  () => props.open,
  (open) => {
    if (!open || !props.miner?.id) return;
    editing.value = false;
    dryRuns.value = {};
    hookStore.loadMinerHooks(props.miner.id).catch((error) =>
      appStore.showErrorToast(`Failed to load the automations: ${apiErrorMessage(error, "unexpected error")}`, error)
    );
    // Lists used by the editor
    notifierStore.loadNotifiers();
    optimizationUnitStore.loadOptimizationUnits();
    policyStore.loadPolicies();
  }
);

function notifierName(id: string): string | undefined {
  return notifierStore.notifiers.find((n) => n.id === id)?.name;
}

function stepsSummary(hook: MinerActionHook): string {
  return hook.steps.map((s) => describeStep(s, notifierName)).join(", then ");
}

function openEditor(hook: MinerActionHook | null) {
  editingHook.value = hook;
  saveError.value = null;
  editing.value = true;
}

function handleSave(input: MinerActionHookInput) {
  if (!props.miner?.id) return;
  saving.value = true;
  saveError.value = null;
  const request = editingHook.value
    ? hookStore.updateHook(editingHook.value.id, input)
    : hookStore.addHook(props.miner.id, input);
  request
    .then(() => {
      editing.value = false;
      appStore.showSuccessToast(`Automation '${input.name}' saved`);
    })
    .catch((error) => {
      saveError.value = apiErrorMessage(error, "The automation could not be saved: check its fields.");
    })
    .finally(() => {
      saving.value = false;
    });
}

function toggleEnabled(hook: MinerActionHook, enabled: boolean) {
  const { name, trigger, steps } = hook;
  hookStore.updateHook(hook.id, { name, trigger, steps, enabled }).catch((error) =>
    appStore.showErrorToast(`Failed to update '${hook.name}': ${apiErrorMessage(error, "unexpected error")}`, error)
  );
}

function confirmDelete() {
  const hook = deletingHook.value;
  deletingHook.value = null;
  if (!hook) return;
  hookStore.deleteHook(hook.id).catch((error) =>
    appStore.showErrorToast(`Failed to delete '${hook.name}': ${apiErrorMessage(error, "unexpected error")}`, error)
  );
}

function runDry(hook: MinerActionHook) {
  dryRunning.value = hook.id;
  hookStore
    .dryRun(hook.id)
    .then((report) => {
      dryRuns.value = { ...dryRuns.value, [hook.id]: report };
    })
    .catch((error) =>
      appStore.showErrorToast(`Dry run of '${hook.name}' failed: ${apiErrorMessage(error, "unexpected error")}`, error)
    )
    .finally(() => {
      dryRunning.value = null;
    });
}

function runResult(report: HookExecutionReport): { label: string; class: string } {
  if (report.cancelled) return { label: "Cancelled", class: "badge-ghost" };
  if (report.aborted) return { label: "Aborted the action", class: "badge-error" };
  if (!report.success) return { label: "Failed", class: "badge-warning" };
  return { label: "Done", class: "badge-success" };
}

function runContext(run: HookRun): string {
  const when = new Date(run.ran_at).toLocaleString();
  const origin = run.origin_type === "manual" ? "manual" : "automatic";
  return `${when}, ${actionLabel(run.action).toLowerCase()} (${origin})`;
}

function outcomeIcon(outcome: HookStepOutcome) {
  if (outcome.status === "done") return { icon: PhCheckCircle, class: "text-success" };
  if (outcome.status === "skipped") return { icon: PhMinusCircle, class: "text-base-content/50" };
  return { icon: PhXCircle, class: "text-error" };
}

function handleClose() {
  editing.value = false;
  emit("close");
}
</script>

<template>
  <Teleport to="body"><dialog class="modal" :class="{ 'modal-open': open }">
    <div class="modal-box max-w-3xl bg-base-200 border border-base-300/70">
      <!-- Header -->
      <div class="flex items-center justify-between mb-6">
        <div class="flex items-center gap-3">
          <div class="h-10 w-10 rounded-xl bg-base-200/60 flex items-center justify-center">
            <PhRobot :size="22" class="text-primary" />
          </div>
          <div>
            <h3 class="text-xl font-bold">
              {{ editing ? (editingHook ? "Edit Automation" : "Add Automation") : "Automations" }}
            </h3>
            <p class="text-xs text-base-content/50">{{ miner?.name }}</p>
          </div>
        </div>
        <button class="btn btn-ghost btn-sm btn-square" @click="handleClose">
          <PhX :size="20" />
        </button>
      </div>

      <!-- Editor -->
      <MinerHookEditor v-if="editing && miner" :miner="miner" :hook="editingHook"
        :notifiers="notifierStore.notifiers" :optimization-units="optimizationUnitStore.optimizationUnits"
        :policies="policyStore.policies" :saving="saving" :error="saveError" @save="handleSave"
        @cancel="editing = false" />

      <!-- List -->
      <div v-else class="space-y-3">
        <p class="text-sm text-base-content/60">
          Steps run before or after the actions on this miner, such as turning an external fan on before it starts.
        </p>

        <div v-for="hook in hooks" :key="hook.id" class="rounded-lg border border-base-300/60 bg-base-100 p-3 space-y-2"
          :class="{ 'opacity-60': !hook.enabled }">
          <div class="flex items-start gap-3">
            <EdgeToggle size="sm" :model-value="hook.enabled" :title="hook.enabled ? 'Disable' : 'Enable'"
              @update:model-value="toggleEnabled(hook, $event)" />
            <div class="min-w-0 flex-1">
              <div class="font-medium">{{ hook.name }}</div>
              <div class="text-xs text-base-content/60">{{ describeTrigger(hook.trigger) }}:</div>
              <div class="text-xs text-base-content/80">{{ stepsSummary(hook) }}</div>
            </div>
            <div class="flex items-center gap-1 flex-shrink-0">
              <button class="btn btn-ghost btn-sm btn-square" :disabled="dryRunning === hook.id"
                title="Dry run: check without commanding the devices" @click="runDry(hook)">
                <span v-if="dryRunning === hook.id" class="loading loading-spinner loading-xs"></span>
                <PhFlask v-else :size="18" class="text-info" />
              </button>
              <button class="btn btn-ghost btn-sm btn-square hover:bg-primary/20" title="Edit"
                @click="openEditor(hook)">
                <PhPencil :size="18" class="text-primary" />
              </button>
              <button class="btn btn-ghost btn-sm btn-square hover:bg-error/20" title="Delete"
                @click="deletingHook = hook">
                <PhTrash :size="18" class="text-error" />
              </button>
            </div>
          </div>

          <!-- Last run -->
          <details v-if="hook.last_run" class="text-xs">
            <summary class="cursor-pointer flex items-center gap-2 text-base-content/60">
              <PhWarningCircle v-if="!hook.last_run.report.success" :size="14" class="text-warning" />
              <span>Last run {{ runContext(hook.last_run) }}</span>
              <span class="badge badge-xs" :class="runResult(hook.last_run.report).class">
                {{ runResult(hook.last_run.report).label }}
              </span>
            </summary>
            <ul class="mt-2 space-y-1 pl-1">
              <li v-for="o in hook.last_run.report.outcomes" :key="o.index" class="flex items-start gap-2">
                <component :is="outcomeIcon(o).icon" :size="14" class="mt-0.5 flex-shrink-0"
                  :class="outcomeIcon(o).class" />
                <span>Step {{ o.index }}: {{ o.message || o.status }}</span>
              </li>
              <li v-if="hook.last_run.report.abort_reason" class="text-error">
                {{ hook.last_run.report.abort_reason }}
              </li>
            </ul>
          </details>
          <div v-else class="text-xs text-base-content/40">Not run yet</div>

          <!-- Dry run -->
          <div v-if="dryRuns[hook.id]" class="rounded-md bg-base-200/60 p-2 text-xs space-y-1">
            <div class="font-medium text-base-content/70">Dry run</div>
            <div v-for="o in dryRuns[hook.id].outcomes" :key="o.index" class="flex items-start gap-2">
              <component :is="outcomeIcon(o).icon" :size="14" class="mt-0.5 flex-shrink-0"
                :class="outcomeIcon(o).class" />
              <span>Step {{ o.index }}: {{ o.message || o.status }}</span>
            </div>
          </div>
        </div>

        <div v-if="hooks.length === 0" class="text-center text-sm text-base-content/50 py-6">
          No automations on this miner yet.
        </div>

        <div class="flex justify-end pt-4 border-t border-base-300/40">
          <button class="btn btn-primary" @click="openEditor(null)">
            <PhPlus :size="18" /> Add Automation
          </button>
        </div>
      </div>
    </div>
    <form method="dialog" class="modal-backdrop bg-black/60" @click="handleClose">
      <button>close</button>
    </form>
  </dialog></Teleport>

  <ConfirmDialog :open="!!deletingHook" title="Delete Automation"
    :message="`Are you sure you want to delete '${deletingHook?.name}'?`" confirm-text="Delete" variant="danger"
    @confirm="confirmDelete" @cancel="deletingHook = null" />
</template>
