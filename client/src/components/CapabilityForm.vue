<template>
  <div>
    <ComplianceBadge :level="compliance" />
    <el-card class="card" v-if="policy" style="margin-top: 12px">
      <strong>水印档位策略</strong>
      <el-table :data="policy.levels" size="small" style="margin-top: 8px">
        <el-table-column prop="label" label="档位" />
        <el-table-column label="适用合规">
          <template #default="{ row }">
            <el-tag v-for="l in row.compliance_apply" :key="l" size="small" style="margin-right: 4px">{{ l }}</el-tag>
          </template>
        </el-table-column>
      </el-table>
      <p class="muted" style="margin-top: 8px">{{ policy.rule }}</p>
    </el-card>
  </div>
</template>
<script setup lang="ts">
import { onMounted, ref } from "vue";
import { sidecar } from "@/api/sidecar";
import ComplianceBadge from "./ComplianceBadge.vue";
import type { ComplianceLevel } from "@shared/protocol";

defineProps<{ compliance: ComplianceLevel }>();
const policy = ref<any>(null);
onMounted(async () => { policy.value = await sidecar.watermarkPolicy(); });
</script>