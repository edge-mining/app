<script setup lang="ts">
/**
 * EdgeToggle — brand toggle switch that replaces the DaisyUI `.toggle`.
 * Both the track and the sliding knob carry the 45° Edge chamfer (top-left +
 * bottom-right) via clip-path, so the motif renders identically on all
 * browsers. Keeps native checkbox semantics via a visually-hidden input, so it
 * works with v-model and, when an optional label is provided, clicking the text
 * toggles it too.
 */
withDefaults(
  defineProps<{
    modelValue: boolean;
    size?: "xs" | "sm" | "md";
    color?: "primary" | "secondary" | "accent" | "success" | "warning" | "error" | "info";
    disabled?: boolean;
    title?: string;
  }>(),
  {
    size: "md",
    color: "primary",
    disabled: false,
  }
);

const emit = defineEmits<{ "update:modelValue": [boolean] }>();

function onChange(event: Event) {
  emit("update:modelValue", (event.target as HTMLInputElement).checked);
}
</script>

<template>
  <label
    class="edge-toggle"
    :class="[`edge-toggle-${size}`, `edge-toggle-${color}`, { 'is-on': modelValue, 'is-disabled': disabled }]"
    :title="title"
  >
    <input
      type="checkbox"
      class="edge-toggle-input"
      :checked="modelValue"
      :disabled="disabled"
      @change="onChange"
    />
    <span class="edge-toggle-track">
      <span class="edge-toggle-knob"></span>
    </span>
    <span v-if="$slots.default" class="edge-toggle-text"><slot /></span>
  </label>
</template>

<style scoped>
.edge-toggle {
  display: inline-flex;
  align-items: center;
  gap: 0.5rem;
  cursor: pointer;
  user-select: none;
}
.edge-toggle.is-disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

/* Visually hidden but still focusable/labelable */
.edge-toggle-input {
  position: absolute;
  width: 1px;
  height: 1px;
  padding: 0;
  margin: -1px;
  overflow: hidden;
  clip: rect(0 0 0 0);
  white-space: nowrap;
  border: 0;
}

.edge-toggle-track {
  position: relative;
  display: inline-block;
  flex-shrink: 0;
  width: var(--tw);
  height: var(--th);
  background-color: var(--color-base-300);
  transition: background-color 0.2s ease;
  clip-path: polygon(
    var(--tb) 0,
    100% 0,
    100% calc(100% - var(--tb)),
    calc(100% - var(--tb)) 100%,
    0 100%,
    0 var(--tb)
  );
}

.edge-toggle-knob {
  position: absolute;
  top: var(--pad);
  left: var(--pad);
  width: var(--ks);
  height: var(--ks);
  background-color: var(--color-base-content);
  transition: transform 0.2s ease, background-color 0.2s ease;
  clip-path: polygon(
    var(--kb) 0,
    100% 0,
    100% calc(100% - var(--kb)),
    calc(100% - var(--kb)) 100%,
    0 100%,
    0 var(--kb)
  );
}

.edge-toggle.is-on .edge-toggle-track {
  background-color: var(--toggle-color);
}
.edge-toggle.is-on .edge-toggle-knob {
  background-color: var(--color-base-100);
  transform: translateX(calc(var(--tw) - var(--ks) - var(--pad) * 2));
}

.edge-toggle-text {
  font-size: 0.875rem;
}

/* Focus ring */
.edge-toggle-input:focus-visible + .edge-toggle-track {
  outline: 2px solid var(--toggle-color);
  outline-offset: 2px;
}

/* Sizes (pad = (track height - knob) / 2 keeps the knob centered) */
.edge-toggle-md {
  --tw: 2.75rem;
  --th: 1.5rem;
  --ks: 1.1rem;
  --pad: 0.2rem;
  --tb: 0.3rem;
  --kb: 0.22rem;
}
.edge-toggle-sm {
  --tw: 2.25rem;
  --th: 1.25rem;
  --ks: 0.9rem;
  --pad: 0.175rem;
  --tb: 0.26rem;
  --kb: 0.2rem;
}
.edge-toggle-xs {
  --tw: 1.75rem;
  --th: 1rem;
  --ks: 0.7rem;
  --pad: 0.15rem;
  --tb: 0.22rem;
  --kb: 0.16rem;
}

/* Colors */
.edge-toggle-primary {
  --toggle-color: var(--color-primary);
}
.edge-toggle-secondary {
  --toggle-color: var(--color-secondary);
}
.edge-toggle-accent {
  --toggle-color: var(--color-accent);
}
.edge-toggle-success {
  --toggle-color: var(--color-success);
}
.edge-toggle-warning {
  --toggle-color: var(--color-warning);
}
.edge-toggle-error {
  --toggle-color: var(--color-error);
}
.edge-toggle-info {
  --toggle-color: var(--color-info);
}
</style>
