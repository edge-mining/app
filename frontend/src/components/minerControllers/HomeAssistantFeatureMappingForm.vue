<script setup lang="ts">
import { computed, ref, watch } from "vue";
import { PhPlus, PhTrash } from "@phosphor-icons/vue";
import type { ExternalServiceEntity } from "../../core/models/externalService";
import type { MinerControllerConfig } from "../../core/models/minerController";
import {
	HOME_ASSISTANT_CONTROLLER_FEATURES,
	type HomeAssistantFeatureEntity,
} from "../../core/models/minerController";
import { ExternalServiceService } from "../../core/services/externalServiceService";
import type { ConfigSchema, ConfigSchemaProperty } from "../../core/utils/configSchema";
import ConfigFieldControl from "../ConfigFieldControl.vue";

const props = defineProps<{
	/** Linked Home Assistant service whose entities are suggested. Empty when not selected yet. */
	externalServiceId?: string;
}>();

const config = defineModel<MinerControllerConfig>({ required: true });

// The configuration is a list of rows, one per feature: { feature_type, entity_id, unit }.
if (!Array.isArray(config.value.features)) {
	config.value = { features: [] };
}

const features = computed<HomeAssistantFeatureEntity[]>(() => config.value.features ?? []);

const featureInfo = (featureType: string) =>
	HOME_ASSISTANT_CONTROLLER_FEATURES.find((f) => f.value === featureType);

const availableFor = (row: HomeAssistantFeatureEntity) =>
	HOME_ASSISTANT_CONTROLLER_FEATURES.filter(
		(f) => f.value === row.feature_type || !features.value.some((m) => m.feature_type === f.value)
	);

const canAdd = computed(() => features.value.length < HOME_ASSISTANT_CONTROLLER_FEATURES.length);

const addRow = () => {
	const next = HOME_ASSISTANT_CONTROLLER_FEATURES.find(
		(f) => !features.value.some((m) => m.feature_type === f.value)
	);
	if (!next) return;
	config.value.features = [...features.value, { feature_type: next.value, entity_id: "", unit: null }];
};

const removeRow = (index: number) => {
	config.value.features = features.value.filter((_, i) => i !== index);
};

const onFeatureChange = (row: HomeAssistantFeatureEntity) => {
	// A new feature starts from a clean entity and unit, in the domain it usually lives in.
	row.entity_id = "";
	row.unit = null;
};

// ── Entity field, rendered with the shared Home Assistant entity control ──

const ENTITY_SCHEMA: ConfigSchema = { properties: {} };

const entityProperty = (row: HomeAssistantFeatureEntity): ConfigSchemaProperty => ({
	type: "string",
	title: "Entity",
	default: featureInfo(row.feature_type)?.domain ?? "sensor.",
});

const unitProperty: ConfigSchemaProperty = { type: "string", title: "Unit" };

const onEntitySelect = (row: HomeAssistantFeatureEntity, entity: ExternalServiceEntity) => {
	if (featureInfo(row.feature_type)?.hasUnit && entity.unit) row.unit = entity.unit;
};

// ── Entity suggestions ──────────────────────────────────────────

const externalServiceService = new ExternalServiceService();
const entities = ref<ExternalServiceEntity[]>([]);
const entitiesError = ref(false);

watch(
	() => props.externalServiceId,
	async (serviceId, _previous, onCleanup) => {
		let stale = false;
		onCleanup(() => (stale = true));

		entities.value = [];
		entitiesError.value = false;
		if (!serviceId) return;

		try {
			const loaded = await externalServiceService.getEntities(serviceId);
			if (!stale) entities.value = loaded;
		} catch (error) {
			if (stale) return;
			console.error("Failed to load external service entities:", error);
			entitiesError.value = true;
		}
	},
	{ immediate: true }
);

const entitiesHint = computed(() => {
	if (props.externalServiceId === "") return "Select a linked service to get entity suggestions.";
	if (entitiesError.value) return "Entity suggestions are unavailable: enter the entity IDs manually.";
	return null;
});
</script>

<template>
	<div class="flex flex-col gap-4">
		<div class="text-sm opacity-70">
			Choose the miner features this controller provides and the Home Assistant entity behind each one.
		</div>
		<div v-if="entitiesHint" class="text-sm italic opacity-70">{{ entitiesHint }}</div>

		<div
			v-for="(row, index) in features"
			:key="index"
			class="flex flex-col gap-2 rounded-lg border border-base-300/60 p-3"
		>
			<div class="flex items-center gap-2">
				<select
					v-model="row.feature_type"
					class="select select-bordered select-sm flex-1"
					@change="onFeatureChange(row)"
				>
					<option v-for="option in availableFor(row)" :key="option.value" :value="option.value">
						{{ option.label }}
					</option>
				</select>
				<button
					type="button"
					class="btn btn-ghost btn-sm btn-square"
					title="Remove feature"
					@click="removeRow(index)"
				>
					<PhTrash :size="16" />
				</button>
			</div>

			<ConfigFieldControl
				v-model="row.entity_id"
				name="entity_id"
				:property="entityProperty(row)"
				:schema="ENTITY_SCHEMA"
				required
				sensor-prefix
				:entities="entities"
				hide-description
				@entity-select="onEntitySelect(row, $event)"
			>
				<template v-if="featureInfo(row.feature_type)?.hasUnit" #addon>
					<ConfigFieldControl
						v-model="row.unit"
						:name="featureInfo(row.feature_type)?.unitField ?? 'unit'"
						:property="unitProperty"
						:schema="ENTITY_SCHEMA"
						hide-label
						hide-description
					/>
				</template>
			</ConfigFieldControl>
			<div class="text-xs opacity-60">{{ featureInfo(row.feature_type)?.description }}</div>
		</div>

		<div v-if="features.length === 0" class="text-sm text-base-content/50 italic text-center py-2">
			No features yet: add at least one.
		</div>

		<button v-if="canAdd" type="button" class="btn btn-outline btn-sm self-start" @click="addRow">
			<PhPlus :size="16" />
			Add feature
		</button>
	</div>
</template>
