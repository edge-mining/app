import { MinerFeatureType } from "./miner";

// Values matching the backend automation domain

export type MinerAction = "start" | "stop" | "pause" | "resume" | "power_on" | "power_off";
export type HookPhase = "before" | "after";
export type HookOriginFilter = "any" | "manual" | "automatic";
export type HookStepType = "feature_command" | "notify" | "wait" | "wait_until";
export type FailurePolicy = "continue" | "abort_action";
export type FeatureCommand = "external_fan_on" | "external_fan_off" | "external_fan_speed";
export type HookReading = "inlet_temperature" | "outlet_temperature" | "external_fan_speed" | "power";
export type ComparisonOperator = "lt" | "lte" | "gt" | "gte";
export type StepOutcomeStatus = "done" | "skipped" | "failed";

/** The longest the steps run before an action can take, in seconds. */
export const MAX_BEFORE_ACTION_SECONDS = 600;

export interface HookTrigger {
  actions: MinerAction[];
  phase: HookPhase;
  origin: HookOriginFilter;
  optimization_unit_id?: string | null;
  policy_id?: string | null;
}

export interface HookStep {
  type: HookStepType;
  delay_seconds: number;
  on_failure: FailurePolicy;
  command?: FeatureCommand | null;
  speed_percent?: number | null;
  skip_if_shared_in_use?: boolean;
  notifier_id?: string | null;
  message?: string | null;
  wait_seconds?: number | null;
  reading?: HookReading | null;
  operator?: ComparisonOperator | null;
  threshold?: number | null;
  timeout_seconds?: number | null;
  poll_interval_seconds?: number;
}

export interface HookStepOutcome {
  index: number;
  type: HookStepType;
  status: StepOutcomeStatus;
  message: string;
}

export interface HookExecutionReport {
  hook_id: string;
  hook_name: string;
  phase: HookPhase;
  outcomes: HookStepOutcome[];
  aborted: boolean;
  abort_reason?: string | null;
  cancelled: boolean;
  dry_run: boolean;
  success: boolean;
}

export interface HookRun {
  ran_at: string;
  action: MinerAction;
  origin_type: "manual" | "optimization";
  report: HookExecutionReport;
}

export interface MinerActionHookInput {
  name: string;
  enabled: boolean;
  trigger: HookTrigger;
  steps: HookStep[];
}

export interface MinerActionHook extends MinerActionHookInput {
  id: string;
  miner_id: string;
  last_run?: HookRun | null;
}

// --- Labels ---

export const ACTION_OPTIONS: { value: MinerAction; label: string }[] = [
  { value: "start", label: "Start" },
  { value: "stop", label: "Stop" },
  { value: "pause", label: "Pause mining" },
  { value: "resume", label: "Resume mining" },
  { value: "power_on", label: "Power on" },
  { value: "power_off", label: "Power off" },
];

export const ORIGIN_OPTIONS: { value: HookOriginFilter; label: string }[] = [
  { value: "any", label: "Manual and automatic" },
  { value: "manual", label: "Manual only" },
  { value: "automatic", label: "Automatic only" },
];

export const STEP_TYPE_OPTIONS: { value: HookStepType; label: string }[] = [
  { value: "feature_command", label: "External fan" },
  { value: "notify", label: "Notification" },
  { value: "wait", label: "Wait" },
  { value: "wait_until", label: "Wait until" },
];

export const COMMAND_OPTIONS: { value: FeatureCommand; label: string }[] = [
  { value: "external_fan_on", label: "Turn on" },
  { value: "external_fan_off", label: "Turn off" },
  { value: "external_fan_speed", label: "Set speed" },
];

export const READING_OPTIONS: { value: HookReading; label: string; feature: MinerFeatureType }[] = [
  { value: "outlet_temperature", label: "Outlet temperature", feature: MinerFeatureType.OUTLET_TEMPERATURE_MONITORING },
  { value: "inlet_temperature", label: "Inlet temperature", feature: MinerFeatureType.INLET_TEMPERATURE_MONITORING },
  { value: "external_fan_speed", label: "External fan speed", feature: MinerFeatureType.FAN_SPEED_EXTERNAL_MONITORING },
  { value: "power", label: "Power", feature: MinerFeatureType.POWER_MONITORING },
];

export const OPERATOR_OPTIONS: { value: ComparisonOperator; label: string }[] = [
  { value: "lt", label: "<" },
  { value: "lte", label: "≤" },
  { value: "gt", label: ">" },
  { value: "gte", label: "≥" },
];

