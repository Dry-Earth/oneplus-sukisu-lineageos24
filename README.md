# Hummer Kernel (GKI 6.6)

[![Build Kernel](https://github.com/Dry-Earth/hummer-kernel-linaegeOS24/actions/workflows/build.yml/badge.svg)](https://github.com/Dry-Earth/hummer-kernel-linaegeOS24/actions)
[![License: GPL-2.0](https://img.shields.io/badge/License-GPL%202.0-blue.svg)](https://opensource.org/licenses/GPL-2.0)
[![Android](https://img.shields.io/badge/Android-17-green.svg)](https://www.android.com/)

面向 OnePlus Ace 5 Pro（hummer / PKR110）的自定义内核，基于 LineageOS 24.0 官方内核树构建，Root 方案为官方 SukiSU Nova，可选叠加 SUSFS。

> [!IMPORTANT]
> **本内核仅适用于 LineageOS 24.0（Android 17）。** crDroid、ColorOS 等其他系统请勿刷入——底包与 LineageOS 严格对齐。

---

## 📌 项目特性

- **LineageOS 官方底包**：由官方 `build-manifest.xml` 锁定内核 / modules / devicetrees 的精确 commit，与手机当前 nightly 严格对齐；也支持直接填官方 `boot.img` 链接。
- **4K 页面对齐**：采用标准 4KB 内存分页大小（Page Size），保障针对非 16K 环境的深度兼容性。
- **Root 方案（SukiSU Nova）**：直接编译官方 [SukiSU-Nova/SukiSU-Nova](https://github.com/SukiSU-Nova/SukiSU-Nova) 驱动，管理器固定使用官方最新 release 的 `arm64-v8a` APK（签名证书 `0x35c / 947ae944...`），内核与管理器天然配套。
- **隐蔽增强（SUSFS，可选）**：开关控制。开启时使用官方 `builtin-new` 驱动 + SUSFS v2.4.0 Inline 钩子，全部子功能可用；关闭时用官方 release 驱动，不引入任何 SUSFS 代码。
- **规范的内核标识**：版本串格式与官方构建一致（如 `6.6.144-4k-g01ee97578159`，`nobody@android-build`），每次构建按 manifest 的 kernel commit 自动生成。

---

## ⚙️ 编译规格

| 配置项 | 规格说明 |
| :--- | :--- |
| **内核基线** | LineageOS 24.0 内核树（Linux 6.6.144） |
| **内核版本串** | `6.6.144-4k-g<sha12>`（按 manifest 自动生成） |
| **目标架构** | `aarch64` / `arm64` |
| **Page Size** | 4 KB (`CONFIG_ARM64_4K_PAGES=y`) |
| **工具链** | AOSP clang r596125（`clang version 22.0.2`） |
| **Root 驱动** | SukiSU Nova 官方仓库（SUSFS 关：release tag；SUSFS 开：`builtin-new`） |
| **SUSFS** | v2.4.0（可选，`gki-android15-6.6` @ `b41077f9`） |
| **管理器** | 官方最新 release 的 `arm64-v8a` APK（构建时自动解析 + SHA-256 校验） |

---

## 🤖 自动编译（GitHub Actions）

仓库里只有配置和 workflow；内核源码在 workflow 运行时按官方 `build-manifest.xml` 现拉。

### 全自动模式

每天 04:23 UTC 自动检查 `download.lineageos.org` 上 hummer 的最新 24.0 nightly。发现新构建就自动：

1. 下载 `build-manifest.xml`，解析 kernel / modules / devicetrees 的精确 commit；
2. 同时解析 SukiSU Nova 最新 release，拿到 `arm64-v8a` 管理器 APK 和它的 SHA-256；
3. 下载同一次构建的官方 `boot.img`，用 `magiskboot` 解包 + `extract-ikconfig` 提取真实 `.config`（`DEBUG_INFO_BTF` 也在里面）；
4. 集成 SukiSU Nova 驱动；开启 SUSFS 时再打 SUSFS v2.4.0 补丁；
5. 用官方 AOSP clang r596125 编译 `Image`；
6. 打包 `AK3-*.zip` + `boot-*.img` + 管理器 APK，发布 Release。

同一日期 + 同变体的 Release 已存在会自动跳过；需要重编就手动跑并勾 `force`。

默认变体是 **SukiSU Nova + SUSFS**（`enable_susfs=true`）。关掉 SUSFS 会产出 `-sukisu` 变体，两个变体的 tag 与资产互不覆盖。

### 手动模式

Actions → **Build hummer kernel (LineageOS 24 + SukiSU Nova)** → Run workflow。

| 输入 | 说明 |
| --- | --- |
| `build_date` | 例如 `20261127`；留空 = 最新 24.0 nightly |
| `manifest_url` | 直接贴 `.../full/hummer/20261127/build-manifest.xml`，优先于 `build_date` |
| `boot_img_url` | 直接贴官方 `.../boot.img`，优先于上面两项；脚本会反推 manifest 和日期 |
| `enable_susfs` | 是否集成 SUSFS v2.4.0（默认开） |
| `sukisu_ref` | SukiSU 分支/标签；默认 `latest` 自动跟随官方最新 release。开启 SUSFS 时强制用 `builtin-new` |
| `susfs_commit` | 默认 `b41077f9...`（SUSFS v2.4.0 + 修复） |
| `publish_release` | 是否创建 Release |
| `force` | 已存在 Release 也重编 |

### 关键点

- **内核 commit 来自 manifest**，不是“分支最新”；源码、版本串、官方模块三者不会错位。
- **配置每次都从官方 boot.img 提取**；上游 v1 曾因缺 BTF 卡一加 logo，现已用 BTF + pahole 修复。
- 编译时显式传 `KERNELRELEASE`，避免 dirty 树让版本串多出 `+`；版本串必须和手机 `uname -r` 一致。
- 只编 `Image`，`vendor_dlkm` / `system_dlkm` 原厂模块不动，靠同 commit + 同 config 保证 vermagic / MODVERSIONS CRC 匹配。
- `device.config` 仅作为旧版参考；CI 不再用它当基线。
- 第三方源码全部钉死到 commit；管理器 APK 用 GitHub release 的 `digest` 校验；`actions/checkout` 不持久化凭据。
- 定时 workflow 在公开仓库连续 60 天无活动时可能被 GitHub 暂停，届时手动 Run 一次即可恢复。
- 如果上游改了 `fs/` 相关代码导致 SUSFS 补丁 hunk 冲突，workflow 会在 `patch` 步骤直接失败，不会产出半成品。

### SUSFS × WebView 说明

SUSFS 的 50 补丁会把 `selinux_setprocattr()` 整体替换成自己的实现，并在 `current` 写入时对 **所有 app uid（≥10000）** 生效。WebView 的沙箱渲染进程（`isolated_app`，uid 9900x）在 `webview_zygote` 里正是通过 `setcon` 切上下文，一旦被 SUSFS 拒绝就返回 `EINVAL`，渲染进程直接 abort，模块 WebUI 就白屏。

workflow 在打补丁后会自动做两处修正：

1. `susfs_is_sus_type_rcu()` 之前只比较哈希桶、不比较 type 值，任何哈希碰撞都会把普通类型误判成“敏感类型”；
2. 当 SUSFS 对 app 的 `setcon` 返回 `EINVAL` 时，回退到内核原生 `selinux_setprocattr()`；SELinux 策略仍会照常做 `dyntransition` 检查，不会放开越权转换。

日志里能看到 `susfs: setprocattr EINVAL fallback uid=... ctx='...'` 就说明命中了这个回退。

### 更新策略

- **LineageOS 更新**：不用改任何 pin。定时任务从新的 `build-manifest.xml` 解析 kernel / modules / devicetrees 的 SHA，版本串和官方 config 自动跟随。手机先 OTA 到同一 nightly。
- **SukiSU Nova 更新**：管理器 APK 自动跟随官方最新 release；驱动按 `sukisu_ref`（默认 release tag / SUSFS 为 `builtin-new`）。只有上游换了管理器签名 key 才需要改内核里的证书校验值并重编。
- **SUSFS / AnyKernel3 / Magisk 更新**：改对应的 commit / sha256。SUSFS 补丁和 kernel 版本强相关，建议先跑一次验证再发。
- pin 的目的不是“永不更新”，而是让每次构建用哪份代码可复现、可审计；更新是显式动作，不会被上游悄悄带走。

---

## 📦 刷入指南

> [!WARNING]
> 刷入第三方内核具有一定风险。在执行任何刷写操作前，请务必备份当前设备的 `boot` 分区镜像。
> 刷入前请核对：设置 → 关于手机 → 内核版本应以 `6.6.144-4k` 开头，并且与当前 ROM 的 `uname -r` 一致；具体版本串以对应 Release 说明为准。

### 方式一：通过 Kernel Flasher / ReKernelFlasher（推荐）

1. 在 [Releases](../../releases) 页面下载最新构建的 `AK3-*.zip` 刷机包。
2. 打开具备 Root 权限的内核刷写工具，选取下载的 zip 刷机包进行刷入并重启设备。

### 方式二：通过 Recovery

1. 设备重启至支持的三方 Recovery 界面。
2. 选择下载的 `AK3-*.zip` 刷入并重启设备。

### 管理器（必读）

内核按 **SukiSU Nova 官方管理器 APK** 的签名校验，请从对应 Release 一并下载 `SukiSU-Nova-manager.apk` 安装。**不要单独升级管理器版本**；等下一次内核构建一起更新，避免签名或包名变化导致内核不识别。

---

## 📝 版本历史

- **2026-11-29（SukiSU 迁移）**：主 workflow 从 FinaSU 切换到官方 SukiSU Nova；管理器固定官方 release APK；SUSFS 改为可选开关；支持 `boot_img_url` 输入；修复 SUSFS `setprocattr` 导致 WebView/WebUI 白屏（`isolated_app` 收到 `EINVAL`）。
- **2026-11-29**：SUSFS 更新到 `b41077f9`，修复 `sus_path` 对 isolated process 的错误逻辑。
- **2026-11-28**：workflow 改为从官方 `build-manifest.xml` 自动解析 kernel / modules / devicetrees commit，并从官方 `boot.img` 提取配置；支持每日定时构建与自动 Release。
- **finasu-v1.7.0（2026-11-23）**：底包由 crDroid 内核树换为 LineageOS 24 内核树；KernelSU 官方版换为 FinaSU v1.7.0 内置 + SUSFS Inline；SUSFS v2.3.0 升至 v2.4.0。（已停更）
- **6.6（2026-10-15）**：crDroid 底包 + KernelSU v3.3.1 内置 + SuSFS v2.3.0（已停更，见 Releases）。
