<script setup lang="ts">
import { ref, computed } from "vue";
import { useRoute } from "vue-router";
import {
  PhPulse,
  PhLightning,
  PhCpu,
  PhPlug,
  PhBell,
  PhGraph,
  PhHouse,
  PhThermometerSimple,
  PhGearSix,
} from "@phosphor-icons/vue";
import VectorIcon from "./VectorIcon.vue";

const route = useRoute();

const isDashboardOpen = ref(true);
const isEnergyOpen = ref(true);
const isMiningOpen = ref(true);
const isAutomationOpen = ref(true);
const isHomeLoadsOpen = ref(true);
const isClimateOpen = ref(true);

const isDashboardActive = computed(() =>
  route.path === "/" || route.path.startsWith("/dashboard")
);

const isEnergyActive = computed(() =>
  ["/settings/energy-sources", "/settings/energy-monitors", "/settings/forecast-providers"].some(
    (p) => route.path.startsWith(p)
  )
);

const isMiningActive = computed(() =>
  [
    "/settings/miners",
    "/settings/miner-controllers",
    "/settings/performance-trackers",
  ].some((p) => route.path.startsWith(p))
);

const isAutomationActive = computed(() =>
  ["/settings/optimization-units", "/settings/policies"].some((p) =>
    route.path.startsWith(p)
  )
);

const isHomeLoadsActive = computed(() =>
  ["/settings/home-loads"].some((p) => route.path.startsWith(p))
);

