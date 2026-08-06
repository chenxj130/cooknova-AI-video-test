<template>
  <div>
    <div class="card">
      <div style="display: flex; justify-content: space-between; align-items: center">
        <h2 style="margin: 0">短剧工作台</h2>
        <div>
          <el-button @click="showNew = true" type="primary">新建项目</el-button>
          <el-button @click="refresh">刷新</el-button>
        </div>
      </div>
      <p class="muted">M1 范围：大纲 → 主线 → 小说 → 分镜 4 步流水线（项目管理 + 步骤产物 + 单步重跑）</p>

      <el-table :data="projects" stripe style="margin-top: 12px" @row-click="open">
        <el-table-column prop="title" label="标题" />
        <el-table-column prop="content_scheme" label="方案" width="100" />
        <el-table-column prop="target_episodes" label="目标集数" width="100" />
        <el-table-column prop="aspect_ratio" label="画面比例" width="100" />
        <el-table-column prop="language" label="语言" width="100" />
        <el-table-column prop="style" label="风格" width="100" />
        <el-table-column prop="image_resolution" label="图片分辨率" width="120" />
        <el-table-column prop="updated_at" label="更新于" width="180">
          <template #default="{ row }">{{ row.updated_at?.slice(0, 16) }}</template>
        </el-table-column>
      </el-table>
    </div>

    <el-dialog v-model="showNew" title="新建短剧项目" width="560">
      <el-form label-width="100px">
        <el-form-item label="标题">
          <el-input v-model="form.title" placeholder="如：王牌徐福：大秦东瀛远征记" />
        </el-form-item>
        <el-form-item label="内容方案">
          <el-input v-model="form.content_scheme" />
        </el-form-item>
        <el-form-item label="目标集数">
          <el-input-number v-model="form.target_episodes" :min="1" :max="500" />
        </el-form-item>
        <el-form-item label="画面比例">
          <el-select v-model="form.aspect_ratio">
            <el-option label="竖屏 9:16" value="竖屏 9:16" />
            <el-option label="横屏 16:9" value="横屏 16:9" />
          </el-select>
        </el-form-item>
        <el-form-item label="语言">
          <el-select v-model="form.language">
            <el-option label="简体中文" value="简体中文" />
            <el-option label="English" value="English" />
          </el-select>
        </el-form-item>
        <el-form-item label="风格">
          <el-select v-model="form.style">
            <el-option label="仿真人剧" value="仿真人剧" />
            <el-option label="动漫风" value="动漫风" />
            <el-option label="2.5D" value="2.5D" />
          </el-select>
        </el-form-item>
        <el-form-item label="图片分辨率">
          <el-select v-model="form.image_resolution">
            <el-option label="1920x1080" value="1920x1080" />
            <el-option label="3840x2160" value="3840x2160" />
            <el-option label="4096x4096" value="4096x4096" />
          </el-select>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="showNew = false">取消</el-button>
        <el-button type="primary" :loading="submitting" @click="onCreate">创建</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { onMounted, reactive, ref } from "vue";
import { useRouter } from "vue-router";
import { useProjectStore } from "@/stores/project";

const router = useRouter();
const store = useProjectStore();
const showNew = ref(false);
const submitting = ref(false);

const form = reactive({
  title: "",
  content_scheme: "AI短剧",
  target_episodes: 200,
  aspect_ratio: "竖屏 9:16",
  language: "简体中文",
  style: "仿真人剧",
  image_resolution: "3840x2160",
});

async function refresh() { await store.refresh(); }
async function onCreate() {
  submitting.value = true;
  try {
    const p = await store.createProject(form);
    showNew.value = false;
    router.push(`/workbench/project/${p.id}`);
  } finally { submitting.value = false; }
}
function open(row: any) { router.push(`/workbench/project/${row.id}`); }

onMounted(refresh);
</script>