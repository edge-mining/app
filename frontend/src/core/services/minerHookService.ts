import { BaseService } from "./baseService";
import type {
  HookExecutionReport,
  MinerAction,
  MinerActionHook,
  MinerActionHookInput,
} from "../models/minerHook";

export class MinerHookService extends BaseService {
  getAllHooks(): Promise<MinerActionHook[]> {
    return this.get<MinerActionHook[]>("/miner-hooks").getData();
  }

  getMinerHooks(minerId: string): Promise<MinerActionHook[]> {
    return this.get<MinerActionHook[]>(`/miners/${minerId}/hooks`).getData();
  }

  addHook(minerId: string, hook: MinerActionHookInput): Promise<MinerActionHook> {
    return this.post<MinerActionHook>(`/miners/${minerId}/hooks`, hook).getData();
  }

  updateHook(hookId: string, hook: MinerActionHookInput): Promise<MinerActionHook> {
    return this.put<MinerActionHook>(`/miner-hooks/${hookId}`, hook).getData();
  }

  deleteHook(hookId: string): Promise<MinerActionHook> {
    return this.delete<MinerActionHook>(`/miner-hooks/${hookId}`).getData();
  }

  dryRun(hookId: string, action?: MinerAction): Promise<HookExecutionReport> {
    const query = action ? `?action=${action}` : "";
    return this.post<HookExecutionReport>(`/miner-hooks/${hookId}/dry-run${query}`, {}).getData();
  }
}
