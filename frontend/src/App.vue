<script setup lang="ts">
import { ref, defineAsyncComponent, computed, watch, onMounted, onUnmounted } from "vue";
import { useRoute } from "vue-router";
import SidebarMenu from "./components/SidebarMenu.vue";
import TopBar from "./components/TopBar.vue";
import { useAppStore } from "./core/stores/appStore";
import { useWindowSize } from "./core/composables/useWindowSize";
import { PhCheckCircle, PhWarning, PhInfo, PhXCircle } from "@phosphor-icons/vue";

const BottomBar = defineAsyncComponent(() => import("./components/BottomBar.vue"));

const { width } = useWindowSize();
const isWide = computed(() => width.value >= 768); // md breakpoint

// Two independent states:
// - desktop (md+): sidebar is in-flow and pushes content; the toggle collapses
//   it to an icon-only rail (never hidden, never overlapping).
// - mobile: sidebar is an overlay drawer, hidden by default, opened on top of
//   the content with a backdrop and closed by clicking outside.
const desktopCollapsed = ref(false);
const mobileOpen = ref(false);
const sidebarRef = ref<HTMLElement | null>(null);

const route = useRoute();
const appStore = useAppStore();

// Whether the sidebar currently shows its full (expanded) content.
const sidebarExpanded = computed(() =>
  isWide.value ? !desktopCollapsed.value : mobileOpen.value
);

function toggleSidebar() {
  if (isWide.value) desktopCollapsed.value = !desktopCollapsed.value;
  else mobileOpen.value = !mobileOpen.value;
}

// On mobile, navigating closes the overlay so it does not stay on top of content.
watch(
  () => route.fullPath,
  () => {
    if (!isWide.value) mobileOpen.value = false;
  }
);

// On mobile, clicking outside the sidebar closes the overlay. Clicks on the
// toggle button stop propagation (see TopBar) so opening does not re-close.
function onDocumentClick(event: MouseEvent) {
  if (isWide.value || !mobileOpen.value) return;
  if (sidebarRef.value?.contains(event.target as Node)) return;
  mobileOpen.value = false;
}

onMounted(() => document.addEventListener("click", onDocumentClick));
onUnmounted(() => document.removeEventListener("click", onDocumentClick));

const toastIcon = computed(() => {
  switch (appStore.userNotification?.status) {
    case "success": return PhCheckCircle;
    case "warning": return PhWarning;
    case "info": return PhInfo;
    case "error": return PhXCircle;
    default: return PhInfo;
  }
});

const toastClass = computed(() => {
  switch (appStore.userNotification?.status) {
    case "success": return "alert-success";
    case "warning": return "alert-warning";
    case "info": return "alert-info";
    case "error": return "alert-error";
    default: return "alert-info";
  }
});
</script>

<template>
  <div class="flex h-dvh flex-col overflow-hidden bg-base-100">
    <TopBar
      class="relative z-40 flex-shrink-0"
      :show-drawer="sidebarExpanded"
      @toggle-drawer="toggleSidebar"
    />

    <!-- Content area: on desktop the sidebar is in-flow and pushes the content;
         on mobile it overlays as a drawer. -->
    <div class="relative flex flex-1 overflow-hidden">
      <!-- Backdrop (mobile only) -->
      <Transition name="fade">
        <div
          v-if="mobileOpen"
          class="absolute inset-0 z-40 bg-black/60 md:hidden"
          aria-hidden="true"
          @click="mobileOpen = false"
        ></div>
      </Transition>

      <!-- Sidebar: mobile = overlay drawer within the content area (keeps the top
           bar visible and scrolls internally when tall); desktop = static rail -->
      <aside
        ref="sidebarRef"
        class="absolute inset-y-0 left-0 z-50 w-60 flex-shrink-0 overflow-x-hidden overflow-y-auto border-r border-base-300/60 bg-base-100 transition-all duration-300 md:static md:z-auto md:translate-x-0"
        :class="[
          mobileOpen ? 'translate-x-0 shadow-2xl shadow-black/50' : '-translate-x-full',
          desktopCollapsed ? 'md:w-20' : 'md:w-60',
        ]"
      >
        <SidebarMenu
          :collapsed="isWide && desktopCollapsed"
          @expand="desktopCollapsed = false"
        />
      </aside>

      <main class="h-full flex-1 overflow-y-auto p-5 min-w-0">
        <RouterView />
      </main>
    </div>

    <BottomBar />
  </div>

  <!-- Toast Notifications -->
  <div class="toast toast-end toast-bottom z-[60]">
    <Transition name="slide-fade">
      <div v-if="appStore.userNotification" class="alert" :class="toastClass">
        <component :is="toastIcon" :size="20" weight="bold" />
        <span>{{ appStore.userNotification.message }}</span>
      </div>
    </Transition>
  </div>
</template>

<style scoped>
.fade-enter-active,
.fade-leave-active {
  transition: opacity 0.2s ease;
}
.fade-enter-from,
.fade-leave-to {
  opacity: 0;
}

.slide-fade-enter-active {
  transition: all 0.3s ease-out;
}
.slide-fade-leave-active {
  transition: all 0.2s ease-in;
}
.slide-fade-enter-from {
  transform: translateX(20px);
  opacity: 0;
}
.slide-fade-leave-to {
  transform: translateX(20px);
  opacity: 0;
}
</style>
