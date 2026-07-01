<script setup lang="ts">
import { ref, computed } from "vue";
import { useRoute, useRouter } from "vue-router";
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

const props = defineProps<{
  /** Icon-only rail (desktop collapsed state) */
  collapsed?: boolean;
}>();

const emit = defineEmits<{ expand: [] }>();

const route = useRoute();
const router = useRouter();

const openGroups = ref({
  dashboard: true,
  optimization: true,
  energy: true,
  homeLoads: true,
  climate: true,
  mining: true,
});
type GroupKey = keyof typeof openGroups.value;

// In the collapsed rail the submenus are hidden, so clicking a group icon
// expands the sidebar, opens that group and navigates to its first item.
// When expanded it simply toggles the group open/closed.
function onSummaryClick(key: GroupKey, firstPath: string) {
  if (props.collapsed) {
    emit("expand");
    openGroups.value[key] = true;
    router.push(firstPath);
    return;
  }
  openGroups.value[key] = !openGroups.value[key];
}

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
  <div class="sidebar-container relative h-full" :class="{ 'is-collapsed': collapsed }">
    <!-- Subtle brand glow -->
    <div class="sidebar-glow"></div>

    <div class="navbar p-3 h-full relative z-10 items-start">
      <div class="flex-none h-full w-full">
        <!-- Brand -->
        <div class="brand flex items-center gap-2.5 py-3 mb-3 pl-2">
          <VectorIcon name="logo" class="size-8 shrink-0" />
          <span class="brand-name text-base font-semibold tracking-tight text-base-content">Edge Mining</span>
        </div>

        <!-- Monitoring -->
        <p class="eyebrow px-3 mb-1">Monitoring</p>
        <ul class="menu px-2 w-full gap-0.5">
          <!-- Dashboard -->
          <li class="w-full">
            <details :open="openGroups.dashboard">
              <summary
                class="text-sm font-medium"
                :class="{ 'text-primary': isDashboardActive }"
                :title="collapsed ? 'Dashboard' : undefined"
                @click.prevent="onSummaryClick('dashboard', '/')"
              >
                <PhPulse :size="18" />
                <span class="nav-label">Dashboard</span>
              </summary>
              <ul class="p-1 w-full">
                <li class="w-full">
                  <RouterLink to="/" class="w-full text-sm" active-class="active" exact>
                    <span class="nav-label">Overview</span>
                  </RouterLink>
                </li>
                <li class="w-full">
                  <RouterLink to="/dashboard/mining" class="w-full text-sm" active-class="active">
                    <span class="nav-label">Mining</span>
                  </RouterLink>
                </li>
                <li class="w-full">
                  <RouterLink to="/dashboard/home-loads" class="w-full text-sm" active-class="active">
                    <span class="nav-label">Home Loads</span>
                  </RouterLink>
                </li>
                <li class="w-full">
                  <RouterLink to="/dashboard/climate" class="w-full text-sm" active-class="active">
                    <span class="nav-label">Climate</span>
                  </RouterLink>
                </li>
              </ul>
            </details>
          </li>
        </ul>

        <!-- Configuration -->
        <p class="eyebrow px-3 mt-4 mb-1">Configuration</p>
        <ul class="menu px-2 w-full gap-0.5">
          <!-- Optimization -->
          <li class="w-full">
            <details :open="openGroups.optimization">
              <summary
                class="text-sm font-medium"
                :class="{ 'text-primary': isAutomationActive }"
                :title="collapsed ? 'Optimization' : undefined"
                @click.prevent="onSummaryClick('optimization', '/settings/optimization-units')"
              >
                <PhGraph :size="18" />
                <span class="nav-label">Optimization</span>
              </summary>
              <ul class="p-1 w-full">
                <li class="w-full">
                  <RouterLink to="/settings/optimization-units" class="w-full text-sm" active-class="active">
                    <span class="nav-label">Units</span>
                  </RouterLink>
                </li>
                <li class="w-full">
                  <RouterLink to="/settings/policies" class="w-full text-sm" active-class="active">
                    <span class="nav-label">Policies</span>
                  </RouterLink>
                </li>
              </ul>
            </details>
          </li>

          <!-- Energy -->
          <li class="w-full">
            <details :open="openGroups.energy">
              <summary
                class="text-sm font-medium"
                :class="{ 'text-primary': isEnergyActive }"
                :title="collapsed ? 'Energy' : undefined"
                @click.prevent="onSummaryClick('energy', '/settings/energy-sources')"
              >
                <PhLightning :size="18" />
                <span class="nav-label">Energy</span>
              </summary>
              <ul class="p-1 w-full">
                <li class="w-full">
                  <RouterLink to="/settings/energy-sources" class="w-full text-sm" active-class="active">
                    <span class="nav-label">Energy Sources</span>
                  </RouterLink>
                </li>
                <li class="w-full">
                  <RouterLink to="/settings/energy-monitors" class="w-full text-sm" active-class="active">
                    <span class="nav-label">Energy Monitors</span>
                  </RouterLink>
                </li>
                <li class="w-full">
                  <RouterLink to="/settings/forecast-providers" class="w-full text-sm" active-class="active">
                    <span class="nav-label">Forecast Providers</span>
                  </RouterLink>
                </li>
              </ul>
            </details>
          </li>

          <!-- Home Loads -->
          <li class="w-full">
            <details :open="openGroups.homeLoads">
              <summary
                class="text-sm font-medium"
                :class="{ 'text-primary': isHomeLoadsActive }"
                :title="collapsed ? 'Home Loads' : undefined"
                @click.prevent="onSummaryClick('homeLoads', '/settings/home-loads')"
              >
                <PhHouse :size="18" />
                <span class="nav-label">Home Loads</span>
              </summary>
              <ul class="p-1 w-full">
                <li class="w-full">
                  <RouterLink to="/settings/home-loads" class="w-full text-sm" active-class="active" exact>
                    <span class="nav-label">Profiles</span>
                  </RouterLink>
                </li>
                <li class="w-full">
                  <RouterLink to="/settings/home-loads-training" class="w-full text-sm" active-class="active">
                    <span class="nav-label">Training</span>
                  </RouterLink>
                </li>
              </ul>
            </details>
          </li>

          <!-- Climate -->
          <li class="w-full">
            <details :open="openGroups.climate">
              <summary
                class="text-sm font-medium"
                :class="{ 'text-primary': isClimateActive }"
                :title="collapsed ? 'Climate' : undefined"
                @click.prevent="onSummaryClick('climate', '/settings/climate-zones')"
              >
                <PhThermometerSimple :size="18" />
                <span class="nav-label">Climate</span>
              </summary>
              <ul class="p-1 w-full">
                <li class="w-full">
                  <RouterLink to="/settings/climate-zones" class="w-full text-sm" active-class="active">
                    <span class="nav-label">Zones</span>
                  </RouterLink>
                </li>
                <li class="w-full">
                  <RouterLink to="/settings/climate-monitors" class="w-full text-sm" active-class="active">
                    <span class="nav-label">Monitors</span>
                  </RouterLink>
                </li>
              </ul>
            </details>
          </li>

          <!-- Mining -->
          <li class="w-full">
            <details :open="openGroups.mining">
              <summary
                class="text-sm font-medium"
                :class="{ 'text-primary': isMiningActive }"
                :title="collapsed ? 'Mining' : undefined"
                @click.prevent="onSummaryClick('mining', '/settings/miners')"
              >
                <PhCpu :size="18" />
                <span class="nav-label">Mining</span>
              </summary>
              <ul class="p-1 w-full">
                <li class="w-full">
                  <RouterLink to="/settings/miners" class="w-full text-sm" active-class="active">
                    <span class="nav-label">Miners</span>
                  </RouterLink>
                </li>
                <li class="w-full">
                  <RouterLink to="/settings/miner-controllers" class="w-full text-sm" active-class="active">
                    <span class="nav-label">Miner Controllers</span>
                  </RouterLink>
                </li>
                <li class="w-full">
                  <RouterLink to="/settings/performance-trackers" class="w-full text-sm" active-class="active">
                    <span class="nav-label">Performance Trackers</span>
                  </RouterLink>
                </li>
              </ul>
            </details>
          </li>
        </ul>

        <!-- System -->
        <p class="eyebrow px-3 mt-4 mb-1">System</p>
        <ul class="menu px-2 w-full gap-0.5">
          <!-- Integrations -->
          <li class="w-full">
            <RouterLink
              to="/settings/external-services"
              class="w-full text-sm font-medium"
              active-class="active"
              :title="collapsed ? 'External Services' : undefined"
            >
              <PhPlug :size="18" />
              <span class="nav-label">External Services</span>
            </RouterLink>
          </li>

          <!-- Notifiers -->
          <li class="w-full">
            <RouterLink
              to="/settings/notifiers"
              class="w-full text-sm font-medium"
              active-class="active"
              :title="collapsed ? 'Notifiers' : undefined"
            >
              <PhBell :size="18" />
              <span class="nav-label">Notifiers</span>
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
.menu summary {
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

/* ---------------------------------------------------------------------------
   Collapsed rail (desktop): show only the icons.
--------------------------------------------------------------------------- */
.is-collapsed .nav-label,
.is-collapsed .eyebrow,
.is-collapsed .brand-name {
  display: none;
}

.is-collapsed .brand {
  justify-content: center;
  padding-left: 0;
}

/* Hide submenus in the rail — clicking a group icon expands the sidebar */
.is-collapsed .menu :where(details > ul) {
  display: none;
}

/* Center the icons and drop the disclosure caret. Force an identical flex
   layout on links and summaries so items with a submenu (rendered as
   <summary>, which otherwise reserves space for the caret) line up with the
   direct-link icons. */
.is-collapsed .menu li > a,
.is-collapsed .menu summary {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 0;
  /* Roomier icon button in the rail */
  padding-inline: 0;
  padding-block: 0.6rem;
}
.is-collapsed .menu summary::after {
  display: none;
}
</style>
