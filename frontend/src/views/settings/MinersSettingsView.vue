<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref } from "vue";
import { useAppStore } from "../../core/stores/appStore";
import { useMinerStore } from "../../core/stores/minerStore";
import { useMinerControllerStore } from "../../core/stores/minerControllerStore";
import MinerCard from "../../components/miners/MinerCard.vue";
import MinerFormModal from "../../components/miners/MinerFormModal.vue";
import MinerHooksModal from "../../components/miners/hooks/MinerHooksModal.vue";
import { useMinerHookStore } from "../../core/stores/minerHookStore";
import { lastRunFailed } from "../../core/models/minerHook";
import type { Miner, MinerFeature, MinerStatus } from "../../core/models/miner";
import {
  PhPlus,
  PhPower,
  PhCpu,
  PhCircleNotch,
  PhPause,
  PhWarningCircle,
  PhQuestion,
} from "@phosphor-icons/vue";
import { apiErrorMessage, formatPower, normalizeHashRate } from "../../core/utils/index";

const appStore = useAppStore();
const minerStore = useMinerStore();
const minerControllerStore = useMinerControllerStore();
const minerHookStore = useMinerHookStore();

// Automations (hooks) of the miners
const automationsMiner = ref<Miner | null>(null);

function automationCount(miner: Miner): number {
  return miner.id ? minerHookStore.hooksOf(miner.id).filter((h) => h.enabled).length : 0;
}

function automationFailed(miner: Miner): boolean {
  return !!miner.id && minerHookStore.hooksOf(miner.id).some((h) => h.enabled && lastRunFailed(h));
}

function handleAutomations(miner: Miner) {
  automationsMiner.value = miner;
}

// Modal state
const showModal = ref(false);
const editingMiner = ref<Miner | undefined>(undefined);
const isEditMode = ref(false);

// Filter state
const selectedStatusFilter = ref<MinerStatus | "all" | "active">("all");

const statusFilters = [
  { value: "all" as const, label: "All", icon: PhCpu },
  { value: "active" as const, label: "Active", icon: PhPower },
  { value: "on" as MinerStatus, label: "Running", icon: PhPower },
  { value: "off" as MinerStatus, label: "Off", icon: PhPower },
  { value: "starting" as MinerStatus, label: "Starting", icon: PhCircleNotch },
  { value: "stopping" as MinerStatus, label: "Stopping", icon: PhCircleNotch },
  { value: "paused" as MinerStatus, label: "Paused", icon: PhPause },
  { value: "error" as MinerStatus, label: "Error", icon: PhWarningCircle },
  { value: "unknown" as MinerStatus, label: "Unknown", icon: PhQuestion },
];

// Status polling: the next round is scheduled only once the previous one has
// settled, so slow or unreachable miners cannot pile up concurrent requests.
const STATUS_POLL_MS = 5000;
let statusTimer: ReturnType<typeof setTimeout> | undefined;
let statusPolling = false;

// Helper to get miner status from the state map
function getMinerStatus(miner: Miner): MinerStatus {
  if (!miner.id) return "unknown";
  return minerStore.minerStates.get(miner.id)?.status ?? "unknown";
}

// Computed
const filteredMiners = computed(() => {
  if (selectedStatusFilter.value === "all") {
    return minerStore.miners;
  }
  if (selectedStatusFilter.value === "active") {
    return minerStore.miners.filter((m) => m.active);
  }
  return minerStore.miners.filter((m) => getMinerStatus(m) === selectedStatusFilter.value);
});

const stats = computed(() => {
  const miners = minerStore.miners;
  const totalMiners = miners.length;
  const activeMiners = miners.filter((m) => m.active).length;
  const runningMiners = miners.filter((m) => getMinerStatus(m) === "on").length;

  // Calculate current total hash rate (only from running miners)
  const runningMinersData = miners.filter((m) => getMinerStatus(m) === "on");
  let totalHashRate = 0;
  let hashRateUnit = "TH/s";

  runningMinersData.forEach((m) => {
    const state = m.id ? minerStore.minerStates.get(m.id) : undefined;
    if (state?.hash_rate?.value) {
      // Normalize to TH/s for aggregation
      const normalized = normalizeHashRate(state.hash_rate.value, state.hash_rate.unit || "TH/s");
      totalHashRate += normalized;
    }
  });

  // Calculate total power consumption
  const totalPowerConsumption = runningMinersData.reduce(
    (sum, m) => {
      const state = m.id ? minerStore.minerStates.get(m.id) : undefined;
      return sum + (state?.power_consumption || 0);
    },
    0
  );

  // Status counts
  const statusCounts = miners.reduce((acc, m) => {
    const status = getMinerStatus(m);
    acc[status] = (acc[status] || 0) + 1;
    return acc;
  }, {} as Record<string, number>);

  return {
    totalMiners,
    activeMiners,
    runningMiners,
    totalHashRate,
    hashRateUnit,
    totalPowerConsumption,
    statusCounts,
  };
});

