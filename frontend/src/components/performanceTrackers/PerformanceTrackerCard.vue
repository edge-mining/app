<script setup lang="ts">
import type {
  PerformanceTracker,
  MiningPerformanceTrackerAdapter,
} from "../../core/models/performanceTracker";
import type { OptimizationUnit } from "../../core/models/optimizationUnit";
import { useExternalServiceStore } from "../../core/stores/externalServiceStore";
import { computed, ref } from "vue";
import {
  PhPencil,
  PhTrash,
  PhGear,
  PhLink,
  PhPlugs,
  PhChartLineUp,
  PhWaves,
  PhBracketsCurly,
  PhGraph,
  PhLightning,
  PhHouse,
  PhWifiHigh,
} from "@phosphor-icons/vue";
import ConfirmDialog from "../ConfirmDialog.vue";
import EdgeMiningCard, { type CardStyleConfig } from "../EdgeMiningCard.vue";
import ResourceId from "../ResourceId.vue";
import { formatType } from "../../core/utils/index";

const props = defineProps<{
  tracker: PerformanceTracker;
  allOptimizationUnits?: OptimizationUnit[];
}>();

const emit = defineEmits<{
  edit: [tracker: PerformanceTracker];
  delete: [tracker: PerformanceTracker];
  test: [tracker: PerformanceTracker];
}>();

const externalServiceStore = useExternalServiceStore();
const showDeleteConfirm = ref(false);

const externalService = computed(() => {
  if (!props.tracker.external_service_id) return null;
  return externalServiceStore.externalServices.find(
    (es) => es.id?.toString() === props.tracker.external_service_id
  );
});

const linkedOptimizationUnits = computed(() => {
  if (!props.allOptimizationUnits || !props.tracker.id) return [];
  return props.allOptimizationUnits.filter(
    (unit) => unit.performance_tracker_id === props.tracker.id
  );
});

const adapterConfig = computed(() => {
  const type = props.tracker.adapter_type;

  const configs: Record<
    MiningPerformanceTrackerAdapter,
    { icon: typeof PhGear; styleConfig: CardStyleConfig; badgeClass: string }
  > = {
    dummy: {
      icon: PhBracketsCurly,
      badgeClass: "bg-slate-500/20 text-slate-400",
      styleConfig: {
        gradient: "hover:from-slate-500/20 hover:to-gray-500/10",
        iconColor: "text-slate-400",
        accentBorder: "border-l-base-300/50 hover:border-l-slate-500",
      },
    },
    ocean: {
      icon: PhWaves,
      badgeClass: "bg-sky-500/20 text-sky-400",
      styleConfig: {
        gradient: "hover:from-sky-500/20 hover:to-blue-500/10",
        iconColor: "text-sky-400",
        accentBorder: "border-l-base-300/50 hover:border-l-sky-500",
      },
    },
    braiins_pool: {
      icon: PhLightning,
      badgeClass: "bg-amber-500/20 text-amber-400",
      styleConfig: {
        gradient: "hover:from-amber-500/20 hover:to-orange-500/10",
        iconColor: "text-amber-400",
        accentBorder: "border-l-base-300/50 hover:border-l-amber-500",
      },
    },
    home_mining_italia: {
      icon: PhHouse,
      badgeClass: "bg-violet-500/20 text-violet-400",
      styleConfig: {
        gradient: "hover:from-violet-500/20 hover:to-purple-500/10",
        iconColor: "text-violet-400",
        accentBorder: "border-l-base-300/50 hover:border-l-violet-500",
      },
    },
  };

  return (
    configs[type] || {
      icon: PhChartLineUp,
      badgeClass: "bg-slate-500/20 text-slate-400",
      styleConfig: {
        gradient: "hover:from-slate-500/20 hover:to-gray-500/10",
        iconColor: "text-slate-400",
        accentBorder: "border-l-base-300/50 hover:border-l-slate-500",
      },
    }
  );
});

function handleEdit() {
  emit("edit", props.tracker);
}

function handleTestClick() {
  emit("test", props.tracker);
}

function handleDeleteClick() {
  showDeleteConfirm.value = true;
}

function confirmDelete() {
  showDeleteConfirm.value = false;
  emit("delete", props.tracker);
}

function cancelDelete() {
  showDeleteConfirm.value = false;
}
</script>

