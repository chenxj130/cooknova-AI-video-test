<template>
  <el-card class="task-progress">
    <div v-if="!task" class="muted">提交任务后此处显示进度</div>
    <div v-else>
      <div style="display: flex; justify-content: space-between; align-items: center;">
        <span>
          <el-tag :type="statusType" size="small">{{ task.status }}</el-tag>
          <strong style="margin-left: 8px">{{ task.node_id }}</strong>
        </span>
        <span class="muted">{{ task.id.slice(0, 8) }}</span>
      </div>
      <el-progress :percentage="task.progress" :status="progressStatus" style="margin-top: 8px" />
      <div v-if="task.result" class="card" style="margin-top: 12px">
        <h4>结果（已应用合规标识）</h4>
        <pre style="white-space: pre-wrap">{{ formatResult(task.result) }}</pre>
      </div>
      <div v-if="task.error" class="card" style="margin-top: 12px; border-color: #f56c6c">
        <strong style="color: #f56c6c">错误</strong>
        <pre>{{ task.error }}</pre>
      </div>
    </div>
  </el-card>
</template>
<script setup lang="ts">
import { computed } from "vue";
import type { Task } from "@shared/protocol";
const props = defineProps<{ task: Task | null }>();
const statusType = computed(() => {
  switch (props.task?.status) {
    case "success": return "success";
    case "failed": return "danger";
    case "running": return "warning";
    default: return "info";
  }
});
const progressStatus = computed(() => {
  if (props.task?.status === "success") return "success";
  if (props.task?.status === "failed") return "exception";
  return undefined;
});
function formatResult(r: any) {
  if (r.text) return r.text + "\n\n---\n" + JSON.stringify(r.implicit_metadata, null, 2);
  return JSON.stringify(r, null, 2);
}
</script>