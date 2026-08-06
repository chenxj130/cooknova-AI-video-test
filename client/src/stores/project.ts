import { defineStore } from "pinia";
import { ref } from "vue";
import { sidecar } from "@/api/sidecar";
import type { RouteMode, WatermarkLevel } from "@shared/protocol";

export const useProjectStore = defineStore("project", () => {
  const projects = ref<any[]>([]);
  const current = ref<any | null>(null);
  const bible = ref<any>({});
  const artifacts = ref<any[]>([]);
  const runStatus = ref<any | null>(null);
  const submitting = ref(false);

  async function refresh() {
    projects.value = await sidecar.listProjects();
  }

  async function loadProject(pid: string) {
    current.value = await sidecar.getProject(pid);
    bible.value = await sidecar.getBible(pid);
    artifacts.value = await sidecar.listArtifacts(pid);
  }

  async function createProject(body: any) {
    submitting.value = true;
    try {
      const p = await sidecar.createProject(body);
      await refresh();
      return p;
    } finally { submitting.value = false; }
  }

  async function saveBible(content: any) {
    if (!current.value) return;
    bible.value = await sidecar.setBible(current.value.id, content);
  }

  async function runPipeline(opts: {
    routeMode: RouteMode;
    watermarkLevel: WatermarkLevel;
    byokKeyRef?: string;
    episodeIndex?: number;
  }) {
    if (!current.value) return;
    submitting.value = true;
    try {
      const r = await sidecar.runPipeline({
        project_id: current.value.id,
        route_mode: opts.routeMode,
        watermark_level: opts.watermarkLevel,
        byok_key_ref: opts.byokKeyRef,
        episode_index: opts.episodeIndex ?? 0,
      });
      runStatus.value = r;
      // 轮询 run 状态
      for (let i = 0; i < 300; i++) {
        await new Promise((r) => setTimeout(r, 1000));
        try {
          const s = await sidecar.getPipelineRun(r.run_id);
          runStatus.value = { ...r, ...s };
          if (s.status === "success" || s.status === "failed") break;
        } catch { /* 忽略轮询错误 */ }
      }
      // 重新拉取产物
      artifacts.value = await sidecar.listArtifacts(current.value.id);
    } finally { submitting.value = false; }
  }

  async function rerunStep(opts: {
    stepName: string;
    routeMode: RouteMode;
    watermarkLevel: WatermarkLevel;
    byokKeyRef?: string;
  }) {
    if (!current.value) return;
    submitting.value = true;
    try {
      await sidecar.runStep({
        project_id: current.value.id,
        step_name: opts.stepName,
        route_mode: opts.routeMode,
        watermark_level: opts.watermarkLevel,
        byok_key_ref: opts.byokKeyRef,
      });
      artifacts.value = await sidecar.listArtifacts(current.value.id);
    } finally { submitting.value = false; }
  }

  async function runExecutor(name: string, opts: {
    routeMode: RouteMode;
    watermarkLevel: WatermarkLevel;
    byokKeyRef?: string;
  }) {
    if (!current.value) return;
    submitting.value = true;
    try {
      if (name === "keyframe_images") {
        await sidecar.runImageExecutor({
          project_id: current.value.id,
          route_mode: opts.routeMode,
          watermark_level: opts.watermarkLevel,
          byok_key_ref: opts.byokKeyRef,
          episode_index: 0,
        });
      } else if (name === "video_clips") {
        await sidecar.runVideoExecutor({
          project_id: current.value.id,
          route_mode: opts.routeMode,
          watermark_level: opts.watermarkLevel,
          byok_key_ref: opts.byokKeyRef,
          episode_index: 0,
        });
      }
      artifacts.value = await sidecar.listArtifacts(current.value.id);
    } finally { submitting.value = false; }
  }

  return {
    projects, current, bible, artifacts, runStatus, submitting,
    refresh, loadProject, createProject, saveBible, runPipeline, rerunStep,
  };
});