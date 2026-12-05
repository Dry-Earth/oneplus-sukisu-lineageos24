# Droidspaces 容器内 GPU 加速（Mesa 27 / kgsl）

本文记录在 Android 的 Droidspaces 容器（Kali / Debian）里启用 Adreno GPU 硬件加速的完整方案。已经在 OnePlus Ace 5 Pro（hummer，LineageOS 24.0，Adreno 830）上实测通过，并复制到 `DryKali` 容器。

> 内核侧不需要任何改动：`msm_kgsl` / `msm_drm` 由官方 `vendor_dlkm` 提供，本仓库的 `Image` 保持原厂 ABI。这里全部是**容器用户态**配置。

## 前提

- 内核已加载 `msm_kgsl`，宿主机存在：
  - `/dev/kgsl-3d0`（468,0）
  - `/dev/dri/renderD128`（226,128）
- 容器配置开启 GPU 直通：

```ini
enable_gpu_mode=1
```

- 容器内核需支持 `GBM` / `surfaceless` EGL（标准 Linux 6.6 均可）。
- 不需要把宿主 SELinux 设为 permissive；实测 `Enforcing` 下 GPU 正常。

## 为什么要额外处理

Kali / Debian 仓库自带的 Mesa 版本与 Android 容器 GPU 层不匹配：

- Android 容器 GPU 方案使用 Mesa 27.0.0-devel（支持 Adreno / kgsl）
- `libEGL_mesa.so.0.0.0` 依赖 `libgallium-27.0.0-devel.so`
- `libgallium-27.0.0-devel.so` 依赖 `libLLVM.so.19.1`
- Kali 只带 `libLLVM.so.21/22`，没有 19.1
- Debian 的 `libLLVM19` 又依赖旧 ABI 的 `libxml2.so.2`，而新系统是 `libxml2.so.16`

结果就是 EGL 初始化失败、GLX 没有 visual，应用只能软件渲染。解决办法是两层：

1. 用 `lfdevs/mesa-for-android-container` 的 Mesa 27 覆盖系统 Mesa；
2. 用 `/opt/mesa27-compat` 补上 LLVM 19.1 与旧 libxml2，并通过 `ld.so.conf.d` 注入。

## 组成

| 组件 | 路径 | 说明 |
|---|---|---|
| Mesa 27 驱动 | `/usr/lib/aarch64-linux-gnu/` | 来自 `lfdevs/mesa-for-android-container`，含 `libgallium-27.0.0-devel.so`、`kgsl_dri.so`、Turnip |
| LLVM 19.1 | `/opt/mesa27-compat/lib/libLLVM.so.19.1` | Mesa 27 的硬依赖 |
| libxml2 旧 ABI | `/opt/mesa27-compat/lib/libxml2.so.2.9.14` + `libxml2.so.2` | Debian `libLLVM19` 的依赖 |
| 原始 deb 包 | `/opt/mesa27-compat/packages/*.deb` | 供自检脚本恢复 |
| ldconfig 注入 | `/etc/ld.so.conf.d/mesa27-compat.conf` | 内容为 `/opt/mesa27-compat/lib` |
| 安装脚本 | `/usr/local/bin/install-mesa` | 安装 / 升级 Mesa 27 |
| 自检脚本 | `/usr/local/sbin/mesa27-compat-verify` | 校验兼容层，必要时从 deb 恢复 |
| 环境变量 | 容器 `.env` | `MESA_LOADER_DRIVER_OVERRIDE=kgsl`、`TU_DEBUG=noconform` |

Mesa 27 的包会被 `apt-mark hold`，避免 `apt upgrade` 覆盖；`/opt/mesa27-compat` 不属于任何 dpkg 包，升级也不会删除。

## 部署步骤

以下命令在容器内以 root 执行（`droidspaces --name=<容器> enter`）。

### 1. 配置 GPU 直通与环境变量

容器配置文件（`/data/local/Droidspaces/Containers/<容器>/container.config`）：

```ini
enable_gpu_mode=1
env_file=/data/local/Droidspaces/Containers/<容器>/.env
```

`.env`：

```sh
MESA_LOADER_DRIVER_OVERRIDE=kgsl
TU_DEBUG=noconform
```

`MESA_LOADER_DRIVER_OVERRIDE=kgsl` 让 Mesa 走 Adreno KGSL 后端；`TU_DEBUG=noconform` 让 Turnip 在非 conformant 情况下也能启用。

重启容器后启动日志应出现：

```text
HW access: GPU
Env variables: 2 loaded
```

### 2. 安装 Mesa 27

```bash
/usr/local/bin/install-mesa
```

脚本会：

1. `apt-get install` 基础 Mesa 包（`libgl1-mesa-dri`、`libegl-mesa0`、`libglx-mesa0`、`mesa-vulkan-drivers`、`mesa-utils`、`libgbm1`）；
2. 从 GitHub release 下载 `mesa-for-android-container_<版本>_debian_trixie_arm64.tar.gz` 并解压到 `/`；
3. 执行 `ldconfig`；
4. `apt-mark hold` 上述包。

本次使用的版本：`mesa-27.0.0-devel-20261129-r1`。

> `install-mesa` 从 `lfdevs/mesa-for-android-container` 的 latest release 下载，不经过 GitHub API，避免未认证 rate limit。

### 3. 部署兼容层

如果同机已有配置好的容器，可以直接复制：

