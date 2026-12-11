<script setup lang="ts">
import { ref, computed, onBeforeUnmount } from "vue";
import { PhHash } from "@phosphor-icons/vue";

const props = withDefaults(defineProps<{
  id: string | number;
  /** Preferred side; the tooltip is teleported to body so it never gets clipped */
  tooltipPosition?: "tooltip-top" | "tooltip-bottom" | "tooltip-left" | "tooltip-right";
}>(), {
  tooltipPosition: "tooltip-top",
});

const idCopied = ref(false);
const show = ref(false);
const hovering = ref(false);
const triggerRef = ref<HTMLElement | null>(null);
const tipStyle = ref<Record<string, string>>({});
let flashTimer: ReturnType<typeof setTimeout> | undefined;

const tipText = computed(() => (idCopied.value ? "Copied!" : `ID: ${props.id}`));
const placeBottom = computed(() => props.tooltipPosition === "tooltip-bottom");

function updatePosition() {
  const el = triggerRef.value;
  if (!el) return;
  const r = el.getBoundingClientRect();
  const cx = r.left + r.width / 2;
  if (placeBottom.value) {
    tipStyle.value = {
      position: "fixed",
      left: `${cx}px`,
      top: `${r.bottom + 8}px`,
      transform: "translate(-50%, 0)",
    };
  } else {
    tipStyle.value = {
      position: "fixed",
      left: `${cx}px`,
      top: `${r.top - 8}px`,
      transform: "translate(-50%, -100%)",
    };
  }
}

function openTip() {
  updatePosition();
  show.value = true;
  window.addEventListener("scroll", updatePosition, true);
  window.addEventListener("resize", updatePosition);
}

function detachListeners() {
  window.removeEventListener("scroll", updatePosition, true);
  window.removeEventListener("resize", updatePosition);
}

function onEnter() {
  hovering.value = true;
  openTip();
}

function onLeave() {
  hovering.value = false;
  // Keep the "Copied!" flash visible until its timer ends
  if (idCopied.value) return;
  show.value = false;
  detachListeners();
}

onBeforeUnmount(() => {
  if (flashTimer) clearTimeout(flashTimer);
  detachListeners();
});

async function copyId() {
  if (!props.id) return;
  const text = String(props.id);
  try {
    if (navigator.clipboard?.writeText) {
      await navigator.clipboard.writeText(text);
    } else {
      throw new Error("clipboard unavailable");
    }
  } catch {
    try {
      const el = document.createElement("textarea");
      el.value = text;
      el.style.position = "fixed";
      el.style.opacity = "0";
      document.body.appendChild(el);
      el.select();
      document.execCommand("copy");
      document.body.removeChild(el);
    } catch {
      /* best effort */
    }
  }
  // Always surface the feedback, regardless of the copy path/outcome and even
  // on touch (no hover), by forcing the tooltip open for the flash duration.
  idCopied.value = true;
  openTip();
  if (flashTimer) clearTimeout(flashTimer);
  flashTimer = setTimeout(() => {
    idCopied.value = false;
    if (!hovering.value) {
      show.value = false;
      detachListeners();
    }
  }, 1500);
}
</script>

<template>
  <button
    ref="triggerRef"
    type="button"
    class="text-xs opacity-50 hover:opacity-100 transition-opacity flex items-center gap-0.5"
    @mouseenter="onEnter"
    @mouseleave="onLeave"
    @focus="onEnter"
    @blur="onLeave"
    @click="copyId"
  >
    <PhHash :size="12" />
    <span class="font-mono small text-left">{{ String(id).split('-')[0] }}</span>
  </button>

  <Teleport to="body">
    <div
      v-if="show"
      class="pointer-events-none z-[1100] whitespace-nowrap rounded-field border border-base-300/60 bg-neutral px-2 py-1 text-xs text-neutral-content shadow-lg"
      :style="tipStyle"
    >
      {{ tipText }}
    </div>
  </Teleport>
</template>
