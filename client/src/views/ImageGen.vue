<template>
  <div>
    <div class="card">
      <div style="display: flex; align-items: center; gap: 12px">
        <h2 style="margin: 0">图片生成</h2>
        <CapabilityForm :compliance="'green'" />
      </div>
      <p class="muted">即梦 Seedream 5 · M0 演示节点</p>

      <el-form label-width="100px" style="margin-top: 16px">
        <el-form-item label="通道">
          <el-radio-group v-model="routeMode">
            <el-radio-button label="byok">BYOK</el-radio-button>
            <el-radio-button label="relay">RELAY</el-radio-button>
          </el-radio-group>
        </el-form-item>
        <el-form-item v-if="routeMode === 'byok'" label="火山引擎 Key">
          <ByokKeyInput provider="jimeng" placeholder="ARK API Key" @saved="onKeySaved" />
        </el-form-item>
        <el-form-item label="水印档位">
          <el-select v-model="watermarkLevel" style="width: 220px">
            <el-option label="标准（免费）" value="standard" />
            <el-option label="弱化（付费·轻）" value="light" />
            <el-option label="无显式（付费·净）" value="clean" />
          </el-select>
        </el-form-item>
        <el-form-item label="正向提示词">
          <el-input v-model="prompt" type="textarea" :rows="3" placeholder="如：一只赛博朋克风格的猫" />
        </el-form-item>
        <el-form-item label="尺寸">
          <el-select v-model="size" style="width: 200px">
            <el-option label="1024x1024" value="1024x1024" />
            <el-option label="1024x1792" value="1024x1792" />
            <el-option label="1792x1024" value="1792x1024" />
          </el-select>
        </el-form-item>
        <el-form-item label="张数">
          <el-input-number v-model="n" :min="1" :max="4" />
        </el-form-item>
        <el-form-item>
          <el-button @click="onEstimate" :loading="estimating">成本预估</el-button>
          <el-button type="primary" :loading="submitting" @click="onSubmit">提交任务</el-button>
          <span v-if="estimated != null" class="muted" style="margin-left: 12px">
            预估：{{ estimated.toFixed(4) }} {{ currency }}
          </span>
        </el-form-item>
        <el-alert v-if="error" type="error" :title="error" :closable="false" />
      </el-form>
    </div>
    <div class="card">
      <h4>任务进度</h4>
      <TaskProgress :task="task" />
    </div>
  </div>
</template>
<script setup lang="ts">
import { ref } from "vue";
import { useTaskStore } from "@/stores/task";
import { sidecar } from "@/api/sidecar";
import CapabilityForm from "@/components/CapabilityForm.vue";
import ByokKeyInput from "@/components/ByokKeyInput.vue";
import TaskProgress from "@/components/TaskProgress.vue";
import type { RouteMode, WatermarkLevel, Task } from "@shared/protocol";

const taskStore = useTaskStore();
const routeMode = ref<RouteMode>("byok");
const watermarkLevel = ref<WatermarkLevel>("standard");
const byokKeyRef = ref<string | undefined>();
const prompt = ref("");
const size = ref("1024x1024");
const n = ref(1);
const task = ref<Task | null>(null);
const error = ref<string | null>(null);
const estimating = ref(false);
const submitting = ref(false);
const estimated = ref<number | null>(null);
const currency = ref("CNY");

function onKeySaved(ref: string) { byokKeyRef.value = ref; }

function buildParams() {
  return { prompt: prompt.value, size: size.value, n: n.value };
}

async function onEstimate() {
  estimating.value = true; error.value = null;
  try {
    const r = await sidecar.estimate("image_gen", buildParams());
    estimated.value = r.estimated; currency.value = r.currency;
  } catch (e: any) { error.value = e.message; }
  finally { estimating.value = false; }
}

async function onSubmit() {
  submitting.value = true; error.value = null;
  try {
    const t = await taskStore.submit({
      nodeId: "image_gen",
      params: buildParams(),
      routeMode: routeMode.value,
      watermarkLevel: watermarkLevel.value,
      byokKeyRef: byokKeyRef.value,
    });
    task.value = t;
    const final = await taskStore.pollUntilDone(t.id, (latest) => { task.value = latest; });
    task.value = final;
  } catch (e: any) { error.value = e.message; }
  finally { submitting.value = false; }
}
</script>