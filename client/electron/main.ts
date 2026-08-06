/**
 * Electron 主进程
 * 职责：
 *  - 启动 Sidecar 子进程（生产模式）
 *  - 暴露 IPC 给渲染层：BYOK Key 入钥匙串、Sidecar URL 注入
 *  - 创建 BrowserWindow
 */
import { app, BrowserWindow, ipcMain, safeStorage } from "electron";
import { spawn, ChildProcess } from "node:child_process";
import * as path from "node:path";

let sidecarProc: ChildProcess | null = null;
let mainWindow: BrowserWindow | null = null;
const SIDECAR_PORT = 7680;

function startSidecar() {
  const isDev = !app.isPackaged;
  const sidecarPath = isDev
    ? path.join(__dirname, "..", "..", "sidecar")
    : path.join(process.resourcesPath, "sidecar");
  sidecarProc = spawn("python", ["main.py"], {
    cwd: sidecarPath,
    env { ...process.env, AI_HOST: "127.0.0.1", AI_PORT: String(SIDECAR_PORT) },
    stdio: "inherit",
  });
  sidecarProc.on("exit", (code) => console.error(`[sidecar] exited code=${code}`));
}

function createWindow() {
  mainWindow = new BrowserWindow({
    width: 1400,
    height: 900,
    webPreferences: {
      preload: path.join(__dirname, "preload.js"),
      contextIsolation: true,
      nodeIntegration: false,
    },
  });
  if (!app.isPackaged) {
    mainWindow.loadURL("http://localhost:5173");
  } else {
    mainWindow.loadFile(path.join(__dirname, "..", "dist", "index.html"));
  }
}

// IPC: 加密存储 BYOK Key（OS 钥匙串封装）
ipcMain.handle("byok:store", async (_e, payload: { provider: string; apiKey: string }) => {
  // M0：仅返回 ref，实际钥匙串封装留给后续接入（macOS Keychain / Win DPAPI）
  // 这里用 safeStorage 加密 + 写文件模拟
  if (!safeStorage.isEncryptionAvailable()) {
    throw new Error("OS 钥匙串不可用，请启用系统加密");
  }
  const enc = safeStorage.encryptString(payload.apiKey);
  const fs = await import("node:fs/promises");
  const dir = path.join(app.getPath("userData"), "byok");
  await fs.mkdir(dir, { recursive: true });
  const fname = `${payload.provider}-${Date.now()}.bin`;
  await fs.writeFile(path.join(dir, fname), enc);
  return { byok_key_ref: `${payload.provider}:${fname}` };
});

ipcMain.handle("sidecar:url", () => `http://127.0.0.1:${SIDECAR_PORT}`);

app.whenReady().then(() => {
  startSidecar();
  createWindow();
  app.on("activate", () => {
    if (BrowserWindow.getAllWindows().length === 0) createWindow();
  });
});

app.on("window-all-closed", () => {
  if (process.platform !== "darwin") app.quit();
});

app.on("will-quit", () => {
  sidecarProc?.kill();
});