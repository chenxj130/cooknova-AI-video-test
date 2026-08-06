<template>
  <div class="card">
    <h2>{{ title }}</h2>
    <p class="muted">{{ desc }}</p>
    <el-alert type="info" :title="`${title} 将在后续里程碑提供`" :closable="false" />
  </div>
</template>
<script setup lang="ts">
defineProps<{ title: string; desc: string }>();
</script>