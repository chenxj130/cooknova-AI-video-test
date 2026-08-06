# Client

桌面客户端（Electron + Vue3 + TypeScript + Element Plus）。

## 开发
```bash
cd client
npm install
npm run dev          # Vite dev server (5173) + 自动代理 /api 到 Sidecar :7680
npm run dev:electron # 完整 Electron 模式（先 build electron 再启动）
npm run build        # 生产构建（含 typecheck）
```

## 目录
- `electron/` — 主进程 / 预加载脚本
- `src/views/` — IA 页面（Workbench / TextGen / ImageGen / CloudTasks / Pricing / Profile / Settings / Enhance / Sensitive / LocalTools / 模板占位）
- `src/components/` — CapabilityForm / ByokKeyInput / TaskProgress / ComplianceBadge
- `src/stores/` — Pinia（task / compliance）
- `src/router/` — vue-router（hash 模式）
- `src/i18n/` — zh-CN / en
- `src/api/sidecar.ts` — Sidecar HTTP 客户端

## 合规骨架前置
- 任何 View 渲染 `<CapabilityForm :compliance="..." />` 即显示该节点的水印档位策略
- 水印档位 + 合规级别在前端表单显式提示；提交时由 Sidecar 二次守卫
- 隐式标识（GB 45438-2025）由 Sidecar 在结果末段强制写入，客户端无关闭选项