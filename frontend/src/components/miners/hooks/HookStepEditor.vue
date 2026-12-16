<script setup lang="ts">
/**
 * Editor of one step of a hook: shows only the fields of the step type.
 */
import { computed } from "vue";
import { PhArrowDown, PhArrowUp, PhTrash, PhWarning } from "@phosphor-icons/vue";
import type { Notifier } from "../../../core/models/notifier";
import {
  COMMAND_OPTIONS,
  OPERATOR_OPTIONS,
  READING_OPTIONS,
  STEP_TYPE_OPTIONS,
  type HookPhase,
  type HookStep,
} from "../../../core/models/minerHook";
import EdgeToggle from "../../EdgeToggle.vue";

const props = defineProps<{
  modelValue: HookStep;
  index: number;
  count: number;
  phase: HookPhase;
  notifiers: Notifier[];
  /** Why the step cannot work on this miner, if it cannot. */
  missingFeature?: string | null;
}>();

const emit = defineEmits<{
  "update:modelValue": [HookStep];
  moveUp: [];
  moveDown: [];
  remove: [];
}>();

const typeLabel = computed(() => STEP_TYPE_OPTIONS.find((o) => o.value === props.modelValue.type)?.label);

function set<K extends keyof HookStep>(field: K, value: HookStep[K]) {
  emit("update:modelValue", { ...props.modelValue, [field]: value });
}

function numberOrNull(event: Event): number | null {
  const raw = (event.target as HTMLInputElement).value;
  return raw === "" ? null : Number(raw);
}

function selectValue(event: Event): string {
  return (event.target as HTMLSelectElement).value;
}
</script>