<template>
  <EdgeMiningCard
    :icon="adapterConfig.icon"
    :style-config="adapterConfig.styleConfig"
    card-class="min-h-[220px]"
  >
    <!-- Title -->
    <template #title>
      {{ tracker.name }}
    </template>

    <!-- Badges -->
    <template #badges>
      <span
        class="badge badge-sm max-w-[10rem] px-2 overflow-hidden"
        :class="adapterConfig.badgeClass"
        :title="formatType(tracker.adapter_type)"
      >
        <span class="marquee-on-overflow">{{ formatType(tracker.adapter_type) }}</span>
      </span>

      <ResourceId v-if="tracker.id" :id="tracker.id" />
    </template>

    <!-- Actions -->
    <template #actions>
      <button
        class="btn btn-ghost btn-sm btn-square hover:bg-info/20"
        title="Test connectivity"
        @click="handleTestClick"
      >
        <PhWifiHigh :size="18" class="text-info" />
      </button>
      <button
        class="btn btn-ghost btn-sm btn-square hover:bg-primary/20"
        title="Edit"
        @click="handleEdit"
      >
        <PhPencil :size="18" class="text-primary" />
      </button>
      <button
        class="btn btn-ghost btn-sm btn-square hover:bg-error/20"
        title="Delete"
        @click="handleDeleteClick"
      >
        <PhTrash :size="18" class="text-error" />
      </button>
    </template>

    <!-- Main Content -->
    <div class="py-1">
      <div class="flex items-center gap-2 mb-2">
        <PhGraph :size="16" class="text-base-content/50" />
        <span class="text-sm font-medium text-base-content/70">Linked Optimization Units</span>
      </div>

      <div v-if="linkedOptimizationUnits.length > 0" class="space-y-2">
        <div class="flex items-center gap-4">
          <div class="flex items-center gap-1.5">
            <span class="text-2xl font-bold text-base-content">{{ linkedOptimizationUnits.length }}</span>
            <span class="text-xs text-base-content/50">linked</span>
          </div>
        </div>

        <div class="flex flex-wrap gap-1.5">
          <span
            v-for="unit in linkedOptimizationUnits.slice(0, 4)"
            :key="unit.id"
            class="badge badge-sm badge-ghost"
            :class="{ 'badge-success badge-outline': unit.is_enabled }"
          >
            {{ unit.name }}
          </span>
          <span
            v-if="linkedOptimizationUnits.length > 4"
            class="badge badge-sm badge-ghost"
          >
            +{{ linkedOptimizationUnits.length - 4 }} more
          </span>
        </div>
      </div>

      <div v-else class="text-sm text-base-content/40 italic py-2">
        Not linked to any optimization unit
      </div>
    </div>

    <!-- Footer -->
    <template #footer>
      <div class="flex items-start justify-between gap-2">
        <div v-if="externalService" class="flex items-center gap-2 min-w-0 flex-shrink">
          <div class="h-6 w-6 rounded-full bg-info/20 flex items-center justify-center flex-shrink-0">
            <PhPlugs :size="14" class="text-info" />
          </div>
          <div class="min-w-0">
            <div class="text-[10px] uppercase tracking-wider text-base-content/40">
              External Service
            </div>
            <div class="text-sm text-base-content/80 leading-tight truncate">
              {{ externalService.name }}
            </div>
          </div>
        </div>
        <div v-else class="flex items-center gap-2 text-base-content/30">
          <PhLink :size="14" />
          <span class="text-xs italic">No service linked</span>
        </div>

        <div
          v-if="tracker.config && Object.keys(tracker.config).length > 0"
          class="flex items-center gap-1 text-xs text-base-content/40 flex-shrink-0"
          :title="`${Object.keys(tracker.config).length} config properties`"
        >
          <PhGear :size="14" />
          <span>{{ Object.keys(tracker.config).length }} props</span>
        </div>
      </div>
    </template>
  </EdgeMiningCard>

  <ConfirmDialog
    :open="showDeleteConfirm"
    title="Delete Performance Tracker"
    :message="`Are you sure you want to delete '${tracker.name}'?${linkedOptimizationUnits.length > 0 ? ` This will unlink it from ${linkedOptimizationUnits.length} optimization unit(s).` : ''}`"
    confirm-text="Delete"
    variant="danger"
    @confirm="confirmDelete"
    @cancel="cancelDelete"
  />
</template>
