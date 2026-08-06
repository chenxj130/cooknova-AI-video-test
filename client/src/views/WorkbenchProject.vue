<template>
  <div v-if="current">
    <div class="card">
      <div style="display: flex; justify-content: space-between; align-items: center">
        <h2 style="margin: 0">{{ current.title }}</h2>
        <el-button @click="$router.push('/workbench')">返回项目列表</el-button>
      </div>
      <el-descriptions :column="4" border size="small" style="margin-top: 12px">
        <el-descriptions-item label="方案">{{ current.content_scheme }}</el-descriptions-item>
        <el-descriptions-item label="集数">{{ current.target_episodes }}</el-descriptions-item>
        <el-descriptions-item label="比例">{{ current.aspect_ratio }}</el-descriptions-item>
        <el-descriptions-item label="语言">{{ current.language }}</el-descriptions-item>
        <el-descriptions-item label="风格">{{ current.style }}</el-descriptions-item>
        <el-descriptions-item label="文字模型">{{ current.text_model }}</el-descriptions-item>
        <el-descriptions-item label="图片模型">{{ current.image_model }}</el-descriptions-item>
        <el-descriptions-item label="分辨率">{{ current.image_resolution }}</el-descriptions-item>
      </el-descriptions>
    </div>

    <div class="card">
      <h3>① 全书设定（已有 / 可编辑）</h3>
      <el-input v-model="bibleText" type="textarea" :rows="5"
                placeholder='JSON 格式，例如 {"theme":"...", "factions":[...]}' />
      <div style="margin-top: 8px">
        <el-button size="small" @click="onSaveBible" :loading="submitting">保存设定</el-button>
        <el-button size="small" @click="onSeedDemo">填充演示设定</el-button>
      </div>
    </div>

    <div class="card">
      <h3>流水线（M2：9 步）</h3>
      <el-radio-group v-model="routeMode" style="margin-bottom: 12px">
        <el-radio-button label="byok">BYOK</el-radio-button>
        <el-radio-button label="relay">RELAY</el-radio-button>
      </el-radio-group>
      <div v-if="routeMode === 'byok'">
        <ByokKeyInput provider="deepseek" placeholder="sk-..." @saved="onKeySaved" />
        <ByokKeyInput provider="jimeng" placeholder="ARK API Key" @saved="onJimengKeySaved" style="margin-top: 6px" />
      </div>
      <div style="margin-top: 8px">
        <el-button type="primary" :loading="submitting" @click="onRunAll">▶ 整条流水线</el-button>
      </div>
      <div v-if="runStatus" style="margin-top: 8px">
        <el-tag :type="runStatus.status === 'success' ? 'success' : runStatus.status === 'failed' ? 'danger' : 'warning'">
          {{ runStatus.status }}
        </el-tag>
        <span v-if="runStatus.steps" class="muted" style="margin-left: 8px">
          <span v-for="(s, k) in runStatus.steps" :key="k" style="margin-right: 8px">
            {{ k }}: <el-tag size="small">{{ s }}</el-tag>
          </span>
        </span>
      </div>
    </div>

    <div class="card" v-if="charactersArtifacts.length">
      <h3>🎭 角色一致性（M1.5 IP-Adapter）</h3>
      <p class="muted">关键帧生成时将自动绑定角色参考图（identity = id 字段）。详见 <code>docs/role-consistency.md</code></p>
      <el-table :data="charactersArtifacts[0]?.content?.characters || []" stripe size="small">
        <el-table-column prop="id" label="ID" width="160" />
        <el-table-column prop="name" label="姓名" width="100" />
        <el-table-column prop="role" label="类型" width="100" />
        <el-table-column prop="appearance" label="外貌" />
        <el-table-column prop="costume" label="服饰" />
      </el-table>
    </div>

    <el-tabs v-model="activeTab" type="card">
      <el-tab-pane v-for="step in STEPS" :key="step.name" :name="step.name" :label="step.title">
        <div class="card">
          <div style="display: flex; justify-content: space-between; align-items: center">
            <h4 style="margin: 0">{{ step.title }} 产物</h4>
            <div>
              <el-button v-if="['keyframe_images','video_clips'].includes(step.name)"
                         size="small" type="primary" @click="onExecutor(step.name)" :loading="submitting">
                ▶ 执行 {{ step.name === 'keyframe_images' ? '图生图' : '图生视频' }}
              </el-button>
              <el-button size="small" @click="onRerun(step.name)" :loading="submitting">重跑 LLM</el-button>
            </div>
          </div>
          <!-- 关键帧图片：网格预览 -->
          <div v-if="step.name === 'keyframe_images' && getKeyframeImages().length" class="grid">
            <div v-for="s in getKeyframeImages()" :key="s.shot_index" class="grid-item">
              <img v-if="s.images?.[0]?.url" :src="s.images[0].url" :alt="`shot-${s.shot_index}`" />
              <div v-else class="muted">无图</div>
              <div class="muted">#{{ s.shot_index }} · {{ s.consistency_strategy }}</div>
            </div>
          </div>
          <!-- 视频片段：HTML5 video -->
          <div v-else-if="step.name === 'video_clips' && getVideoClips().length" class="grid">
            <div v-for="c in getVideoClips()" :key="c.shot_index" class="grid-item">
              <video v-if="c.videos?.[0]?.url" :src="c.videos[0].url" controls></video>
              <div v-else class="muted">无视频</div>
              <div class="muted">#{{ c.shot_index }}</div>
            </div>
          </div>
          <pre v-else-if="getArtifact(step.name)"
               style="white-space: pre-wrap; background:#f9f9f9; padding: 12px; border-radius:6px; max-height: 400px; overflow:auto;">{{ formatArtifact(getArtifact(step.name)) }}</pre>
          <el-empty v-else description="尚未生成" />
        </div>
      </el-tab-pane>
    </el-tabs>
  </div>
  <el-empty v-else description="加载中…" />
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from "vue";
import { useRoute } from "vue-router";
import { useProjectStore } from "@/stores/project";
import ByokKeyInput from "@/components/ByokKeyInput.vue";
import type { RouteMode, WatermarkLevel } from "@shared/protocol";

