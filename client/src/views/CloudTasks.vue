<template>
  <div>
    <div class="card">
      <div style="display: flex; justify-content: space-between; align-items: center">
        <h2 style="margin: 0">云端任务</h2>
        <el-button size="small" @click="refresh">刷新</el-button>
      </div>
      <el-select v-model="statusFilter" size="small" style="width: 140px; margin-top: 12px" @change="refresh">
        <el-option label="全部" value="" />
        <el-option label="运行中" value="running" />
        <el-option label="已完成" value="success" />
        <el-option label="失败" value="failed" />
      </el-select>
      <el-table :data="tasks" stripe style="margin-top: 12px">
        <el-table-column prop="id" label="Task ID" width="220">
          <template #default="{ row }"><code>{{ row.id.slice(0, 8) }}…</code></template>
        </el-table-column>
        <el-table-column prop="node_id" label="节点" />
        <el-table-column prop="route_mode" label="通道" />
        <el-table-column label="水印">
          <template #default="{ row }"><el-tag size="small">{{ row.watermark_level }}</el-tag></template>
        </el-table-column>
        <el-table-column label="状态">
          <template #default="{ row }">
            <el-tag :type="statusType(row.status)" size="small">{{ row.status }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column label="进度" width="160">
          <template #default="{ row }"><el-progress :percentage="row.progress" /></template>
        </el-table-column>
        <el-table-column label="操作" width="100">
          <template #default="{ row }">
            <el-button v-if="row.status === 'pending' || row.status === 'running'"
                       size="small" @click="cancel(row.id)">取消</el-button>
          </template>
        </el-table-column>
      </el-table>
    </div>
  </div>
</template>
<script setup lang="ts">
import { onMounted, ref } from "vue";
import { sidecar } from "@/api/sidecar";
import type { Task, TaskStatus } from "@shared/protocol";

const tasks = ref<Task[]>([]);
const statusFilter = ref("");
async function refresh() { tasks.value = await sidecar.listTasks(statusFilter.value || undefined); }
async function cancel(id: string) { await sidecar.cancelTask(id); await refresh(); }
function statusType(s: TaskStatus) {
  return s === "success" ? "success" : s === "failed" ? "danger" : s === "running" ? "warning" : "info";
}
onMounted(refresh);
</script>