<template>
  <div>
    <div class="card">
      <h2>设置</h2>
      <el-form label-width="120px">
        <el-form-item label="语言">
          <el-select v-model="locale" style="width: 200px" @change="onLocale">
            <el-option label="中文" value="zh-CN" />
            <el-option label="English" value="en" />
          </el-select>
        </el-form-item>
        <el-form-item label="远程开关">
          <el-switch v-model="autoSync" />
          <span class="muted" style="margin-left: 8px">每 5 分钟与云后端同步</span>
        </el-form-item>
        <el-form-item label="Sidecar URL">
          <el-input :model-value="sidecarUrl" disabled />
        </el-form-item>
        <el-form-item label="合规水印提示">
          <el-alert type="warning" :title="'AI 生成内容将自动嵌入显式与隐式标识（GB 45438-2025）'" :closable="false" />
        </el-form-item>
      </el-form>
    </div>
  </div>
</template>
<script setup lang="ts">
import { ref } from "vue";
import { useI18n } from "vue-i18n";
const { locale: i18nLocale } = useI18n();
const locale = ref(localStorage.getItem("locale") || "zh-CN");
const autoSync = ref(true);
const sidecarUrl = (window as any).electronAPI?.sidecarUrl?.() || "http://127.0.0.1:7680";
function onLocale(v: string) { i18nLocale.value = v as any; localStorage.setItem("locale", v); }
</script>