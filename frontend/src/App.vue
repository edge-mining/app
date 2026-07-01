<script setup lang="ts">
import { ref, defineAsyncComponent, computed, watch } from "vue";
import { useRoute } from "vue-router";
import SidebarMenu from "./components/SidebarMenu.vue";
import TopBar from "./components/TopBar.vue";
import { useAppStore } from "./core/stores/appStore";
import { PhCheckCircle, PhWarning, PhInfo, PhXCircle } from "@phosphor-icons/vue";

const BottomBar = defineAsyncComponent(() => import("./components/BottomBar.vue"));

const desktopQuery = "(min-width: 768px)";
const isDesktop = () =>
  typeof window !== "undefined" && window.matchMedia(desktopQuery).matches;

// Sidebar is an overlay: open by default on desktop, hidden on mobile.
const showDrawer = ref(isDesktop());
const route = useRoute();
const appStore = useAppStore();

// On mobile, navigating closes the overlay so it does not stay on top of content.
watch(
  () => route.fullPath,
  () => {
    if (!isDesktop()) showDrawer.value = false;
  }
);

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
  <div class="flex h-screen flex-col overflow-hidden bg-base-100">
    <TopBar
      class="relative z-40 flex-shrink-0"
      :show-drawer="showDrawer"
      @toggle-drawer="showDrawer = !showDrawer"
    />

    <!-- Content area: sidebar overlays on top, main keeps full width -->
    <div class="relative flex-1 overflow-hidden">
      <!-- Backdrop (mobile only) -->
      <Transition name="fade">
        <div
          v-if="showDrawer"
          class="absolute inset-0 z-40 bg-black/60 md:hidden"
          aria-hidden="true"
          @click="showDrawer = false"
        ></div>
      </Transition>

      <!-- Sidebar overlay -->
      <Transition name="sidebar-slide">
        <aside
          v-show="showDrawer"
          class="absolute inset-y-0 left-0 z-50 w-60 overflow-y-auto border-r border-base-300/60 bg-base-100 shadow-2xl shadow-black/50"
        >
          <SidebarMenu />
        </aside>
      </Transition>

      <main class="h-full overflow-y-auto p-5">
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
.sidebar-slide-enter-active,
.sidebar-slide-leave-active {
  transition: transform 0.25s ease;
}
.sidebar-slide-enter-from,
.sidebar-slide-leave-to {
  transform: translateX(-100%);
}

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
