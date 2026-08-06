import type { Task, NodeInfo, FeatureFlag, WatermarkLevel, RouteMode } from "@shared/protocol";

const BASE = (window as any).electronAPI?.sidecarUrl?.() || "/api";

async function http<T>(path: string, init?: RequestInit): Promise<T> {
  const r = await fetch(BASE + path, {
    headers: { "Content-Type": "application/json" },
    ...init,
  });
  if (!r.ok) {
    const t = await r.text().catch(() => "");
    throw new Error(`${r.status} ${r.statusText}: ${t}`);
  }
  return r.json();
}

export const sidecar = {
  health: () => http<{ status: string }>("/health"),
  listCapabilities: () => http<NodeInfo[]>("/capabilities"),
  estimate: (nodeId: string, params: Record<string, unknown>) =>
    http<{ provider: string; model: string; estimated: number; unit: string; currency: string }>(
      `/capabilities/${nodeId}/estimate`,
      { method: "POST", body: JSON.stringify(params) },
    ),
  submitTask: (body: {
    node_id: string;
    params: Record<string, unknown>;
    route_mode: RouteMode;
    watermark_level?: WatermarkLevel;
    byok_key_ref?: string;
    compliance_token?: string;
  }) => http<{ task: Task }>("/tasks", { method: "POST", body: JSON.stringify(body) }),
  getTask: (id: string) => http<Task>(`/tasks/${id}`),
  listTasks: (status?: string) => http<Task[]>(`/tasks${status ? `?status=${status}` : ""}`),
  cancelTask: (id: string) => http<{ canceled: boolean }>(`/tasks/${id}/cancel`, { method: "POST" }),
  watermarkPolicy: () => http<any>("/compliance/watermark-policy"),
  flags: () => http<FeatureFlag[]>("/compliance/flags"),
  auditRecent: () => http<any[]>("/compliance/audit/recent"),
  storeByok: async (provider: string, apiKey: string) => {
    const e = (window as any).electronAPI;
    if (e?.byokStore) return e.byokStore(provider, apiKey);
    // 浏览器降级：直接 POST Sidecar（仅 dev 用）
    return http<{ byok_key_ref: string }>("/auth/byok", {
      method: "POST", body: JSON.stringify({ provider, api_key: apiKey }),
    });
  },

  // 项目域
  listProjects: () => http<any[]>("/projects"),
  getProject: (id: string) => http<any>(`/projects/${id}`),
  createProject: (body: any) => http<any>("/projects", { method: "POST", body: JSON.stringify(body) }),
  updateProject: (id: string, body: any) =>
    http<any>(`/projects/${id}`, { method: "PATCH", body: JSON.stringify(body) }),
  deleteProject: (id: string) => http<any>(`/projects/${id}`, { method: "DELETE" }),
  getBible: (id: string) => http<any>(`/projects/${id}/bible`),
  setBible: (id: string, content: any) =>
    http<any>(`/projects/${id}/bible`, { method: "PUT", body: JSON.stringify({ content }) }),
  listArtifacts: (id: string) => http<any[]>(`/projects/${id}/artifacts`),
  getArtifact: (id: string, step: string, episode = 0) =>
    http<any>(`/projects/${id}/artifacts/${step}?episode_index=${episode}`),

  // 流水线
  runPipeline: (body: any) =>
    http<any>("/pipelines/run", { method: "POST", body: JSON.stringify(body) }),
  runStep: (body: any) =>
    http<any>("/pipelines/step", { method: "POST", body: JSON.stringify(body) }),
  getPipelineRun: (runId: string) => http<any>(`/pipelines/${runId}`),
  runImageExecutor: (body: any) =>
    http<any>("/pipelines/executor/image", { method: "POST", body: JSON.stringify(body) }),
  runVideoExecutor: (body: any) =>
    http<any>("/pipelines/executor/video", { method: "POST", body: JSON.stringify(body) }),

  // 本地运行时（M4）
  probe: () => http<any>("/local/probe"),

  // 多平台发布 Key（M5.5 K04）
  storePublishKey: (provider: string, apiKey: string) =>
    http<{ publish_key_ref: string; provider: string }>("/publish-keys", {
      method: "POST", body: JSON.stringify({ provider, api_key: apiKey }),
    }),
  publishProviders: () => http<{ supported_providers: string[] }>("/publish-keys/providers"),
};