<template>
  <div>
    <el-input v-model="apiKey" type="password" :placeholder="placeholder" show-password />
    <el-button size="small" @click="onSave" :loading="saving" style="margin-top: 6px">
      保存到 OS 钥匙串
    </el-button>
    <div v-if="ref" class="muted" style="margin-top: 6px">已绑定 ref: {{ ref }}</div>
    <div v-if="error" style="color: #f56c6c; margin-top: 6px">{{ error }}</div>
  </div>
</template>
<script setup lang="ts">
import { ref } from "vue";
import { sidecar } from "@/api/sidecar";

const props = defineProps<{ provider: string; placeholder?: string }>();
const emit = defineEmits<{ (e: "saved", ref: string): void }>();
const apiKey = ref("");
const ref = ref<string | undefined>();
const saving = ref(false);
const error = ref<string | null>(null);

async function onSave() {
  if (!apiKey.value) { error.value = "请填写 Key"; return; }
  saving.value = true; error.value = null;
  try {
    const r = await sidecar.storeByok(props.provider, apiKey.value);
    ref.value = r.byok_key_ref;
    emit("saved", r.byok_key_ref);
  } catch (e: any) { error.value = e.message; }
  finally { saving.value = false; }
}
</script>