const route = useRoute();
const store = useProjectStore();
const pid = computed(() => String(route.params.id));
const current = computed(() => store.current);
const artifacts = computed(() => store.artifacts);
const charactersArtifacts = computed(() =>
  artifacts.value.filter((a: any) => a.step_name === "characters")
);
const runStatus = computed(() => store.runStatus);
const submitting = computed(() => store.submitting);

const STEPS = [
  { name: "outline", title: "大纲" },
  { name: "mainline", title: "主线" },
  { name: "novel", title: "小说" },
  { name: "storyboard", title: "分镜" },
  { name: "characters", title: "角色" },
  { name: "scenes", title: "场景" },
  { name: "keyframes", title: "关键帧" },
  { name: "prompts", title: "提示词" },
];
const activeTab = ref("outline");

const routeMode = ref<RouteMode>("byok");
const watermarkLevel = ref<WatermarkLevel>("standard");
const byokKeyRef = ref<string | undefined>();
const bibleText = ref("");

function onKeySaved(ref: string) { byokKeyRef.value = ref; }
function onJimengKeySaved(_ref: string) { /* M2 占位：ImageGen 走 jimeng key */ }

function getArtifact(name: string) {
  return artifacts.value.find((a: any) => a.step_name === name);
}
function formatArtifact(a: any) {
  return JSON.stringify(a.content, null, 2);
}

async function onSaveBible() {
  try {
    const obj = bibleText.value.trim().startsWith("{") ? JSON.parse(bibleText.value) : { raw: bibleText.value };
    await store.saveBible(obj);
  } catch (e: any) {
    alert("全书设定非合法 JSON：已按 raw 文本保存\n" + e.message);
    await store.saveBible({ raw: bibleText.value });
  }
}

function onSeedDemo() {
  bibleText.value = JSON.stringify({
    theme: "历史奇幻 / 系统流 / 战争史诗",
    audience: "18-35 岁男性偏好历史军事",
    factions: ["大秦", "东瀛部落联盟", "圣山祭司"],
    power_system: "蔡洋的士气值/资源点召唤英雄（系统流）",
    arcs: ["生存", "扩张", "归巢", "全球远征"],
  }, null, 2);
}

async function onRunAll() {
  await store.runPipeline({
    routeMode: routeMode.value,
    watermarkLevel: watermarkLevel.value,
    byokKeyRef: byokKeyRef.value,
  });
}
async function onRerun(stepName: string) {
  await store.rerunStep({
    stepName,
    routeMode: routeMode.value,
    watermarkLevel: watermarkLevel.value,
    byokKeyRef: byokKeyRef.value,
  });
}

onMounted(async () => {
  await store.loadProject(pid.value);
  bibleText.value = JSON.stringify(store.bible.content || {}, null, 2);
});
</script>