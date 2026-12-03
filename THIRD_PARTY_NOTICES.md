# 第三方组件与许可证 / Third-Party Notices

本仓库（`oneplus-sukisu-lineageos24`）的**构建脚本、配置、模块、文档**由 Dry-Earth 编写，
以 **GPL-2.0** 发布（见根目录 [`LICENSE`](LICENSE)）。

发布的二进制（`boot.img`、`AnyKernel3 zip`）由下列第三方开源组件构建而成。这些组件仍归
各自作者所有，按对应许可证使用与分发；本仓库只做构建、补丁适配和打包，不主张其版权。

## 组件清单

| 组件 | 来源 | 版本 / 钉定 commit | 许可证 | 用途 |
|---|---|---|---|---|
| Linux kernel（LineageOS 分支） | https://github.com/LineageOS/android_kernel_oneplus_sm8750 | 按官方 `build-manifest.xml`（当前 `01ee9757…`） | GPL-2.0 WITH Linux-syscall-note | 内核源码；在其上应用 SUSFS / Droidspaces / NTsync / cgroup 补丁 |
| SukiSU Nova | https://github.com/SukiSU-Nova/SukiSU-Nova | v3.0.0；驱动 `builtin-new` @ `5a3ec414…` | GPL-3.0 | Root 驱动；官方管理器 APK 原样分发 |
| SUSFS | https://gitlab.com/simonpunk/susfs4ksu | v2.4.0 @ `b41077f9…` | GPL-2.0 | 隐藏增强；构建时打 50 补丁 + 本地修复 |
| Droidspaces patches | https://github.com/ravindu644/Droidspaces-OSS | SYSVIPC 补丁 @ `77e63323…` | GPL-3.0 | SYSVIPC kABI 补丁；容器配置参考 |
| Goldzxcbug patches | https://github.com/Goldzxcbug/Droidspaces_Kernel_patch | @ `dc0f76be…` | MIT（Copyright (c) 2026 Gold bug） | cgroup-limits kABI 补丁、NTsync 驱动补丁 |
| AnyKernel3 | https://github.com/osm0sis/AnyKernel3 | `41f04bdb…` | 见 [`LICENSES/AnyKernel3.txt`](LICENSES/AnyKernel3.txt) | 打包 AnyKernel3 zip |
| Magisk（magiskboot） | https://github.com/topjohnwu/Magisk | v31.1 | GPL-3.0 | **仅构建时**用于 boot.img 解包/重打包，不随产物分发 |
| AOSP clang | https://android.googlesource.com/platform/prebuilts/clang/host/linux-x86 | 按官方 manifest（当前 `29182889…` / `clang-r596125`） | Apache-2.0 WITH LLVM-exception | **仅构建工具**，不随产物分发 |
| NoMount（内核部分） | https://github.com/maxsteeel/nomount | v2.3.1 @ `dcd77d03…` | GPL-2.0 | 内建 `fs/nomount`（VFS 路径重定向）；用户态元模块（GPL-3.0）不随本仓库分发 |

## 对应源码 / Corresponding Source

我们发布的 `boot.img` 和 `AnyKernel3 zip` 由上述公开源码 + 本仓库的构建脚本生成。
获取对应源码的方法：

1. 从 Release 的 `build-info.txt` 读取本次构建的 kernel / modules / devicetrees commit；
2. 按 `.github/workflows/build.yml` 的步骤检出并应用补丁，即可复现同一产物；
3. 也可以直接 fork 本仓库并运行 workflow。

GPL 组件的完整许可证文本：

- [`LICENSE`](LICENSE) — GPL-2.0（本项目及内核）
- [`LICENSES/GPL-3.0.txt`](LICENSES/GPL-3.0.txt) — GPL-3.0（SukiSU Nova、Droidspaces 等）
- [`LICENSES/MIT.txt`](LICENSES/MIT.txt) — MIT（Goldzxcbug 补丁）
- [`LICENSES/AnyKernel3.txt`](LICENSES/AnyKernel3.txt) — AnyKernel3 许可证

如需 GPL 源码的书面副本，请开 issue 联系。

## 修改说明

- **Linux kernel**：应用 SUSFS、SYSVIPC kABI、cgroup limits kABI、NTsync 补丁，并使用官方 `boot.img` 提取的配置构建。
- **SUSFS**：在官方 50 补丁基础上修复 `setprocattr` 对 `isolated_app` 返回 `EINVAL` 导致 WebView 白屏的问题。
- **SukiSU Nova**：驱动按上游 `builtin-new` 构建，未修改驱动源码；管理器 APK 原样分发。
- **Goldzxcbug 补丁**：仅对 LineageOS 6.6.144 做 hunk 重定位（`scripts/apply_cgroup_kabi_patch.py`），不改变补丁语义。
- **AnyKernel3**：仅修改 `anykernel.sh` 的设备名与 boot 分区路径，用于 hummer。
- **NoMount**：构建时把上游 `kernel/src` 复制到 `fs/nomount/` 并在 `fs/Kconfig` / `fs/Makefile` 注册，源码未修改；用户态 `nm` / 元模块由用户自行安装，不随本仓库或 Release 分发。

## 免责声明

本项目仅供合法授权设备上的个人研究/自用。刷入第三方内核有变砖、数据丢失等风险，
使用者自行承担。第三方组件的使用条款以其上游许可证为准。
