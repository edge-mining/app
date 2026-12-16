export const MinerControllerAdapter = {
  DUMMY: "dummy",
  HOME_ASSISTANT_API: "home_assistant_api",
  PYASIC: "pyasic"
} as const;

export type MinerControllerAdapter = typeof MinerControllerAdapter[keyof typeof MinerControllerAdapter];

export interface MinerControllerConfig {
  [key: string]: any;
}

/** One miner feature provided by a Home Assistant controller, and the entity behind it. */
export interface HomeAssistantFeatureEntity {
  feature_type: string;
  entity_id: string;
  unit: string | null;
}

export interface HomeAssistantControllerFeature {
  value: string;
  label: string;
  description: string;
  /** Entity domain the feature usually lives in. */
  domain: string;
  /** Whether the entity value has a unit of measure. */
  hasUnit: boolean;
  /** Field name used to pick the unit options (e.g. "unit_power" offers W/kW/MW). */
  unitField?: string;
}

/** Features a Home Assistant controller can provide. */
export const HOME_ASSISTANT_CONTROLLER_FEATURES: HomeAssistantControllerFeature[] = [
  {
    value: "power_control",
    label: "Power control",
    description: "Switch that powers the miner on and off (e.g. its smart plug).",
    domain: "switch.",
    hasUnit: false,
  },
  {
    value: "power_status_monitoring",
    label: "Power status",
    description: "Switch telling whether the miner is powered (usually the same as power control).",
    domain: "switch.",
    hasUnit: false,
  },
  {
    value: "power_monitoring",
    label: "Power consumption",
    description: "Sensor with the power drawn by the miner.",
    domain: "sensor.",
    hasUnit: true,
    unitField: "unit_power",
  },
  {
    value: "external_fan_control",
    label: "External fan control",
    description: "Switch or fan entity driving a fan outside the miner.",
    domain: "switch.",
    hasUnit: false,
  },
  {
    value: "fan_speed_external_monitoring",
    label: "External fan speed",
    description: "Sensor with the speed of the external fan.",
    domain: "sensor.",
    hasUnit: true,
  },
  {
    value: "inlet_temperature_monitoring",
    label: "Inlet temperature",
    description: "Sensor with the temperature of the air entering the miner.",
    domain: "sensor.",
    hasUnit: true,
  },
  {
    value: "outlet_temperature_monitoring",
    label: "Outlet temperature",
    description: "Sensor with the temperature of the air leaving the miner.",
    domain: "sensor.",
    hasUnit: true,
  },
];

export interface MinerController {
  id?: string;
  name: string;
  adapter_type: MinerControllerAdapter;
  config?: MinerControllerConfig;
  external_service_id?: string;
}

export interface MinerControllerTestConnectionResult {
  success: boolean;
  message: string;
  details?: unknown;
}

export interface ConfigSchemaProperty {
  type?: string;
  title?: string;
  description?: string;
  default?: any;
  $ref?: string;
  enum?: any[];
  properties?: {
    [key: string]: ConfigSchemaProperty;
  };
  minimum?: number;
  maximum?: number;
  required?: string[];
}

export interface ConfigSchema {
  title: string;
  description: string;
  type: string;
  properties: {
    [key: string]: ConfigSchemaProperty;
  };
  required?: string[];
  $defs?: {
    [key: string]: ConfigSchemaProperty;
  };
}
