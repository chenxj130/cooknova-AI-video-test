import { contextBridge, ipcRenderer } from "electron";

contextBridge.exposeInMainWorld("electronAPI", {
  byokStore: (provider: string, apiKey: string) =>
    ipcRenderer.invoke("byok:store", { provider, apiKey }),
  sidecarUrl: () => ipcRenderer.invoke("sidecar:url"),
});