async function refreshMinersStatus() {
  const activeMiners = minerStore.miners.filter(
    (miner) => miner.id != null && miner.active
  );
  if (activeMiners.length > 0) {
    const statusPromises = activeMiners.map((miner) =>
      minerStore.getMinerStatus(miner.id!.toString())
    );
    await Promise.allSettled(statusPromises);
  }
}

function scheduleStatusPoll() {
  if (statusTimer !== undefined) clearTimeout(statusTimer);
  statusTimer = undefined;
  if (statusPolling && !document.hidden) {
    statusTimer = setTimeout(pollMinersStatus, STATUS_POLL_MS);
  }
}

async function pollMinersStatus() {
  statusTimer = undefined;
  if (!statusPolling || document.hidden) return;
  await refreshMinersStatus();
  // The last outcome of the automations, also of those run after an action in the background
  minerHookStore.loadHooks().catch(() => undefined);
  scheduleStatusPoll();
}

function onVisibilityChange() {
  if (document.hidden) {
    if (statusTimer !== undefined) clearTimeout(statusTimer);
    statusTimer = undefined;
  } else if (statusPolling) {
    pollMinersStatus();
  }
}

onMounted(async () => {
  await minerStore.loadMiners();
  minerControllerStore.loadMinerControllers();
  minerHookStore.loadHooks();
  statusPolling = true;
  document.addEventListener("visibilitychange", onVisibilityChange);
  await pollMinersStatus();
});

onUnmounted(() => {
  statusPolling = false;
  document.removeEventListener("visibilitychange", onVisibilityChange);
  if (statusTimer !== undefined) clearTimeout(statusTimer);
  statusTimer = undefined;
});

function openAddModal() {
  editingMiner.value = undefined;
  isEditMode.value = false;
  showModal.value = true;
}

function handleEdit(miner: Miner) {
  editingMiner.value = { ...miner };
  isEditMode.value = true;
  showModal.value = true;
}

function handleCloseModal() {
  showModal.value = false;
  editingMiner.value = undefined;
}

async function applyControllerChanges(minerId: string, changes: { add: string[]; remove: string[] }) {
  const promises: Promise<any>[] = [];
  for (const controllerId of changes.add) {
    promises.push(minerStore.setMinerController(minerId, controllerId));
  }
  for (const controllerId of changes.remove) {
    promises.push(minerStore.unlinkMinerController(minerId, controllerId));
  }
  if (promises.length > 0) {
    await Promise.all(promises);
  }
}

// Defaults applied by the backend when a controller is linked (set-controller).
const DEFAULT_FEATURE_PRIORITY = 50;
const DEFAULT_FEATURE_ENABLED = true;

async function applyFeatureChanges(minerId: string, features: MinerFeature[], originalMiner?: Miner) {
  const originalFeatures = originalMiner?.features ?? [];
  const promises: Promise<any>[] = [];
  for (const feature of features) {
    // Fall back to the backend's auto-create defaults for features that don't
    // exist on the original miner yet (new miner, or newly linked controller):
    // set-controller creates them enabled with priority 50, so we only need to
    // push the user's deviations from that baseline.
    const original =
      originalFeatures.find(
        (f) => f.feature_type === feature.feature_type && f.controller_id === feature.controller_id
      ) ?? { enabled: DEFAULT_FEATURE_ENABLED, priority: DEFAULT_FEATURE_PRIORITY };
    if (feature.enabled !== original.enabled) {
      if (feature.enabled) {
        promises.push(minerStore.enableFeature(minerId, feature.controller_id, feature.feature_type));
      } else {
        promises.push(minerStore.disableFeature(minerId, feature.controller_id, feature.feature_type));
      }
    }
    if (feature.priority !== original.priority) {
      promises.push(minerStore.setFeaturePriority(minerId, feature.controller_id, feature.feature_type, feature.priority));
    }
  }
  if (promises.length > 0) {
    await Promise.all(promises);
  }
}

