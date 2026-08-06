import { defineStore } from "pinia";
import { ref } from "vue";
import { sidecar } from "@/api/sidecar";
import type { Task, RouteMode, WatermarkLevel } from "@shared/protocol";

export const useTaskStore = defineStore("task", () => {
  const tasks = ref<Task[]>([]);
  const submitting = ref(false);
  const lastError = ref<string | null>(null);

  async function refresh(status?: string) {
    tasks.value = await sidecar.listTasks(status as any);
  }

  async function submit(opts: {
    nodeId: string;
    params: Record<string, unknown>;
    routeMode: RouteMode;
    watermarkLevel?: WatermarkLevel;
    byokKeyRef?: string;
  }) {
    submitting.value = true; lastError.value = null;
    try {
      const r = await sidecar.submitTask({
        node_id: opts.nodeId,
        params: opts.params,
        route_mode: opts.routeMode,
        watermark_level: opts.watermarkLevel || "standard",
        byok_key_ref: opts.byokKeyRef,
      });
      tasks.value.unshift(r.task);
      return r.task;
    } catch (e: any) {
      lastError.value = e.message;
      throw e;
    } finally {
      submitting.value = false;
    }
  }

  async function pollUntilDone(taskId: string, onProgress?: (t: Task) => void) {
    for (let i = 0; i < 200; i++) {
      const t = await sidecar.getTask(taskId);
      onProgress?.(t);
      if (t.status === "success" || t.status === "failed" || t.status === "canceled") return t;
      await new Promise((r) => setTimeout(r, 500));
    }
    throw new Error("轮询超时");
  }

  return { tasks, submitting, lastError, refresh, submit, pollUntilDone };
});