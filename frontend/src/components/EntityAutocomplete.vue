<script setup lang="ts">
import { computed, nextTick, ref, useId } from "vue";
import type { ExternalServiceEntity } from "../core/models/externalService";

/** Upper bound on rendered options: Home Assistant can expose thousands of entities. */
const MAX_OPTIONS = 100;

const props = withDefaults(
	defineProps<{
		/** Suggested entities. When empty this behaves as a plain text input. */
		entities?: ExternalServiceEntity[];
		required?: boolean;
		label?: string;
	}>(),
	{ entities: () => [], required: false, label: undefined }
);

const emit = defineEmits<{ select: [entity: ExternalServiceEntity] }>();

/** The typed text (entity object id, without its domain). */
const text = defineModel<string>({ required: true });

const listId = useId();
const listRef = ref<HTMLElement | null>(null);
const isOpen = ref(false);
const activeIndex = ref(-1);
// Null until the user types, so that focusing a prefilled field lists everything.
const query = ref<string | null>(null);

const matches = computed(() => {
	const words = (query.value ?? "").toLowerCase().split(/\s+/).filter(Boolean);
	if (!words.length) return props.entities;
	return props.entities.filter((entity) => {
		const haystack = `${entity.name} ${entity.entity_id}`.toLowerCase();
		return words.every((word) => haystack.includes(word));
	});
});
const options = computed(() => matches.value.slice(0, MAX_OPTIONS));
const hiddenCount = computed(() => matches.value.length - options.value.length);
const showList = computed(() => isOpen.value && options.value.length > 0);

const open = () => {
	if (isOpen.value) return;
	query.value = null;
	activeIndex.value = -1;
	isOpen.value = true;
	// Keep the list visible inside scrollable modals.
	nextTick(() => listRef.value?.scrollIntoView({ block: "nearest" }));
};

const close = () => {
	isOpen.value = false;
};

const onInput = (event: Event) => {
	const typed = (event.target as HTMLInputElement).value;
	text.value = typed;
	open();
	query.value = typed;
	activeIndex.value = -1;
};

const choose = (entity: ExternalServiceEntity) => {
	emit("select", entity);
	close();
};

const move = (step: number) => {
	if (!showList.value) {
		open();
		return;
	}
	const count = options.value.length;
	activeIndex.value =
		activeIndex.value < 0 && step < 0
			? count - 1
			: (activeIndex.value + step + count) % count;
	nextTick(() =>
		document
			.getElementById(`${listId}-${activeIndex.value}`)
			?.scrollIntoView({ block: "nearest" })
	);
};

const onEnter = (event: KeyboardEvent) => {
	if (!showList.value) return;
	// Do not submit the surrounding form while the list is open.
	event.preventDefault();
	const active = options.value[activeIndex.value];
	if (active) choose(active);
	else close();
};

const onEscape = (event: KeyboardEvent) => {
	if (!showList.value) return;
	event.preventDefault();
	event.stopPropagation();
	close();
};
</script>

<template>
	<div class="relative">
		<div class="join w-full">
			<!-- Controls joined before the input (e.g. the domain select) -->
			<slot />
			<input
				:value="text"
				type="text"
				placeholder="entity_id"
				autocomplete="off"
				role="combobox"
				aria-autocomplete="list"
				:aria-label="label"
				:aria-expanded="showList"
				:aria-controls="listId"
				:aria-activedescendant="showList && activeIndex >= 0 ? `${listId}-${activeIndex}` : undefined"
				:required="required"
				class="input input-bordered input-sm join-item flex-1"
				@input="onInput"
				@focus="open"
				@click="open"
				@blur="close"
				@keydown.down.prevent="move(1)"
				@keydown.up.prevent="move(-1)"
				@keydown.enter="onEnter"
				@keydown.esc="onEscape"
			/>
		</div>

		<!-- mousedown.prevent keeps the focus on the input while picking an option -->
		<div
			v-if="showList"
			ref="listRef"
			class="absolute left-0 right-0 top-full z-20 mt-1 max-h-60 overflow-y-auto rounded-box border border-base-300 bg-base-100 p-1 shadow-lg"
			@mousedown.prevent
		>
			<ul :id="listId" role="listbox">
				<li
					v-for="(entity, index) in options"
					:id="`${listId}-${index}`"
					:key="entity.entity_id"
					role="option"
					:aria-selected="index === activeIndex"
					class="flex cursor-pointer items-center justify-between gap-3 rounded-lg px-3 py-1.5 hover:bg-base-300/60"
					:class="{ 'bg-base-300': index === activeIndex }"
					@click="choose(entity)"
				>
					<span class="min-w-0">
						<span class="block truncate text-sm">{{ entity.name }}</span>
						<span class="block truncate text-xs opacity-60">{{ entity.entity_id }}</span>
					</span>
					<span v-if="entity.unit" class="shrink-0 text-xs opacity-60">{{ entity.unit }}</span>
				</li>
			</ul>
			<div v-if="hiddenCount > 0" class="px-3 py-1.5 text-xs italic opacity-60">
				{{ hiddenCount }} more, keep typing to narrow the list
			</div>
		</div>
	</div>
</template>
