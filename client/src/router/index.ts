import { createRouter, createWebHashHistory } from "vue-router";

const routes = [
  { path: "/", redirect: "/workbench" },
  { path: "/workbench", component: () => import("@/views/Workbench.vue") },
  { path: "/workbench/project/:id", component: () => import("@/views/WorkbenchProject.vue") },
  { path: "/template/ecommerce", component: () => import("@/views/ImageGen.vue"), meta: { template: "ecommerce" } },
  { path: "/template/repaint", component: () => import("@/views/ImageGen.vue"), meta: { template: "repaint" } },
  { path: "/ai/text", component: () => import("@/views/TextGen.vue") },
  { path: "/ai/image", component: () => import("@/views/ImageGen.vue") },
  { path: "/ai/video", component: () => import("@/views/_Placeholder.vue"), meta: { title: "视频生成" } },
  { path: "/ai/music", component: () => import("@/views/_Placeholder.vue"), meta: { title: "音乐生成" } },
  { path: "/ai/tts", component: () => import("@/views/_Placeholder.vue"), meta: { title: "语音合成" } },
  { path: "/enhance", component: () => import("@/views/Enhance.vue") },
  { path: "/sensitive", component: () => import("@/views/Sensitive.vue") },
  { path: "/local", component: () => import("@/views/LocalTools.vue") },
  { path: "/tasks", component: () => import("@/views/CloudTasks.vue") },
  { path: "/pricing", component: () => import("@/views/Pricing.vue") },
  { path: "/profile", component: () => import("@/views/Profile.vue") },
  { path: "/settings", component: () => import("@/views/Settings.vue") },
];

export default createRouter({
  history: createWebHashHistory(),
  routes,
});