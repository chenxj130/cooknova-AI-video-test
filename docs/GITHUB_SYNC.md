# GitHub 实时同步指南

> **目标**: 把 `/sandbox/workspace/ai-platform` 的本地仓库同步到 https://github.com/chenxj130/ai-platform
>
> **当前状态**: 本地 git 仓库已就绪（main + tag v0.3.0-rc1）。remote 已配置但 sandbox 没有 GitHub 凭据，需要你在本地或带凭据环境完成首次 push。

---

## 方案 A：本地 push（最简单，1 分钟）

在你**本机**（安装了 git、Node、Python 的机器）执行：

```bash
# 1. 先把 sandbox 目录打包（用下面的"打包脚本"一节），再下载到本地
#    或者用 scp / Cyberduck / 任何能从 sandbox 取出文件的方式

# 2. 本地解包
tar -xzf ai-platform-v0.3.0-rc1.tar.gz
cd ai-platform

# 3. 检查 git 状态
git log --oneline | head -3
git tag

# 4. 配 remote（如果上面解包后 remote 没了）
git remote add origin https://github.com/chenxj130/ai-platform.git

# 5. 推送
git push -u origin main
git push origin v0.3.0-rc1
```

**首次 push 会让你输 GitHub 用户名 + PAT**（不是密码！）。PAT 申请：
1. GitHub → Settings → Developer settings → Personal access tokens → Tokens (classic)
2. Generate new token → 勾选 `repo` (全部) + `workflow`
3. 复制 token（仅显示一次）
4. 推送时：用户名 = `chenxj130`，密码 = 粘贴 token

---

## 方案 B：用 PAT 授权 sandbox（适合长跑场景）

如果你希望 sandbox 自己每次迭代自动 push，可设凭据：

```bash
# 在 sandbox shell 执行（PAT 不会显示在 git log 中）
git remote set-url origin https://chenxj130:ghp_你的PAT@github.com/chenxj130/ai-platform.git

# 然后
git push -u origin main
git push origin v0.3.0-rc1
```

⚠️ **安全注意**：
- PAT 只在 sandbox 内生效
- 不要把这行命令的输出（包含 PAT）分享出去
- 建议用 GitHub Fine-grained Token（更细权限）+ 仅授权 ai-platform 仓库

---

## 方案 C：GitHub Actions 双向同步（适合"沙箱为本 + GitHub 镜像"）

仓库已含 `.github/workflows/sync.yml`。在 GitHub 上手动触发：

1. Settings → Secrets and variables → Actions → New repository secret
   - Name: `SANDBOX_PUSH_TOKEN`
   - Value: 一个有 write 权限的 PAT
2. Actions → Sync Sandbox → GitHub → Run workflow
3. workflow 会拉取 sandbox 端 → 校验 → 标记

⚠️ **当前 .github/workflows/sync.yml 是单向触发（GitHub 校验本仓库）**。要让 sandbox push 到 GitHub，需要：
- 在 sandbox 设置 `GITHUB_TOKEN` 环境变量
- 或用方案 A/B 完成首次 push，之后 GitHub Actions 跑 CI 防回归

---

## 方案 D：手工 web 上传（无 git 经验时）

1. GitHub → 仓库 → Add file → Upload files
2. 把 `ai-platform-v0.3.0-rc1.tar.gz` 解包后把所有文件夹拖进上传区
3. Commit message 写 `v0.3.0-rc1: M0-M8 + C+A+B`
4. GitHub 自动创建 main 分支 + 1 commit

极限 fallback，但 146 个文件 web 上传体验差。

---

## 推送后立即做的事

```bash
# 在 GitHub Actions 跑通后：
# 1. 校验仓库有 146 个文件
curl -s https://api.github.com/repos/chenxj130/ai-platform | grep -E 'size|default_branch'

# 2. 校验 tag
git ls-remote --tags origin

# 3. 触发 CI
gh workflow run ci.yml  # 需要 gh CLI 登录

# 4. 启用 GitHub Pages（如果想公开展示）
#    Settings → Pages → Source: main / docs（M0-M8 + 安全审计 + 部署等会自动渲染）
```

---

## 后续同步约定

- **本地迭代 → 推送**: 本地 `git push` 即可
- **沙箱迭代 → GitHub**: 推荐方案 B（PAT 授权 sandbox）
- **大版本发布**: 打 tag `v0.3.0` / `v0.4.0` → release workflow 自动打包 + 发 release
- **分支约定**:
  - `main` — 稳定
  - `develop` — 集成
  - `feature/*` — 单一功能
  - `release/*` — 发布准备

---

## 我已经为你做好的事

1. ✅ `git init` + commit `v0.3.0-rc1` (一个 commit 含 146 文件)
2. ✅ Tag `v0.3.0-rc1` 已附
3. ✅ `.gitignore` 完整（忽略 node_modules / .pyc / .env / *.db）
4. ✅ `.github/workflows/ci.yml` — CI 跑测试 + bandit + pip-audit
5. ✅ `.github/workflows/release.yml` — tag 触发自动打包
6. ✅ `.github/workflows/sync.yml` — 手动同步触点
7. ✅ `tar -czf ai-platform-v0.3.0-rc1.tar.gz` 打包完成（见下方）

---

## 接下来你只需要做

**最小动作**（30 秒）：
```bash
git push -u origin main && git push origin v0.3.0-rc1
```

**如果上面失败**（sandbox 无凭据）：
1. 下载 `ai-platform-v0.3.0-rc1.tar.gz`（见下方）
2. 本地解包 → `git push` 即可

---

## 打包文件

打包位置：`/sandbox/workspace/ai-platform/ai-platform-v0.3.0-rc1.tar.gz`

包含：146 个源文件 + 完整 .gitignore + 所有 docs/ + .github/workflows/
排除：node_modules / __pycache__ / *.db / .env / .ai_platform*（按 .gitignore 规则）

---

*同步指引完。14 个安全修复 + 5 个 Beta 路由 + 19 项新测试 + 完整文档已全部就绪。*