<template>
  <div class="rounded-lg border border-base-300/60 bg-base-100 p-3 space-y-3">
    <!-- Header -->
    <div class="flex items-center gap-2">
      <span class="badge badge-sm badge-ghost">{{ index + 1 }}</span>
      <span class="font-medium text-sm">{{ typeLabel }}</span>
      <div class="ml-auto flex items-center gap-1">
        <button type="button" class="btn btn-ghost btn-xs btn-square" :disabled="index === 0" title="Move up"
          @click="emit('moveUp')">
          <PhArrowUp :size="14" />
        </button>
        <button type="button" class="btn btn-ghost btn-xs btn-square" :disabled="index === count - 1"
          title="Move down" @click="emit('moveDown')">
          <PhArrowDown :size="14" />
        </button>
        <button type="button" class="btn btn-ghost btn-xs btn-square hover:bg-error/20" title="Remove step"
          @click="emit('remove')">
          <PhTrash :size="14" class="text-error" />
        </button>
      </div>
    </div>

    <div v-if="missingFeature" class="flex items-center gap-2 text-xs text-warning">
      <PhWarning :size="14" />
      <span>{{ missingFeature }}</span>
    </div>

    <!-- External fan -->
    <div v-if="modelValue.type === 'feature_command'" class="grid grid-cols-1 sm:grid-cols-2 gap-3">
      <label class="form-control">
        <span class="label-text text-xs mb-1">Command</span>
        <select class="select select-sm select-bordered" :value="modelValue.command"
          @change="set('command', selectValue($event) as HookStep['command'])">
          <option v-for="o in COMMAND_OPTIONS" :key="o.value" :value="o.value">{{ o.label }}</option>
        </select>
      </label>
      <label v-if="modelValue.command === 'external_fan_speed'" class="form-control">
        <span class="label-text text-xs mb-1">Speed (%)</span>
        <input type="number" min="0" max="100" class="input input-sm input-bordered"
          :value="modelValue.speed_percent ?? ''" @input="set('speed_percent', numberOrNull($event))" />
      </label>
      <div v-if="modelValue.command === 'external_fan_off'" class="sm:col-span-2 flex items-center gap-2">
        <EdgeToggle size="sm" :model-value="!!modelValue.skip_if_shared_in_use"
          @update:model-value="set('skip_if_shared_in_use', $event)" />
        <span class="text-xs text-base-content/70">
          Keep the fan on while another running miner uses the same controller
        </span>
      </div>
    </div>

    <!-- Notification -->
    <div v-else-if="modelValue.type === 'notify'" class="grid grid-cols-1 gap-3">
      <label class="form-control">
        <span class="label-text text-xs mb-1">Notifier</span>
        <select class="select select-sm select-bordered" :value="modelValue.notifier_id ?? ''"
          @change="set('notifier_id', selectValue($event) || null)">
          <option value="" disabled>Select a notifier</option>
          <option v-for="n in notifiers" :key="n.id" :value="n.id">{{ n.name }}</option>
        </select>
      </label>
      <label class="form-control">
        <span class="label-text text-xs mb-1">Message</span>
        <input type="text" class="input input-sm input-bordered" :value="modelValue.message ?? ''"
          @input="set('message', ($event.target as HTMLInputElement).value)" />
        <span class="text-[11px] text-base-content/50 mt-1">{miner} and {action} are replaced</span>
      </label>
    </div>

    <!-- Wait -->
    <div v-else-if="modelValue.type === 'wait'" class="grid grid-cols-1 sm:grid-cols-2 gap-3">
      <label class="form-control">
        <span class="label-text text-xs mb-1">Duration (s)</span>
        <input type="number" min="1" class="input input-sm input-bordered" :value="modelValue.wait_seconds ?? ''"
          @input="set('wait_seconds', numberOrNull($event))" />
      </label>
    </div>

    <!-- Wait until -->
    <div v-else class="grid grid-cols-2 sm:grid-cols-4 gap-3">
      <label class="form-control col-span-2">
        <span class="label-text text-xs mb-1">Reading</span>
        <select class="select select-sm select-bordered" :value="modelValue.reading"
          @change="set('reading', selectValue($event) as HookStep['reading'])">
          <option v-for="o in READING_OPTIONS" :key="o.value" :value="o.value">{{ o.label }}</option>
        </select>
      </label>
      <label class="form-control">
        <span class="label-text text-xs mb-1">Condition</span>
        <select class="select select-sm select-bordered" :value="modelValue.operator"
          @change="set('operator', selectValue($event) as HookStep['operator'])">
          <option v-for="o in OPERATOR_OPTIONS" :key="o.value" :value="o.value">{{ o.label }}</option>
        </select>
      </label>
      <label class="form-control">
        <span class="label-text text-xs mb-1">Threshold</span>
        <input type="number" class="input input-sm input-bordered" :value="modelValue.threshold ?? ''"
          @input="set('threshold', numberOrNull($event))" />
      </label>
      <label class="form-control col-span-1 sm:col-span-2">
        <span class="label-text text-xs mb-1">Timeout (s)</span>
        <input type="number" min="1" class="input input-sm input-bordered"
          :value="modelValue.timeout_seconds ?? ''" @input="set('timeout_seconds', numberOrNull($event))" />
      </label>
      <label class="form-control col-span-1 sm:col-span-2">
        <span class="label-text text-xs mb-1">Check every (s)</span>
        <input type="number" min="1" class="input input-sm input-bordered"
          :value="modelValue.poll_interval_seconds ?? 10"
          @input="set('poll_interval_seconds', numberOrNull($event) ?? 10)" />
      </label>
    </div>

    <!-- Common: delay and failure policy -->
    <div class="grid grid-cols-1 sm:grid-cols-2 gap-3 pt-2 border-t border-base-300/40">
      <label class="form-control">
        <span class="label-text text-xs mb-1">Delay before the step (s)</span>
        <input type="number" min="0" class="input input-sm input-bordered" :value="modelValue.delay_seconds"
          @input="set('delay_seconds', numberOrNull($event) ?? 0)" />
      </label>
      <label class="form-control">
        <span class="label-text text-xs mb-1">On failure</span>
        <select class="select select-sm select-bordered" :value="modelValue.on_failure"
          @change="set('on_failure', selectValue($event) as HookStep['on_failure'])">
          <option value="continue">Continue with the next step</option>
          <option v-if="phase === 'before'" value="abort_action">Abort the action</option>
        </select>
      </label>
    </div>
  </div>
</template>
