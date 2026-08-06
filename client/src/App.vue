<template>
  <div class="app-layout">
    <aside class="sidebar">
      <div class="group-title">{{ t('nav.workbench') }}</div>
      <router-link to="/workbench" custom v-slot="{ navigate, isActive }">
        <div :class="['nav-item', isActive && 'active']" @click="navigate">📺 {{ t('nav.shortDrama') }}</div>
      </router-link>
      <router-link to="/template/ecommerce" custom v-slot="{ navigate, isActive }">
        <div :class="['nav-item', isActive && 'active']" @click="navigate">🛍️ {{ t('nav.ecomSuit') }}</div>
      </router-link>
      <router-link to="/template/repaint" custom v-slot="{ navigate, isActive }">
        <div :class="['nav-item', isActive && 'active']" @click="navigate">🔁 {{ t('nav.repaint') }}</div>
      </router-link>

      <div class="group-title">{{ t('nav.aiCreate') }}</div>
      <router-link to="/ai/text" custom v-slot="{ navigate, isActive }">
        <div :class="['nav-item', isActive && 'active']" @click="navigate">💬 {{ t('nav.text') }}</div>
      </router-link>
      <router-link to="/ai/image" custom v-slot="{ navigate, isActive }">
        <div :class="['nav-item', isActive && 'active']" @click="navigate">🖼️ {{ t('nav.image') }}</div>
      </router-link>
      <router-link to="/ai/video" custom v-slot="{ navigate }">
        <div class="nav-item" @click="navigate">🎬 {{ t('nav.video') }} <span class="muted">(M2)</span></div>
      </router-link>
      <router-link to="/ai/music" custom v-slot="{ navigate }">
        <div class="nav-item" @click="navigate">🎵 {{ t('nav.music') }} <span class="muted">(M3)</span></div>
      </router-link>
      <router-link to="/ai/tts" custom v-slot="{ navigate }">
        <div class="nav-item" @click="navigate">🔊 {{ t('nav.tts') }} <span class="muted">(M3)</span></div>
      </router-link>

      <div class="group-title">{{ t('nav.enhanceEdit') }}</div>
      <router-link to="/enhance" custom v-slot="{ navigate, isActive }">
        <div :class="['nav-item', isActive && 'active']" @click="navigate">🛠️ {{ t('nav.enhanceEdit') }}</div>
      </router-link>

      <div class="group-title" style="color: #f56c6c">{{ t('nav.sensitive') }}</div>
      <router-link to="/sensitive" custom v-slot="{ isActive }">
        <div :class="['nav-item locked', isActive && 'active']">🔒 {{ t('nav.sensitive') }} (M4)</div>
      </router-link>

      <div class="group-title">{{ t('nav.localTools') }}</div>
      <router-link to="/local" custom v-slot="{ navigate, isActive }">
        <div :class="['nav-item', isActive && 'active']" @click="navigate">🧰 {{ t('nav.localTools') }}</div>
      </router-link>

      <div class="group-title">{{ t('nav.system') }}</div>
      <router-link to="/tasks" custom v-slot="{ navigate, isActive }">
        <div :class="['nav-item', isActive && 'active']" @click="navigate">☁️ {{ t('nav.cloudTasks') }}</div>
      </router-link>
      <router-link to="/pricing" custom v-slot="{ navigate, isActive }">
        <div :class="['nav-item', isActive && 'active']" @click="navigate">💰 {{ t('nav.pricing') }}</div>
      </router-link>
      <router-link to="/profile" custom v-slot="{ navigate, isActive }">
        <div :class="['nav-item', isActive && 'active']" @click="navigate">👤 {{ t('nav.profile') }}</div>
      </router-link>
      <router-link to="/settings" custom v-slot="{ navigate, isActive }">
        <div :class="['nav-item', isActive && 'active']" @click="navigate">⚙️ {{ t('nav.settings') }}</div>
      </router-link>
    </aside>

    <main class="main">
      <header class="main-header">
        <strong>{{ t('app.title') }}</strong>
        <div>
          <el-select v-model="locale" size="small" style="width: 120px" @change="switchLocale">
            <el-option label="中文" value="zh-CN" />
            <el-option label="English" value="en" />
          </el-select>
        </div>
      </header>
      <section class="main-body">
        <router-view />
      </section>
    </main>
  </div>
</template>

<script setup lang="ts">
import { ref } from "vue";
import { useI18n } from "vue-i18n";
const { t, locale: i18nLocale } = useI18n();
const locale = ref(localStorage.getItem("locale") || "zh-CN");
const switchLocale = (v: string) => {
  i18nLocale.value = v as any;
  localStorage.setItem("locale", v);
};
</script>