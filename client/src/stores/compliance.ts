import { defineStore } from "pinia";
import { ref } from "vue";
import { sidecar } from "@/api/sidecar";

export const useComplianceStore = defineStore("compliance", () => {
  const policy = ref<any>(null);
  const flags = ref<any[]>([]);
  const audit = ref<any[]>([]);

  async function loadAll() {
    [policy.value, flags.value, audit.value] = await Promise.all([
      sidecar.watermarkPolicy(),
      sidecar.flags(),
      sidecar.auditRecent(20),
    ]);
  }

  return { policy, flags, audit, loadAll };
});