function handleSave(miner: Miner, controllerChanges: { add: string[]; remove: string[] }, featureUpdates: MinerFeature[]) {
  if (isEditMode.value && miner.id) {
    minerStore
      .updateMiner(miner.id.toString(), miner)
      .then(async () => {
        await applyControllerChanges(miner.id!.toString(), controllerChanges);
        await applyFeatureChanges(miner.id!.toString(), featureUpdates, editingMiner.value);
        minerStore.loadMiners();
        handleCloseModal();
      })
      .showToasts(
        "Miner updated successfully",
        "Failed to update miner"
      );
  } else {
    minerStore
      .addMiner(miner)
      .then(async (created) => {
        if (created.id) {
          await applyControllerChanges(created.id.toString(), controllerChanges);
          // Controllers were just linked (features auto-created with defaults);
          // apply the priority/enabled choices made in the form.
          await applyFeatureChanges(created.id.toString(), featureUpdates);
        }
        minerStore.loadMiners();
        handleCloseModal();
      })
      .showToasts(
        "Miner created successfully",
        "Failed to create miner"
      );
  }
}

function handleDelete(miner: Miner) {
  minerStore.deleteMiner(miner.id!.toString())
    .then(() => {
      minerStore.loadMiners();
    })
    .showToasts(
      "Miner deleted successfully",
      "Failed to delete miner"
    );
}

// Miners with an action in progress: their action buttons stay disabled until it completes.
const pendingActions = ref(new Set<string>());

function runMinerAction(miner: Miner, actionName: string, call: (minerId: string) => Promise<unknown>) {
  const minerId = miner.id!.toString();
  pendingActions.value.add(minerId);
  call(minerId)
    .then(() => {
      minerStore.loadMiners();
      minerStore.getMinerStatus(minerId);
    })
    .catch((error) => {
      appStore.showErrorToast(
        `Failed to ${actionName} ${miner.name}: ${apiErrorMessage(error, "unexpected error")}`,
        error
      );
    })
    .finally(() => {
      pendingActions.value.delete(minerId);
      // Automations run before the action may have recorded their outcome
      minerHookStore.loadMinerHooks(minerId).catch(() => undefined);
    });
}

function handleStart(miner: Miner) {
  runMinerAction(miner, "start", minerStore.startMiner);
}

function handlePause(miner: Miner) {
  runMinerAction(miner, "pause", minerStore.pauseMining);
}

function handlePower(miner: Miner, on: boolean) {
  runMinerAction(
    miner,
    on ? "power on" : "power off",
    on ? minerStore.powerOnMiner : minerStore.powerOffMiner
  );
}

function handleActivate(miner: Miner) {
  minerStore.activateMiner(miner.id!.toString()).then(() => {
    minerStore.loadMiners();
  });
}

function handleDeactivate(miner: Miner) {
  minerStore.deactivateMiner(miner.id!.toString()).then(() => {
    minerStore.loadMiners();
  });
}

function handleRefresh(miner: Miner) {
  minerStore.getMinerStatus(miner.id!.toString());
}

function formatHashRate(value: number, unit: string): string {
  if (value >= 1000) {
    // Upgrade unit
    const units = ["H/s", "KH/s", "MH/s", "GH/s", "TH/s", "PH/s", "EH/s"];
    const idx = units.indexOf(unit);
    if (idx < units.length - 1) {
      return `${(value / 1000).toFixed(1)} ${units[idx + 1]}`;
    }
  }
  return `${value.toFixed(1)} ${unit}`;
}

function getFilterCount(filter: string): number {
  if (filter === "all") return stats.value.totalMiners;
  if (filter === "active") return stats.value.activeMiners;
  return stats.value.statusCounts[filter] || 0;
}
</script>

