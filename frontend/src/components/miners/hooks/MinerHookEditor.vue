<script setup lang="ts">
/**
 * Editor of a hook: trigger and ordered steps. Emits the definition to save.
 */
import { computed, ref, watch } from "vue";
import { PhFloppyDisk, PhPlus, PhWarning } from "@phosphor-icons/vue";
import type { Miner } from "../../../core/models/miner";
import type { Notifier } from "../../../core/models/notifier";
import type { OptimizationUnit } from "../../../core/models/optimizationUnit";
import type { OptimizationPolicy } from "../../../core/models/policy";
import {
  ACTION_OPTIONS,
  MAX_BEFORE_ACTION_SECONDS,
  ORIGIN_OPTIONS,
  STEP_TYPE_OPTIONS,
  cleanStep,
  formatSeconds,
  newStep,
  requiredFeature,
  stepMaxSeconds,
  type HookStep,
  type HookStepType,
  type HookTrigger,
  type MinerAction,
  type MinerActionHook,
  type MinerActionHookInput,
} from "../../../core/models/minerHook";
import EdgeToggle from "../../EdgeToggle.vue";
import HookStepEditor from "./HookStepEditor.vue";

const props = defineProps<{
  miner: Miner;
  hook?: MinerActionHook | null;
  notifiers: Notifier[];
  optimizationUnits: OptimizationUnit[];
  policies: OptimizationPolicy[];
  saving?: boolean;
  /** Error returned by the backend on the last save. */
  error?: string | null;
}>();

const emit = defineEmits<{
  save: [MinerActionHookInput];
  cancel: [];
}>();

function emptyTrigger(): HookTrigger {
  return { actions: ["start"], phase: "before", origin: "any", optimization_unit_id: null, policy_id: null };
}

const name = ref("");
const enabled = ref(true);
const trigger = ref<HookTrigger>(emptyTrigger());
const steps = ref<HookStep[]>([]);
const newStepType = ref<HookStepType>("feature_command");

watch(
  () => props.hook,
  (hook) => {
    name.value = hook?.name ?? "";
    enabled.value = hook?.enabled ?? true;
    trigger.value = hook ? { ...hook.trigger, actions: [...hook.trigger.actions] } : emptyTrigger();
    steps.value = hook ? hook.steps.map((s) => ({ ...s })) : [newStep("feature_command")];
  },
  { immediate: true }
);

// Only steps run before the action can abort it
watch(
  () => trigger.value.phase,
  (phase) => {
    if (phase === "after") {
      steps.value = steps.value.map((s) => (s.on_failure === "abort_action" ? { ...s, on_failure: "continue" } : s));
    }
  }
);

// A unit or a policy only restricts automatic actions
watch(
  () => trigger.value.origin,
  (origin) => {
    if (origin !== "automatic") {
      trigger.value.optimization_unit_id = null;
      trigger.value.policy_id = null;
    }
  }
);

const minerUnits = computed(() =>
  props.optimizationUnits.filter((u) => props.miner.id && u.target_miner_ids.includes(props.miner.id))
);

function toggleAction(action: MinerAction) {
  const actions = trigger.value.actions;
  trigger.value.actions = actions.includes(action) ? actions.filter((a) => a !== action) : [...actions, action];
}

function addStep() {
  steps.value = [...steps.value, newStep(newStepType.value)];
}

function moveStep(index: number, offset: number) {
  const list = [...steps.value];
  const [step] = list.splice(index, 1);
  list.splice(index + offset, 0, step);
  steps.value = list;
}

function removeStep(index: number) {
  steps.value = steps.value.filter((_, i) => i !== index);
}

function updateStep(index: number, step: HookStep) {
  steps.value = steps.value.map((s, i) => (i === index ? step : s));
}

function hasFeature(featureType: string): boolean {
  return !!props.miner.features?.some((f) => f.feature_type === featureType && f.enabled);
}

function missingFeature(step: HookStep): string | null {
  const feature = requiredFeature(step);
  if (!feature || hasFeature(feature)) return null;
  return `This miner has no ${feature.replace(/_/g, " ")} feature: the step will fail.`;
}

const maxSeconds = computed(() => steps.value.reduce((total, s) => total + stepMaxSeconds(s), 0));
const overLimit = computed(() => trigger.value.phase === "before" && maxSeconds.value > MAX_BEFORE_ACTION_SECONDS);

const isValid = computed(
  () => name.value.trim() !== "" && trigger.value.actions.length > 0 && steps.value.length > 0 && !overLimit.value
);

function handleSave() {
  if (!isValid.value) return;
  emit("save", {
    name: name.value.trim(),
    enabled: enabled.value,
    trigger: {
      ...trigger.value,
      optimization_unit_id: trigger.value.optimization_unit_id || null,
      policy_id: trigger.value.policy_id || null,
    },
    steps: steps.value.map(cleanStep),
  });
}
</script>

