<template>
  <div>
    <div class="card">
      <h2>{{ t('local.title') }}</h2>
      <p class="muted">{{ t('local.intro') }}</p>

      <el-descriptions :column="3" border size="small" v-if="probe">
        <el-descriptions-item :label="t('local.os')">{{ probe.os }}</el-descriptions-item>
        <el-descriptions-item :label="t('local.cpu_arch')">{{ probe.cpu_arch }}</el-descriptions-item>
        <el-descriptions-item :label="t('local.gpu')">{{ probe.gpu_name || t('local.none') }}</el-descriptions-item>
        <el-descriptions-item :label="t('local.vram')">{{ probe.vram_gb ? probe.vram_gb.toFixed(1) + ' GB' : t('local.none') }}</el-descriptions-item>
        <el-descriptions-item :label="t('local.cuda')">{{ probe.has_cuda ? '✅' : t('local.none') }}</el-descriptions-item>
        <el-descriptions-item :label="t('local.mps')">{{ probe.has_mps ? '✅' : t('local.none') }}</el-descriptions-item>
        <el-descriptions-item :label="t('local.ffmpeg')">{{ probe.has_ffmpeg ? '✅' : '❌' }}</el-descriptions-item>
        <el-descriptions-item :label="t('local.python')">{{ probe.python_version }}</el-descriptions-item>
      </el-descriptions>
    </div>

    <div class="card">
      <h3>{{ t('local.skill_matrix_title') }}</h3>
      <p class="muted">{{ t('local.skill_matrix_desc') }}</p>
      <el-table :data="skillsRows" stripe size="small">
        <el-table-column :label="t('local.skill_name')" prop="label" />
        <el-table-column :label="t('local.local_available')">
          <template #default="{ row }">
            <el-tag :type="row.local ? 'success' : 'info'" size="small">
              {{ row.local ? t('local.available') : t('local.route_cloud') }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column :label="t('local.note')" prop="note" />
      </el-table>
    </div>

    <div class="card">
      <h3>{{ t('local.media_kit_title') }}</h3>
      <el-form label-width="100px">
        <el-form-item :label="t('local.op')">
          <el-select v-model="form.op" style="width: 200px">
            <el-option :label="t('local.op_extract')" value="extract_audio" />
            <el-option :label="t('local.op_slice')" value="slice" />
            <el-option :label="t('local.op_transcode')" value="transcode" />
          </el-select>
        </el-form-item>
        <el-form-item :label="t('local.input_path')">
          <el-input v-model="form.input" :placeholder="t('local.input_placeholder')" />
        </el-form-item>
        <el-form-item v-if="form.op === 'slice'" :label="t('local.start_sec')">
          <el-input-number v-model="form.start_seconds" :min="0" />
        </el-form-item>
        <el-form-item v-if="form.op === 'slice'" :label="t('local.duration')">
          <el-input-number v-model="form.duration_seconds" :min="1" />
        </el-form-item>
        <el-form-item>
          <el-button @click="onExecute" :loading="executing" type="primary">{{ t('local.execute') }}</el-button>
        </el-form-item>
      </el-form>
      <pre v-if="result" style="background:#f9f9f9; padding: 12px; border-radius:6px">{{ result }}</pre>
    </div>

    <div class="card">
      <h3>{{ t('local.auto_cut_title') }}</h3>
      <el-form label-width="100px">
        <el-form-item :label="t('local.clips_path')">
          <el-input v-model="clipsText" type="textarea" :rows="4" :placeholder="t('local.clips_placeholder')" />
        </el-form-item>
        <el-form-item>
          <el-button @click="onAutoCut" :loading="executing" type="primary">{{ t('local.concat') }}</el-button>
        </el-form-item>
      </el-form>
      <pre v-if="autoResult" style="background:#f9f9f9; padding: 12px; border-radius:6px">{{ autoResult }}</pre>
    </div>
  </div>
</template>

<script setup lang="ts">
import { onMounted, reactive, ref } from "vue";
import { useI18n } from "vue-i18n";
import { ElMessage } from "element-plus";
import { sidecar } from "@/api/sidecar";

const { t } = useI18n();
const probe = ref<any>(null);
const skillsRows = ref<any[]>([]);
const form = reactive({
  op: "extract_audio",
  input: "",
  start_seconds: 0,
  duration_seconds: 5,
});
const result = ref<any>(null);
const clipsText = ref("");
const autoResult = ref<any>(null);
const executing = ref(false);

async function refreshProbe() {
  const snap = await sidecar.probe();
  probe.value = snap.probe;
  skillsRows.value = [
    { key: "text_gen_local", label: t("local.skill_text_gen"), local: snap.skills.text_gen_local,
      note: snap.skills.text_gen_local ? "" : t("local.note_need_gpu") },
    { key: "image_gen_local", label: t("local.skill_image_gen"), local: snap.skills.image_gen_local, note: "" },
    { key: "video_gen_local", label: t("local.skill_video_gen"), local: snap.skills.video_gen_local,
      note: snap.skills.video_gen_local ? "" : t("local.note_need_nvidia") },
    { key: "tts_local", label: t("local.skill_tts"), local: snap.skills.tts_local, note: "" },
    { key: "face_swap_local", label: t("local.skill_face_swap"), local: snap.skills.face_swap_local,
      note: snap.skills.face_swap_local ? "" : t("local.note_need_nvidia_red") },
    { key: "try_on_local", label: t("local.skill_try_on"), local: snap.skills.try_on_local, note: "" },
    { key: "lipsync_local", label: t("local.skill_lipsync"), local: snap.skills.lipsync_local,
      note: snap.skills.lipsync_local ? "" : t("local.note_need_nvidia") },
  ];
}

async function onExecute() {
  if (!probe.value?.has_ffmpeg) {
    ElMessage.warning(t("local.no_ffmpeg_warn"));
    return;
  }
  executing.value = true; result.value = null;
  try {
    const params: any = { op: form.op, input: form.input };
    if (form.op === "slice") {
      params.start_seconds = form.start_seconds;
      params.duration_seconds = form.duration_seconds;
    }
    const t = await sidecar.submitTask({
      node_id: "media_kit", params, route_mode: "byok",
    });
    let final = null;
    for (let i = 0; i < 30; i++) {
      await new Promise(r => setTimeout(r, 500));
      const cur = await sidecar.getTask(t.task.id);
      if (cur.status === "success" || cur.status === "failed") { final = cur; break; }
    }
    result.value = final?.result || final;
  } catch (e: any) { ElMessage.error(e.message); }
  finally { executing.value = false; }
}

async function onAutoCut() {
  const clips = clipsText.value.split("\n").map(s => s.trim()).filter(Boolean);
  if (!clips.length) { ElMessage.warning(t("local.no_clips_warn")); return; }
  executing.value = true; autoResult.value = null;
  try {
    const t = await sidecar.submitTask({
      node_id: "auto_cut", params: { clips }, route_mode: "byok",
    });
    let final = null;
    for (let i = 0; i < 30; i++) {
      await new Promise(r => setTimeout(r, 500));
      const cur = await sidecar.getTask(t.task.id);
      if (cur.status === "success" || cur.status === "failed") { final = cur; break; }
    }
    autoResult.value = final?.result || final;
  } catch (e: any) { ElMessage.error(e.message); }
  finally { executing.value = false; }
}

onMounted(refreshProbe);
</script>