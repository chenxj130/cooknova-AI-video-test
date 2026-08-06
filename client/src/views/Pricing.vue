<template>
  <div>
    <div class="card">
      <h2>模型价格</h2>
      <p class="muted">价格由云后端"价格中心"热下发；以 <code>model_id</code> 为键。代付通道按本表扣算力点。</p>
      <el-table :data="nodes" stripe>
        <el-table-column prop="node_id" label="节点" />
        <el-table-column prop="title" label="名称" />
        <el-table-column label="合规">
          <template #default="{ row }"><ComplianceBadge :level="row.compliance" /></template>
        </el-table-column>
      </el-table>
    </div>
  </div>
</template>
<script setup lang="ts">
import { onMounted, ref } from "vue";
import { sidecar } from "@/api/sidecar";
import ComplianceBadge from "@/components/ComplianceBadge.vue";
import type { NodeInfo } from "@shared/protocol";

const nodes = ref<NodeInfo[]>([]);
onMounted(async () => { nodes.value = await sidecar.listCapabilities(); });
</script>