<template>
  <form class="space-y-5" @submit.prevent="handleSave">
    <!-- Name and enabled -->
    <div class="flex items-end gap-4">
      <label class="form-control flex-1">
        <span class="label-text font-medium mb-1">Name *</span>
        <input v-model="name" type="text" class="input input-bordered input-sm" placeholder="e.g. Exhaust fan" />
      </label>
      <div class="flex items-center gap-2 pb-1">
        <EdgeToggle v-model="enabled" size="sm" />
        <span class="text-sm">Enabled</span>
      </div>
    </div>

    <!-- Trigger -->
    <div class="space-y-3">
      <h4 class="text-sm font-semibold text-base-content/80">When</h4>
      <div class="join">
        <button type="button" class="btn btn-sm join-item"
          :class="trigger.phase === 'before' ? 'btn-primary' : 'btn-ghost'" @click="trigger.phase = 'before'">
          Before the action
        </button>
        <button type="button" class="btn btn-sm join-item"
          :class="trigger.phase === 'after' ? 'btn-primary' : 'btn-ghost'" @click="trigger.phase = 'after'">
          After the action
        </button>
      </div>
      <div class="flex flex-wrap gap-2">
        <button v-for="o in ACTION_OPTIONS" :key="o.value" type="button" class="btn btn-xs"
          :class="trigger.actions.includes(o.value) ? 'btn-secondary' : 'btn-ghost border-base-300'"
          @click="toggleAction(o.value)">
          {{ o.label }}
        </button>
      </div>
      <p v-if="trigger.actions.length === 0" class="text-xs text-error">Choose at least one action.</p>
      <p v-if="trigger.phase === 'after'" class="text-xs text-base-content/50">
        Runs only when the action succeeded and changed something. A new action on the miner cancels the steps
        still waiting.
      </p>

      <div class="grid grid-cols-1 sm:grid-cols-3 gap-3">
        <label class="form-control">
          <span class="label-text text-xs mb-1">Requested</span>
          <select v-model="trigger.origin" class="select select-sm select-bordered">
            <option v-for="o in ORIGIN_OPTIONS" :key="o.value" :value="o.value">{{ o.label }}</option>
          </select>
        </label>
        <template v-if="trigger.origin === 'automatic'">
          <label class="form-control">
            <span class="label-text text-xs mb-1">Optimization unit</span>
            <select v-model="trigger.optimization_unit_id" class="select select-sm select-bordered">
              <option :value="null">Any</option>
              <option v-for="u in minerUnits" :key="u.id" :value="u.id">{{ u.name }}</option>
            </select>
          </label>
          <label class="form-control">
            <span class="label-text text-xs mb-1">Policy</span>
            <select v-model="trigger.policy_id" class="select select-sm select-bordered">
              <option :value="null">Any</option>
              <option v-for="p in policies" :key="p.id" :value="p.id">{{ p.name }}</option>
            </select>
          </label>
        </template>
      </div>
    </div>

    <!-- Steps -->
    <div class="space-y-3">
      <div class="flex items-center justify-between">
        <h4 class="text-sm font-semibold text-base-content/80">Steps</h4>
        <span class="text-xs" :class="overLimit ? 'text-error' : 'text-base-content/50'">
          Up to {{ formatSeconds(maxSeconds) }}
          <template v-if="trigger.phase === 'before'"> of {{ formatSeconds(MAX_BEFORE_ACTION_SECONDS) }}</template>
        </span>
      </div>
      <p v-if="overLimit" class="text-xs text-error">
        The steps run before the action can take at most {{ formatSeconds(MAX_BEFORE_ACTION_SECONDS) }}: the miner
        stays reserved meanwhile.
      </p>

      <HookStepEditor v-for="(step, index) in steps" :key="index" :model-value="step" :index="index"
        :count="steps.length" :phase="trigger.phase" :notifiers="notifiers" :missing-feature="missingFeature(step)"
        @update:model-value="updateStep(index, $event)" @move-up="moveStep(index, -1)"
        @move-down="moveStep(index, 1)" @remove="removeStep(index)" />
      <p v-if="steps.length === 0" class="text-xs text-error">Add at least one step.</p>

      <div class="flex items-center gap-2">
        <select v-model="newStepType" class="select select-sm select-bordered">
          <option v-for="o in STEP_TYPE_OPTIONS" :key="o.value" :value="o.value">{{ o.label }}</option>
        </select>
        <button type="button" class="btn btn-sm btn-ghost" @click="addStep">
          <PhPlus :size="16" /> Add step
        </button>
      </div>
    </div>

    <div v-if="error" class="alert alert-error py-2 text-sm">
      <PhWarning :size="18" />
      <span>{{ error }}</span>
    </div>

    <!-- Actions -->
    <div class="flex justify-end gap-3 pt-4 border-t border-base-300/40">
      <button type="button" class="btn btn-ghost" @click="emit('cancel')">Cancel</button>
      <button type="submit" class="btn btn-primary" :disabled="!isValid || saving">
        <PhFloppyDisk :size="18" />
        {{ hook ? "Save Changes" : "Create" }}
      </button>
    </div>
  </form>
</template>
