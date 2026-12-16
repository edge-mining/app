<script setup lang="ts">
import type { MinerControllerConfig } from "../../core/models/minerController";
import { MinerControllerAdapter } from "../../core/models/minerController";
import ConfigSchemaForm from "../ConfigSchemaForm.vue";
import HomeAssistantFeatureMappingForm from "./HomeAssistantFeatureMappingForm.vue";

defineProps<{
	adapterType: string;
	externalServiceId?: string;
}>();

const config = defineModel<MinerControllerConfig>({ required: true });
</script>

<template>
	<!-- The Home Assistant controller is configured as a list of feature -> entity rows. -->
	<HomeAssistantFeatureMappingForm
		v-if="adapterType === MinerControllerAdapter.HOME_ASSISTANT_API"
		v-model="config"
		:external-service-id="externalServiceId"
	/>
	<ConfigSchemaForm
		v-else
		v-model="config"
		:adapter-type="adapterType"
		config-endpoint="miner-controllers"
		:external-service-id="externalServiceId"
	/>
</template>