function labelOf<T extends string>(options: { value: T; label: string }[], value?: T | null): string {
  return options.find((o) => o.value === value)?.label ?? String(value ?? "");
}

export function actionLabel(action: MinerAction): string {
  return labelOf(ACTION_OPTIONS, action);
}

export function formatSeconds(seconds: number): string {
  if (seconds >= 60 && seconds % 60 === 0) return `${seconds / 60} min`;
  if (seconds > 60) return `${Math.floor(seconds / 60)} min ${Math.round(seconds % 60)} s`;
  return `${seconds} s`;
}

// --- Helpers ---

export function newStep(type: HookStepType): HookStep {
  const step: HookStep = { type, delay_seconds: 0, on_failure: "continue" };
  if (type === "feature_command") {
    step.command = "external_fan_on";
    step.skip_if_shared_in_use = false;
  } else if (type === "notify") {
    step.message = "{miner}: {action}";
  } else if (type === "wait") {
    step.wait_seconds = 30;
  } else {
    step.reading = "outlet_temperature";
    step.operator = "lt";
    step.threshold = 40;
    step.timeout_seconds = 300;
    step.poll_interval_seconds = 10;
  }
  return step;
}

/** The step with only the fields of its type, as the backend expects it. */
export function cleanStep(step: HookStep): HookStep {
  const clean: HookStep = { type: step.type, delay_seconds: step.delay_seconds || 0, on_failure: step.on_failure };
  if (step.type === "feature_command") {
    clean.command = step.command;
    if (step.command === "external_fan_speed") clean.speed_percent = step.speed_percent;
    clean.skip_if_shared_in_use = step.command === "external_fan_off" && !!step.skip_if_shared_in_use;
  } else if (step.type === "notify") {
    clean.notifier_id = step.notifier_id;
    clean.message = step.message;
  } else if (step.type === "wait") {
    clean.wait_seconds = step.wait_seconds;
  } else {
    clean.reading = step.reading;
    clean.operator = step.operator;
    clean.threshold = step.threshold;
    clean.timeout_seconds = step.timeout_seconds;
    clean.poll_interval_seconds = step.poll_interval_seconds ?? 10;
  }
  return clean;
}

/** The miner feature a step needs, if any. */
export function requiredFeature(step: HookStep): MinerFeatureType | null {
  if (step.type === "feature_command") return MinerFeatureType.EXTERNAL_FAN_CONTROL;
  if (step.type === "wait_until") return READING_OPTIONS.find((r) => r.value === step.reading)?.feature ?? null;
  return null;
}

/** The longest a step can take, including its delay. */
export function stepMaxSeconds(step: HookStep): number {
  let seconds = step.delay_seconds || 0;
  if (step.type === "wait") seconds += step.wait_seconds || 0;
  if (step.type === "wait_until") seconds += step.timeout_seconds || 0;
  return seconds;
}

export function describeStep(step: HookStep, notifierName?: (id: string) => string | undefined): string {
  let text: string;
  if (step.type === "feature_command") {
    if (step.command === "external_fan_speed") text = `set the external fan to ${step.speed_percent ?? "?"}%`;
    else text = `turn the external fan ${step.command === "external_fan_on" ? "on" : "off"}`;
    if (step.skip_if_shared_in_use) text += " (unless shared and in use)";
  } else if (step.type === "notify") {
    const name = step.notifier_id ? notifierName?.(step.notifier_id) : undefined;
    text = `notify${name ? ` via ${name}` : ""}`;
  } else if (step.type === "wait") {
    text = `wait ${formatSeconds(step.wait_seconds || 0)}`;
  } else {
    const reading = labelOf(READING_OPTIONS, step.reading).toLowerCase();
    text = `wait until ${reading} ${labelOf(OPERATOR_OPTIONS, step.operator)} ${step.threshold ?? "?"}`;
  }
  if (step.delay_seconds) text = `after ${formatSeconds(step.delay_seconds)}, ${text}`;
  return text;
}

export function describeTrigger(trigger: HookTrigger): string {
  const phase = trigger.phase === "before" ? "Before" : "After";
  const actions = trigger.actions.map((a) => actionLabel(a).toLowerCase()).join(", ");
  const origin = labelOf(ORIGIN_OPTIONS, trigger.origin).toLowerCase();
  return `${phase} ${actions || "no action"}, ${origin}`;
}

/** Whether the last run of a hook went wrong. */
export function lastRunFailed(hook: MinerActionHook): boolean {
  return !!hook.last_run && !hook.last_run.report.success;
}