<template>
  <div class="card">
    <div class="card-header">
      <!-- Header -->
      <div class="flex flex-col lg:flex-row lg:items-center justify-between gap-4">
        <div>
          <h1 class="text-2xl font-bold text-base-content">Miners</h1>
          <p class="text-sm text-base-content/60 mt-1">
            Manage and monitor your mining hardware
          </p>
        </div>

        <button class="btn btn-primary gap-2" @click="openAddModal">
          <PhPlus :size="20" weight="bold" />
          Add Miner
        </button>
      </div>
    </div>
    <div class="card-body">
      <div class="space-y-6">
        <!-- Stats Cards -->
        <div class="grid grid-cols-2 sm:grid-cols-4 gap-3 sm:gap-4">
          <div class="stat-card bg-base-200 border border-base-300/40 rounded-xl p-3 sm:p-4 min-w-0">
            <div class="stat-value text-primary">{{ stats.totalMiners }}</div>
            <div class="stat-label">Total Miners</div>
          </div>
          <div class="stat-card bg-base-200 border border-base-300/40 rounded-xl p-3 sm:p-4 min-w-0">
            <div class="stat-value text-primary">
              {{ stats.runningMiners }} / {{ stats.activeMiners }}
            </div>
            <div class="stat-label">Running / Active</div>
          </div>
          <div class="stat-card bg-base-200 border border-base-300/40 rounded-xl p-3 sm:p-4 min-w-0">
            <div class="stat-value text-sky-400 truncate">
              {{ stats.totalHashRate > 0 ? formatHashRate(stats.totalHashRate, stats.hashRateUnit) : "-" }}
            </div>
            <div class="stat-label">Total Hash Rate</div>
          </div>
          <div class="stat-card bg-base-200 border border-base-300/40 rounded-xl p-3 sm:p-4 min-w-0">
            <div class="stat-value text-amber-400 truncate">
              {{ stats.totalPowerConsumption > 0 ? formatPower(stats.totalPowerConsumption) : "-" }}
            </div>
            <div class="stat-label">Power Consumption</div>
          </div>
        </div>

        <!-- Filter Tabs -->
        <div class="flex gap-2 flex-wrap">
          <button
            v-for="filter in statusFilters"
            :key="filter.value"
            class="btn btn-sm gap-2 transition-all"
            :class="[
              selectedStatusFilter === filter.value
                ? 'btn-primary'
                : 'btn-ghost opacity-70 hover:opacity-100',
            ]"
            @click="selectedStatusFilter = filter.value"
          >
            <component :is="filter.icon" :size="16" />
            {{ filter.label }}
            <span
              v-if="getFilterCount(filter.value) > 0"
              class="badge badge-sm"
              :class="selectedStatusFilter === filter.value ? 'bg-white/20 text-neutral-900' : 'badge-neutral'"
            >
              {{ getFilterCount(filter.value) }}
            </span>
          </button>
        </div>

        <!-- Cards Grid -->
        <div class="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4">
          <MinerCard
            v-for="miner in filteredMiners"
            :key="miner.id"
            :miner="miner"
            :state="miner.id ? minerStore.minerStates.get(miner.id) : undefined"
            :processing="!!miner.id && pendingActions.has(miner.id)"
            :automation-count="automationCount(miner)"
            :automation-failed="automationFailed(miner)"
            @automations="handleAutomations"
            @edit="handleEdit"
            @delete="handleDelete"
            @start="handleStart"
            @pause="handlePause"
            @power="handlePower"
            @activate="handleActivate"
            @deactivate="handleDeactivate"
            @refresh="handleRefresh"
          />

          <!-- Empty State -->
          <div
            v-if="filteredMiners.length === 0"
            class="col-span-full flex flex-col items-center justify-center py-16 text-center"
          >
            <div
              class="w-20 h-20 rounded-full bg-base-200 flex items-center justify-center mb-4"
            >
              <PhCpu :size="40" class="text-base-content/30" />
            </div>
            <h3 class="text-lg font-semibold text-base-content/80">
              {{ selectedStatusFilter === "all" ? "No miners yet" : "No miners with this status" }}
            </h3>
            <p class="text-sm text-base-content/50 mt-1 max-w-sm">
              {{
                selectedStatusFilter === "all"
                  ? "Add your first miner to start managing your mining operation."
                  : "Try selecting a different filter or add a new miner."
              }}
            </p>
            <button
              v-if="selectedStatusFilter === 'all'"
              class="btn btn-primary btn-sm mt-4 gap-2"
              @click="openAddModal"
            >
              <PhPlus :size="16" />
              Add Miner
            </button>
          </div>
        </div>

        <!-- Form Modal -->
        <MinerFormModal
          :open="showModal"
          :miner="editingMiner"
          :all-miners="minerStore.miners"
          :is-edit="isEditMode"
          @close="handleCloseModal"
          @save="handleSave"
        />

        <!-- Automations Modal -->
        <MinerHooksModal
          :open="!!automationsMiner"
          :miner="automationsMiner"
          @close="automationsMiner = null"
        />
      </div>
    </div>
  </div>
</template>

<style scoped>
.stat-card {
  transition: all 0.2s ease;
}

.stat-card:hover {
  border-color: oklch(50% 0 0 / 0.5);
}

/* Responsive stat values */
.stat-value {
  font-weight: 700;
  font-size: clamp(1.25rem, 4vw, 1.875rem);
  line-height: 1.2;
}

.stat-label {
  font-size: clamp(0.7rem, 2vw, 0.875rem);
  color: oklch(80% 0 0 / 0.6);
  margin-top: 0.125rem;
}

/* Ensure text doesn't overflow on small screens */
@media (max-width: 640px) {
  .stat-value {
    font-size: 1.25rem;
  }
}
</style>