const isClimateActive = computed(() =>
  ["/settings/climate-zones", "/settings/climate-monitors", "/dashboard/climate"].some((p) =>
    route.path.startsWith(p)
  )
);
</script>
<template>
  <div class="sidebar-container relative h-full">
    <!-- Subtle brand glow -->
    <div class="sidebar-glow"></div>

    <div class="navbar p-3 h-full relative z-10 items-start">
      <div class="flex-none h-full w-full">
        <!-- Brand -->
        <div class="flex items-center gap-2.5 py-3 mb-3 pl-2">
          <VectorIcon name="logo" class="size-8" />
          <span class="text-base font-semibold tracking-tight text-base-content">Edge Mining</span>
        </div>

        <!-- Monitoring -->
        <p class="eyebrow px-3 mb-1">Monitoring</p>
        <ul class="menu px-0 w-full gap-0.5">
          <!-- Dashboard -->
          <li class="w-full">
            <details :open="isDashboardOpen">
              <summary
                class="text-sm font-medium"
                :class="{ 'text-primary': isDashboardActive }"
                @click.prevent="isDashboardOpen = !isDashboardOpen"
              >
                <PhPulse :size="18" />
                Dashboard
              </summary>
              <ul class="p-1 w-full">
                <li class="w-full">
                  <RouterLink
                    to="/"
                    class="w-full text-sm"
                    active-class="active"
                    exact
                  >
                    Overview
                  </RouterLink>
                </li>
                <li class="w-full">
                  <RouterLink
                    to="/dashboard/mining"
                    class="w-full text-sm"
                    active-class="active"
                  >
                    Mining
                  </RouterLink>
                </li>
                <li class="w-full">
                  <RouterLink
                    to="/dashboard/home-loads"
                    class="w-full text-sm"
                    active-class="active"
                  >
                    Home Loads
                  </RouterLink>
                </li>
                <li class="w-full">
                  <RouterLink
                    to="/dashboard/climate"
                    class="w-full text-sm"
                    active-class="active"
                  >
                    Climate
                  </RouterLink>
                </li>
              </ul>
            </details>
          </li>
        </ul>

        <!-- Configuration -->
        <p class="eyebrow px-3 mt-4 mb-1">Configuration</p>
        <ul class="menu px-0 w-full gap-0.5">
          <!-- Optimization -->
          <li class="w-full">
            <details :open="isAutomationOpen">
              <summary
                class="text-sm font-medium"
                :class="{ 'text-primary': isAutomationActive }"
                @click.prevent="isAutomationOpen = !isAutomationOpen"
              >
                <PhGraph :size="18" />
                Optimization
              </summary>
              <ul class="p-1 w-full">
                <li class="w-full">
                  <RouterLink
                    to="/settings/optimization-units"
                    class="w-full text-sm"
                    active-class="active"
                  >
                    Units
                  </RouterLink>
                </li>
                <li class="w-full">
                  <RouterLink
                    to="/settings/policies"
                    class="w-full text-sm"
                    active-class="active"
                  >
                    Policies
                  </RouterLink>
                </li>
              </ul>
            </details>
          </li>

          <!-- Energy -->
          <li class="w-full">
            <details :open="isEnergyOpen">
              <summary
                class="text-sm font-medium"
                :class="{ 'text-primary': isEnergyActive }"
                @click.prevent="isEnergyOpen = !isEnergyOpen"
              >
                <PhLightning :size="18" />
                Energy
              </summary>
              <ul class="p-1 w-full">
                <li class="w-full">
                  <RouterLink
                    to="/settings/energy-sources"
                    class="w-full text-sm"
                    active-class="active"
                  >
                    Energy Sources
                  </RouterLink>
                </li>
                <li class="w-full">
                  <RouterLink
                    to="/settings/energy-monitors"
                    class="w-full text-sm"
                    active-class="active"
                  >
                    Energy Monitors
                  </RouterLink>
                </li>
                <li class="w-full">
                  <RouterLink
                    to="/settings/forecast-providers"
                    class="w-full text-sm"
                    active-class="active"
                  >
                    Forecast Providers
                  </RouterLink>
                </li>
              </ul>
            </details>
          </li>

          <!-- Home Loads -->
          <li class="w-full">
            <details :open="isHomeLoadsOpen">
              <summary
                class="text-sm font-medium"
                :class="{ 'text-primary': isHomeLoadsActive }"
                @click.prevent="isHomeLoadsOpen = !isHomeLoadsOpen"
              >
                <PhHouse :size="18" />
                Home Loads
              </summary>
              <ul class="p-1 w-full">
                <li class="w-full">
                  <RouterLink
                    to="/settings/home-loads"
                    class="w-full text-sm"
                    active-class="active"
                    exact
                  >
                    Profiles
                  </RouterLink>
                </li>
                <li class="w-full">
                  <RouterLink
                    to="/settings/home-loads-training"
                    class="w-full text-sm"
                    active-class="active"
                  >
                    Training
                  </RouterLink>
                </li>
              </ul>
            </details>
          </li>

          <!-- Climate -->
          <li class="w-full">
            <details :open="isClimateOpen">
              <summary
                class="text-sm font-medium"
                :class="{ 'text-primary': isClimateActive }"
                @click.prevent="isClimateOpen = !isClimateOpen"
              >
                <PhThermometerSimple :size="18" />
                Climate
              </summary>
              <ul class="p-1 w-full">
                <li class="w-full">
                  <RouterLink
                    to="/settings/climate-zones"
                    class="w-full text-sm"
                    active-class="active"
                  >
                    Zones
                  </RouterLink>
                </li>
                <li class="w-full">
                  <RouterLink
                    to="/settings/climate-monitors"
                    class="w-full text-sm"
                    active-class="active"
                  >
                    Monitors
                  </RouterLink>
                </li>
              </ul>
            </details>
          </li>

          <!-- Mining -->
          <li class="w-full">
            <details :open="isMiningOpen">
              <summary
                class="text-sm font-medium"
                :class="{ 'text-primary': isMiningActive }"
                @click.prevent="isMiningOpen = !isMiningOpen"
              >
                <PhCpu :size="18" />
                Mining
              </summary>
              <ul class="p-1 w-full">
                <li class="w-full">
                  <RouterLink
                    to="/settings/miners"
                    class="w-full text-sm"
                    active-class="active"
                  >
                    Miners
                  </RouterLink>
                </li>
                <li class="w-full">
                  <RouterLink
                    to="/settings/miner-controllers"
                    class="w-full text-sm"
                    active-class="active"
                  >
                    Miner Controllers
                  </RouterLink>
                </li>
                <li class="w-full">
                  <RouterLink
                    to="/settings/performance-trackers"
                    class="w-full text-sm"
                    active-class="active"
                  >
                    Performance Trackers
                  </RouterLink>
                </li>
              </ul>
            </details>
          </li>
        </ul>

        <!-- System -->
        <p class="eyebrow px-3 mt-4 mb-1">System</p>
        <ul class="menu px-0 w-full gap-0.5">
          <!-- Integrations -->
          <li class="w-full">
            <RouterLink
              to="/settings/external-services"
              class="w-full text-sm font-medium"
              active-class="active"
            >
              <PhPlug :size="18" />
              External Services
            </RouterLink>
          </li>

          <!-- Notifiers -->
          <li class="w-full">
            <RouterLink
              to="/settings/notifiers"
              class="w-full text-sm font-medium"
              active-class="active"
            >
              <PhBell :size="18" />
              Notifiers
            </RouterLink>
          </li>

          <!-- System -->
          <li class="w-full">
            <RouterLink
              to="/settings/system"
              class="w-full text-sm font-medium"
              active-class="active text-primary"
            >
              <PhGearSix :size="18" />
              System
            </RouterLink>
          </li>
        </ul>
      </div>
    </div>
  </div>
</template>

<style scoped>
.sidebar-container {
  overflow: hidden;
}

.sidebar-glow {
  position: absolute;
  top: 0;
  left: 0;
  width: 100%;
  height: 11rem;
  background: radial-gradient(
    ellipse 90% 70% at 18% 10%,
    oklch(75% 0.25 130 / 0.14) 0%,
    oklch(75% 0.2 130 / 0.07) 35%,
    transparent 75%
  );
  pointer-events: none;
  z-index: 0;
}

/* Menu items carry the Edge chamfer so BOTH the hover highlight and the active
   state share the same beveled shape (no rounded hover background). */
.menu li > a,
.menu li > summary {
  --edge-bevel: 0.5rem;
  border-radius: 0;
  clip-path: polygon(
    var(--edge-bevel) 0,
    100% 0,
    100% calc(100% - var(--edge-bevel)),
    calc(100% - var(--edge-bevel)) 100%,
    0 100%,
    0 var(--edge-bevel)
  );
  transition: background-color 0.15s ease, color 0.15s ease;
}

/* Active navigation item: solid brand fill echoing the logo, used instead of a
   left-border indicator. Selector is scoped tightly to beat DaisyUI's menu
   active styling. */
.sidebar-container .menu li > a.active,
.sidebar-container .menu li > a.active:hover,
.sidebar-container .menu li > a.active:focus {
  background-color: var(--color-primary);
  color: var(--color-primary-content);
}
</style>
