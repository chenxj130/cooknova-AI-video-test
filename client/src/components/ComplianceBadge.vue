<template>
  <div>
    <span v-if="level === 'green'" class="badge green">🟢 标准</span>
    <span v-else-if="level === 'yellow'" class="badge yellow">🟡 提示</span>
    <span v-else class="badge red">🔴 敏感</span>
  </div>
</template>
<script setup lang="ts">
import type { ComplianceLevel } from "@shared/protocol";
defineProps<{ level: ComplianceLevel }>();
</script>