<script setup lang="ts">
import { computed } from "vue";
import { useRoute } from "vue-router";
import { PhCaretLeft, PhCaretRight } from "@phosphor-icons/vue";

const props = defineProps<{
  showDrawer: boolean;
}>();

const emit = defineEmits<{
  toggleDrawer: [];
}>();

const route = useRoute();

// Map route names to a readable section + page title for the header.
const PAGE_META: Record<string, { section: string; title: string }> = {
  "dashboard": { section: "Dashboard", title: "Overview" },
  "dashboard.mining": { section: "Dashboard", title: "Mining" },
  "dashboard.homeLoads": { section: "Dashboard", title: "Home Loads" },
  "dashboard.climate": { section: "Dashboard", title: "Climate" },
  "settings.miners": { section: "Mining", title: "Miners" },
  "settings.minerControllers": { section: "Mining", title: "Miner Controllers" },
  "settings.performanceTrackers": { section: "Mining", title: "Performance Trackers" },
  "settings.energySources": { section: "Energy", title: "Energy Sources" },
  "settings.energyMonitors": { section: "Energy", title: "Energy Monitors" },
  "settings.forecastProviders": { section: "Energy", title: "Forecast Providers" },
  "settings.optimizationUnits": { section: "Optimization", title: "Optimization Units" },
  "settings.policies": { section: "Optimization", title: "Policies" },
  "settings.homeLoads": { section: "Home Loads", title: "Profiles" },
  "settings.homeLoadsTraining": { section: "Home Loads", title: "Training" },
  "settings.climateZones": { section: "Climate", title: "Zones" },
  "settings.climateMonitors": { section: "Climate", title: "Monitors" },
  "settings.externalServices": { section: "System", title: "External Services" },
  "settings.notifiers": { section: "System", title: "Notifiers" },
  "settings.system": { section: "System", title: "System" },
};

const pageMeta = computed(() => PAGE_META[String(route.name)] ?? { section: "", title: "" });
</script>

<template>
  <div class="navbar h-12 min-h-0 gap-3 border-b border-base-300/50 bg-base-100 px-3">
    <div class="navbar-start gap-3">
      <button
        class="rounded border border-base-300 text-base-content/60 size-6 flenter hover:text-base-content hover:border-base-content transition-colors"
        aria-label="Toggle sidebar"
        @click.stop="emit('toggleDrawer')"
      >
        <PhCaretLeft v-if="props.showDrawer" :size="14" />
        <PhCaretRight v-else :size="14" />
      </button>

      <div class="flex items-baseline gap-2 min-w-0">
        <span v-if="pageMeta.section" class="text-xs text-base-content/40 hidden sm:inline">
          {{ pageMeta.section }}
          <span class="mx-1 text-base-content/25">/</span>
        </span>
        <h1 class="text-sm font-semibold tracking-tight text-base-content truncate">
          {{ pageMeta.title }}
        </h1>
      </div>
    </div>
    <div class="navbar-end"></div>
  </div>
</template>
