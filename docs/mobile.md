# M7-C：移动端（Capacitor）

## 架构
Web 端 Vue 3 应用复用 → 通过 Capacitor 打包成原生 iOS / Android 应用。

```
client/
├── src/                     # Vue 3 源代码（桌面 + 移动端共用）
├── dist/                    # Vite 打包输出（Capacitor 入口）
├── capacitor.config.json    # Capacitor 配置
└── ios/  android/           # 运行 `npx cap add ios/android` 后生成的原生工程
```

## 关键决策

| 项 | 选择 | 替代方案 |
|---|---|---|
| 框架 | Capacitor 6 | React Native / Flutter / Tauri Mobile |
| 入口 | Vue 3 单页应用 | React Native 重写 |
| 复用率 | 100% 复用 Web 代码 | — |
| 原生能力 | Plugin 桥（Camera/Filesystem/Haptics） | Web API（受限于浏览器） |
| Web → Native 通信 | `window.Capacitor.Plugins.<Plugin>` | 自定义 Bridge |

## Capacitor 启动流程

```bash
# 1. 安装 Capacitor 依赖（一次性）
cd client
npm install @capacitor/core @capacitor/cli @capacitor/android @capacitor/ios
npm install @capacitor/splash-screen @capacitor/status-bar @capacitor/keyboard
npm install @capacitor/filesystem @capacitor/haptics @capacitor/share

# 2. 初始化（如未生成 capacitor.config.json）
npx cap init "AI多模型平台" "com.ima.aiplatform" --web-dir=dist

# 3. 打包 Web 资源
npm run build

# 4. 添加平台
npx cap add android
npx cap add ios

# 5. 同步 Web → 原生
npx cap sync

# 6. 运行
npx cap open android   # Android Studio
npx cap open ios       # Xcode
```

## 移动端专属能力

| 能力 | Capacitor Plugin | 触发条件 | UI 入口 |
|---|---|---|---|
| 文件系统访问 | `@capacitor/filesystem` | 拍摄/相册/保存 | 客户端全局 |
| 震动反馈 | `@capacitor/haptics` | 任务完成 / 长按 | 任务进度 |
| 状态栏样式 | `@capacitor/status-bar` | 深色主题 | 启动时 |
| 启动屏 | `@capacitor/splash-screen` | 启动 / 切语言 | 启动时 |
| 键盘适配 | `@capacitor/keyboard` | 文本输入 | 文本生成 |
| 系统分享 | `@capacitor/share` | 一键发布 | Publish 节点 |

## 与桌面端的差异

### 必须适配
1. **触摸事件 vs 鼠标事件**：Vue 模板使用 `@click` 自动兼容
2. **视口单位**：使用 `vw/vh` 而非 `px`；Capacitor 默认 viewport 与 Web 一致
4. **下拉刷新**：侧栏工作台可加 `<capacitor-pull-refresh>` 替代窗口滚动
5. **GPU 探测**：移动端 GPU 弱 → 🔴 强制路由云端代付

### 不必适配
- 节点 SDK：Sidecar 仍跑在用户桌面（移动端只是远程控制器）
- BYOK Key：使用 Secure Storage Plugin 加密存储

## 安全合规

| 维度 | 移动端要求 |
|---|---|
| 网络 | HTTPS only（`allowMixedContent: false`） |
| 调试 | Release 包关闭 WebContentsDebuggingEnabled |
| Key 存储 | SecureStorage（Keychain / Keystore） |
| 🔴 能力 | 强制显式水印；不开放移动端敏感能力 |

## 测试

M7-C 测试覆盖：
- `capacitor.config.json` 解析（`test_capacitor_config.py`）
- 移动端入口检测：`dist/index.html` 存在（Vite 构建产物）
- 🔴 能力在移动端白名单外的拒绝逻辑

## 已知限制

- **iOS 17.4+ WebKit 限制**：Service Worker 行为差异
- **Android 后台限制**：App 进入后台后任务被挂起（移动端只能查看结果，不能跑长任务）
- **GPU 不可用**：所有 🔴 能力在移动端走云端代付通道