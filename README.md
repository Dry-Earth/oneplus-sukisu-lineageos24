# Hummer Kernel (GKI 6.6)

[![Build Kernel](https://github.com/Dry-Earth/hummer-kernel-linaegeOS24/actions/workflows/build.yml/badge.svg)](https://github.com/Dry-Earth/hummer-kernel-linaegeOS24/actions)
[![License: GPL-2.0](https://img.shields.io/badge/License-GPL%202.0-blue.svg)](https://opensource.org/licenses/GPL-2.0)
[![Android](https://img.shields.io/badge/Android-17-green.svg)](https://www.android.com/)

面向 OnePlus Ace 5 Pro（hummer / PKR110）的自定义内核，基于 LineageOS 24.0 官方内核树构建，集成 FinaSU 与 SUSFS，兼顾系统稳定性与运行效率。

> [!IMPORTANT]
> **本内核仅适用于 LineageOS 24.0（Android 17）。** crDroid、ColorOS 等其他系统请勿刷入——上一版收到的"用不了"反馈多源于底包与系统不匹配，本版起底包与 LineageOS 严格对齐。

---

## 📌 项目特性

- **LineageOS 官方底包**：由官方 `build-manifest.xml` 锁定内核 / modules / devicetrees 的精确 commit，与手机当前 nightly 严格对齐。
- **4K 页面对齐**：采用标准 4KB 内存分页大小（Page Size），保障针对非 16K 环境的深度兼容性。
- **Root 方案（FinaSU）**：内置编译 FinaSU v1.7.0（33224），自带 FolkZygisk、Sui 与 NoMount（VFS 路径重定向）引擎，无需额外模块。
- **隐蔽增强 (SUSFS)**：集成 SUSFS v2.4.0 内核层补丁，采用 SUSFS Inline 钩子后端，全部子功能开启，消除挂载特征、隐藏敏感路径并协助通过严苛的应用环境检测。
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
| **核心组件** | FinaSU v1.7.0（内置，SUSFS Inline）+ SUSFS v2.4.0 |

---

## 🤖 自动编译（GitHub Actions）

仓库里只有配置和 workflow；内核源码在 workflow 运行时按官方 `build-manifest.xml` 现拉。

### 全自动模式

每天 04:23 UTC 自动检查 `download.lineageos.org` 上 hummer 的最新 24.0 nightly。发现新构建就自动：

1. 下载 `build-manifest.xml`，解析 kernel / modules / devicetrees 的精确 commit；
2. 下载同一次构建的官方 `boot.img`，用 `magiskboot` 解包 + `extract-ikconfig` 提取真实 `.config`（`DEBUG_INFO_BTF` 也在里面）；
3. 叠加 `config/hummer_finasu.config`（FinaSU v1.7.0 内置 + SUSFS v2.4.0 Inline）；
4. 用官方 AOSP clang r596125 编译 `Image`；
5. 打包 `AK3-*.zip` + `boot-*.img`，发布 Release。

同一日期的 Release 已存在会自动跳过；需要重编就手动跑并勾 `force`。

### 手动模式

Actions → **Build hummer kernel (LineageOS 24 + FinaSU + SUSFS)** → Run workflow。

| 输入 | 说明 |
| --- | --- |
| `build_date` | 例如 `20261127`；留空 = 最新 24.0 nightly |
| `manifest_url` | 直接贴 `.../full/hummer/20261127/build-manifest.xml`，优先于 `build_date` |
| `finasu_ref` | 默认 `v1.7.0`（仅用于 Release 说明） |
| `finasu_commit` | 默认 `a85c03ab...`（实际编译的源码 SHA） |
| `susfs_commit` | 默认 `b41077f9...`（SUSFS v2.4.0） |
| `manager_size` / `manager_hash` | 管理器签名证书 DER 长度 / SHA-256 |
| `manager_apk_url` | 管理器 APK 下载地址（仅用于附带 Release） |
| `manager_apk_sha256` | 管理器 APK 文件 SHA-256（留空不校验） |
| `publish_release` | 是否创建 Release |
| `force` | 已存在 Release 也重编 |

### 关键点

- **内核 commit 来自 manifest**，不是“分支最新”；源码、版本串、官方模块三者不会错位。
- **配置每次都从官方 boot.img 提取**；上游 v1 曾因缺 BTF 卡一加 logo，v3 已用 BTF + pahole 1.25 修复（见上游 release notes）。本仓库的 20261127 构建尚未真机验证，刷前务必备份 boot。
- 编译时显式传 `KERNELRELEASE`，避免 dirty 树让版本串多出 `+`；版本串必须和手机 `uname -r` 一致。
- 只编 `Image`，`vendor_dlkm` / `system_dlkm` 原厂模块不动，靠同 commit + 同 config 保证 vermagic / MODVERSIONS CRC 匹配。
- `device.config` 仅作为旧版参考；CI 不再用它当基线。
- 第三方源码全部钉死到 commit；Magisk / 管理器 APK 下载后校验 SHA-256；`actions/checkout` 不持久化凭据。
- 定时 workflow 在公开仓库连续 60 天无活动时可能被 GitHub 暂停，届时手动 Run 一次即可恢复。
- 如果上游改了 `fs/` 相关代码导致 SUSFS 补丁 hunk 冲突，workflow 会在 `patch` 步骤直接失败，不会产出半成品。

### 更新策略

- **LineageOS 更新**：不用改任何 pin。定时任务从新的 `build-manifest.xml` 解析 kernel / modules / devicetrees 的 SHA，版本串和官方 config 自动跟随。手机先 OTA 到同一 nightly。
- **FinaSU 更新**：改 `finasu_ref` / `finasu_commit` / `manager_apk_url` / `manager_apk_sha256`。管理器只是版本升级、签名证书没变时，旧内核仍然认（内核校验的是证书，不是 APK 版本）；只有换了签名 key 才需要改 `manager_size` / `manager_hash` 并重编。
- **SUSFS / AnyKernel3 / Magisk 更新**：改对应的 commit / sha256。SUSFS 补丁和 kernel 版本强相关，建议先跑一次验证再发。
- pin 的目的不是“永不更新”，而是让每次构建用哪份代码可复现、可审计；更新是显式动作，不会被上游悄悄带走。

---

## 📦 刷入指南

> [!WARNING]
> 刷入第三方内核具有一定风险。在执行任何刷写操作前，请务必备份当前设备的 `boot` 分区镜像。
> 刷入前请核对：设置 → 关于手机 → 内核版本应以 `6.6.144-4k` 开头，并且与当前 ROM 的 `uname -r` 一致；具体版本串以对应 Release 说明为准。
> 本仓库的 20261127 构建尚未真机验证；上游 20261120 的 v3 已实测通过。第一次刷请保留 stock boot，并确认 fastboot 可用。

### 方式一：通过 Kernel Flasher / ReKernelFlasher（推荐）
1. 在 [Releases](../../releases) 页面下载最新构建的 `AK3-*.zip` 刷机包。
2. 打开具备 Root 权限的内核刷写工具，选取下载的 zip 刷机包进行刷入并重启设备。

### 方式二：通过 Recovery
1. 设备重启至支持的三方 Recovery 界面。
2. 选择下载的 `AK3-*.zip` 刷入并重启设备。

### 管理器（必读）
内核按 **FinaSU v1.7.0（33224）官方管理器 APK** 的签名校验，请从 Releases 一并下载配套管理器安装。**不要单独升级管理器版本**，否则内核将无法识别管理器。

---

## 📝 版本历史

- **2026-11-29**：SUSFS 更新到 `b41077f9`，修复 `sus_path` 对 isolated process 的错误逻辑（WebView/WebUI 白屏）。
- **2026-11-28**：workflow 改为从官方 `build-manifest.xml` 自动解析 kernel / modules / devicetrees commit，并从官方 `boot.img` 提取配置；支持每日定时构建与自动 Release。
- **finasu-v1.7.0（2026-11-23）**：底包由 crDroid 内核树换为 LineageOS 24 内核树；KernelSU 官方版换为 FinaSU v1.7.0 内置 + SUSFS Inline；SUSFS v2.3.0 升至 v2.4.0。
- **6.6（2026-10-15）**：crDroid 底包 + KernelSU v3.3.1 内置 + SuSFS v2.3.0（已停更，见 Releases）。