```bash
K=/data/local/Droidspaces/Containers/kali/rootfs
DK=/data/local/Droidspaces/Containers/DryKali/rootfs

mkdir -p "$DK/opt"
tar -C "$K" -cf - opt/mesa27-compat | tar -C "$DK" -xf -

mkdir -p "$DK/etc/ld.so.conf.d"
cp -a "$K/etc/ld.so.conf.d/mesa27-compat.conf" "$DK/etc/ld.so.conf.d/"

mkdir -p "$DK/usr/local/bin" "$DK/usr/local/sbin"
cp -a "$K/usr/local/bin/install-mesa" "$DK/usr/local/bin/"
cp -a "$K/usr/local/sbin/mesa27-compat-verify" "$DK/usr/local/sbin/"
chmod +x "$DK/usr/local/bin/install-mesa" "$DK/usr/local/sbin/mesa27-compat-verify"
```

兼容层约 142 MB，主要是 `libLLVM.so.19.1`（约 123 MB）。

### 4. 刷新链接缓存

```bash
ldconfig
/usr/local/sbin/mesa27-compat-verify
```

自检脚本会检查 `libgallium-*`、`libEGL_mesa`、`libLLVM.so.19.1`、`libxml2.so.2` 是否有未解析依赖，必要时从 `packages/*.deb` 自动恢复。

## 验证

```bash
# 依赖关系
ldd /usr/lib/aarch64-linux-gnu/libgallium-27.0.0-devel.so | grep -E 'LLVM|xml2'

# EGL / OpenGL / GLES（GBM + surfaceless，无需 X）
eglinfo -B

# Vulkan
vulkaninfo --summary
```

期望结果：

```text
libLLVM.so.19.1 => /opt/mesa27-compat/lib/libLLVM.so.19.1
libxml2.so.2    => /opt/mesa27-compat/lib/libxml2.so.2

EGL API version: 1.5
EGL client APIs: OpenGL OpenGL_ES
OpenGL renderer: Adreno (TM) 830
OpenGL version:  4.6 (Core Profile) Mesa 27.0.0-devel
OpenGL ES:       3.2

deviceName = Adreno (TM) 830
driverID   = DRIVER_ID_MESA_TURNIP
driverInfo = Mesa 27.0.0-devel
apiVersion = 1.4.368
```

`eglinfo` 的 `GBM platform` 和 `Surfaceless platform` 都应能创建上下文。

## 已知提示（均无害）

| 提示 | 原因 |
|---|---|
| `MESA-LOADER: failed to retrieve device information` | 容器只有 `renderD128`，没有 `/dev/dri/card0` |
| `MESA: error: Opening  failed: No such file or directory` | 同上，缺 card 节点 |
| `MESA: error: kgsl_pipe_get_param:109: invalid param id: 14` | KGSL 不支持该查询参数，Mesa 已回退 |
| `X11 platform: eglInitialize failed` | 容器没有运行 X server（`enable_x11=0` 或未装桌面） |
| `XDG_RUNTIME_DIR is invalid or not set` | 非登录 shell / 未建立 runtime dir |

需要 X11/GLX 桌面时，再开启 `enable_x11=1` 并安装桌面环境（如 XFCE）；仅 GBM/surfaceless/Vulkan 不需要。

## 已验证实例：DryKali

在 `DryKali` 容器上完成复制并验证：

- 容器系统：Kali GNU/Linux Rolling 2026.3
- 配置：`enable_gpu_mode=1`、`env_file=.../DryKali/.env`
- Mesa：`27.0.0-devel`，包已 hold
- 兼容层：`/opt/mesa27-compat` 142 MB
- 结果：EGL 1.5 / GL 4.6 / GLES 3.2 / Vulkan Turnip 1.4.368，全部 Adreno 830
- 根目录占用：约 1.0 GB → 1.7 GB
- SELinux：`Enforcing` 下正常

## 持久化与升级

- `apt upgrade` / `apt autoremove` 不会删除 `/opt/mesa27-compat` 和 `ld.so.conf.d` 配置。
- Mesa 包已 `apt-mark hold`，不会被仓库版本覆盖。
- 每次 apt/dpkg 操作后可运行 `mesa27-compat-verify` 复核；也可放入 `DPkg::Post-Invoke` 或 systemd oneshot。
- 如果将来容器 GPU 层升级到新的 `libgallium-28` 等，可能需要重新适配 LLVM 版本；`mesa27-compat-verify` 会在日志里报告未解析依赖。
- 容器 rootfs 被重建时 `/opt` 会丢失，需要重新执行本文步骤（`packages/*.deb` 也在 `/opt` 内，重建后需重新下载）。

## 回滚

```bash
rm -rf /opt/mesa27-compat
rm -f /etc/ld.so.conf.d/mesa27-compat.conf
ldconfig
apt-mark unhold libgl1-mesa-dri libglx-mesa0 libegl-mesa0 mesa-vulkan-drivers mesa-utils libgbm1
```

回滚后 OpenGL/EGL 会回到不可用状态，Vulkan 通常仍可用。

## 参考

- Mesa 构建来源：[`lfdevs/mesa-for-android-container`](https://github.com/lfdevs/mesa-for-android-container)
- Droidspaces：[`ravindu644/Droidspaces-OSS`](https://github.com/ravindu644/Droidspaces-OSS)
- 兼容层原始说明：容器内 `/opt/mesa27-compat/README.md`
