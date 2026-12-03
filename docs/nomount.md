# NoMount 内建支持：实现过程、使用教程与注意事项

> 状态：**内核支持已实现并真机验证**（2026-12-03）  
> 内核开关：`enable_nomount=true`（默认开启）  
> 内核配置：`CONFIG_NOMOUNT=y`  
> 上游：`maxsteeel/nomount` v2.3.1 @ `dcd77d03e9912f397a586d7da81694d1628f170e`  
> 验证 Release：`lineage-24.0-20261127-hummer-sukisu-susfs-full-nomount-nft`

## 1. NoMount 是什么

NoMount 是一个 **VFS 路径重定向框架**：

- 不产生真实 mount
- 直接拦截 `inode->i_op` / `i_fop`、目录遍历和文件打开
- 把文件/目录“注入”到系统路径，`/proc/mounts` 里看不到挂载
- 支持 whiteout、opaque 目录、按 UID 隔离

它由两部分组成：

| 层 | 内容 | 谁提供 |
|---|---|---|
| 内核 | VFS 重定向、keyring API | `fs/nomount`（本项目内建） |
| 用户态 | `nm`、`metamount.sh`、WebUI、UID 排除 | NoMount 元模块（用户安装） |

**内建 `CONFIG_NOMOUNT=y` 只替换内核层，不能替代元模块。**

## 2. 为什么内建，而不是继续用 LKM

NoMount 官方 Release 提供预编译 `nomount.ko`。LKM 路线的问题：

- 必须和当前内核版本/ABI 匹配
- 会出现 `no symbol version for module_layout`
- 内核更新后可能失效
- 依赖模块签名/CRC 策略

内建后：

- 直接编进 `Image`
- 元模块检测到内核 API 后**跳过自己的 `nomount.ko`**
- 不再有 LKM 版本匹配问题
- 仍然保留元模块的 `nm`、模块扫描、WebUI

## 3. 实现过程（2026-12-03）

### 3.1 固定上游版本

```
maxsteeel/nomount
v2.3.1
dcd77d03e9912f397a586d7da81694d1628f170e
```

固定 commit 而不是跟 `master`，保证构建可复现；升级时手动改 pin 并重新跑 CRC。

### 3.2 新增文件

| 文件 | 作用 |
|---|---|
| `config/hummer_nomount.config` | `CONFIG_NOMOUNT=y` |
| `scripts/integrate_nomount.py` | 复制源码并注册 `fs/nomount` |

`integrate_nomount.py` 做三件事：

1. 复制上游 `kernel/src/*` → `ws/common/fs/nomount/`
2. 在 `fs/Kconfig` 的最后一个 `endmenu` 前插入：

   ```kconfig
   source "fs/nomount/Kconfig"
   ```

3. 在 `fs/Makefile` 追加：

   ```make
   obj-$(CONFIG_NOMOUNT) += nomount/
   ```

并校验 `nomount.c` / `nomount.h` / `Kconfig` / `Makefile` 都存在。

### 3.3 构建工作流

新增输入：

```yaml
enable_nomount:
  type: boolean
  default: true
```

构建步骤：

1. 按 commit 克隆 `maxsteeel/nomount`
2. 校验 `kernel/src/Kconfig`
3. 运行 `scripts/integrate_nomount.py`
4. 合并 `config/hummer_nomount.config`
5. 配置守卫检查：
   - `CONFIG_NOMOUNT=y`
   - `fs/nomount/nomount.c` / `nomount.h` 存在
   - `fs/Kconfig` / `fs/Makefile` 已注册
6. `build-info.txt` 写入：

```text
nomount_enabled: true
nomount_mode: built-in
nomount_commit: dcd77d03e9912f397a586d7da81694d1628f170e
```

### 3.4 CRC 验证

新增 CI 模式：`droidspaces-nomount`。

结果：

| 指标 | 结果 |
|---|---|
| 模块 CRC 失配 | **0 / 593** |
| 已有符号 CRC 变化 | **0** |
| 新增导出符号 | **0** |
| 移除导出符号 | **0** |

对比：

```text
base syms    16760
nomount syms 16760
changed 0  added 0  removed 0
CONFIG_NOMOUNT=y
CONFIG_KEYS=y
CONFIG_MODVERSIONS=y
```

NoMount 不 `EXPORT_SYMBOL`，所以不会影响原厂模块。

### 3.5 发布全开版

```text
lineage-24.0-20261127-hummer-sukisu-susfs-full-nomount-nft
```

包含：

```text
SUSFS + Droidspaces + cgroup limits + NTsync + extras
+ USB serial + BBR 默认 + nftables + NoMount 内建
```

核心资产：

| 资产 | SHA-256 |
|---|---|
| `boot-20261127-sukisu-susfs.img` | `c5ccfd9469eba4a4dfb35302c291c05dc111192dd08aa18c1895f725cebc1f1b` |
| `AK3-…-20261127.zip` | `f9018176e1a1eb46e72d212e0eeef164c5ea87ba0e775f45e995c9770a8b43ab` |

### 3.6 真机验证

内核：

```text
Linux 6.6.144-4k-g01ee97578159
#1 SMP PREEMPT Thu Dec 3 04:25:21 UTC 2026
```

确认：

```text
CONFIG_NOMOUNT=y
nomount NOT in /proc/modules
```

说明 LKM 没有被加载，走的是内建。

dmesg：

```text
Key type nomount registered
NoMount: Loaded successfully
nomount: Kernel API ready (post-fs-data)
nomount: Injection started
nomount: Injection completed
nomount: boot completed safely.
```

没有：

```text
Loading LKM...
no symbol version for module_layout
```

`nm version`：

```text
23
```

注入测试：

```bash
echo hello-builtin-nomount > /data/local/tmp/nm-real.conf
nm rule add /system/etc/nm-test.conf /data/local/tmp/nm-real.conf
cat /system/etc/nm-test.conf
# hello-builtin-nomount

mount | grep nomount
# 无输出（没有产生挂载）
```

删除规则后虚拟路径消失。

UID 测试：

```bash
nm uid add 20000
nm uid list    # [20000]
nm uid del 20000
nm uid list    # []
```

没有重启、没有 panic。

SUSFS：

```bash
ksud susfs status
# true
```

全开功能同时验证：

| 功能 | 结果 |
|---|---|
| BBR / fq | `bbr` / `fq` |
| cgroup CPU | `nr_throttled=19/20` |
| nftables | 1041 个内核符号 |
| TTL / NTFS3 | 已注册 |
| USB 串口 | `ch341-uart` / `cp210x` / `pl2303` |
| NTSync | `/dev/ntsync` |
| 原厂模块 CRC 拒绝 | 0 |

## 4. 使用教程

### 4.1 前提

- 内核已包含 `CONFIG_NOMOUNT=y`（本仓库全开版或默认版）
- 已安装 **NoMount 元模块 v2.3.1**

元模块不随本仓库 Release 分发，需要从上游安装：

```text
https://github.com/maxsteeel/nomount/releases
```

### 4.2 安装元模块

1. 在 SukiSU 管理器里安装 NoMount 模块 ZIP。
2. 重启手机。
3. 确认 metamodule 槽位：

   ```bash
   ls -l /data/adb/metamodule
   # -> /data/adb/modules/nomount
   ```

4. 确认内核支持：

   ```bash
   nm version
   zcat /proc/config.gz | grep '^CONFIG_NOMOUNT=y'
   dmesg | grep -i nomount
   ```

   预期：`nm version` 有输出，dmesg 没有 `Loading LKM` / `no symbol version for module_layout`。

### 4.3 模块文件自动注入

带 `system/`、`vendor/`、`product/` 等目录的普通模块：

1. 正常通过管理器安装。
2. 重启。
3. NoMount 的 `metamount.sh` 扫描模块并生成 `nm rule`。
4. 模块文件出现在系统路径，但不产生 mount。

检查：

```bash
nm rule list
```

注意：

- 只能有一个 metamodule；NoMount 占用后不能再装 `meta-overlayfs`。
- `skip_mount`、`disable`、`remove` 的模块会被 NoMount 跳过。
- 如果模块没有 `system/` 文件，只需要脚本/Zygisk/LKM，不需要 NoMount 介入。

### 4.4 CLI 常用命令

| 命令 | 作用 |
|---|---|
| `nm version` | 查看内核 API 版本 |
| `nm rule add <vpath> <rpath>` | 把真实文件/目录注入到虚拟路径 |
| `nm rule add --whiteout <vpath>` | 隐藏虚拟路径 |
| `nm rule add --opaque <vdir> <rdir>` | 用 `rdir` 替换整个目录内容 |
| `nm rule list` | 列出规则 |
| `nm rule del <vpath>` | 删除规则 |
| `nm rule clear` | 清空所有规则 |
| `nm uid add <uid>` | 让指定 UID 看到原版文件系统 |
| `nm uid del <uid>` | 移除 UID 隔离 |
| `nm uid list` | 列出隔离 UID |
| `nm uid clear` | 清空隔离 UID |
| `nm uid block_isolated on/off` | 阻挡 Android isolated 进程（90000-99999） |
| `nm clear all` | 清空规则和 UID |

示例：

```bash
# 把修改后的配置文件注入到系统路径
nm rule add /system/etc/audio.conf /data/local/tmp/audio.conf

# 隐藏文件
nm rule add --whiteout /system/etc/secret.xml

# 让某个 App 看到原版系统
nm uid add 10256

# 删除规则
nm rule del /system/etc/audio.conf
```

**手动 `nm rule` 不会持久化**；重启后消失。持久化由 NoMount 元模块在开机时完成。

### 4.5 WebUI

NoMount 元模块自带 WebUI：

- 查看内核状态
- 热加载/卸载模块
- App 排除（UID 隔离）
- 全局清空规则

入口在 SukiSU 管理器的模块页面。

### 4.6 关闭 / 卸载

关闭 NoMount：

```bash
touch /data/adb/modules/nomount/disable
# 重启
```

或在管理器里禁用模块。  
内核里的 `CONFIG_NOMOUNT` 仍存在，但没有规则时基本是惰性的。

卸载：

- 管理器里卸载 NoMount 元模块
- 或删除 `/data/adb/modules/nomount` 和 `/data/adb/metamodule`
- 重启

## 5. 注意事项

### 5.1 默认开启

`enable_nomount=true` 是默认值，包括定时构建。  
不想要时把开关设为 `false`，重新构建；关闭后不会复制源码，也不会出现 `CONFIG_NOMOUNT`。

### 5.2 仍然需要元模块

内建只提供内核 API。没有元模块时：

- 没有 `nm` 命令
- 不会自动扫描模块
- 规则不会持久化

### 5.3 和 SUSFS 的关系

两者可以共存，但定位不同：

| | SUSFS | NoMount |
|---|---|---|
| 目标 | 隐藏 root/模块痕迹 | 不产生 mount 也能注入 |
| 实现 | 路径、kstat、mount、SELinux | VFS inode/file ops |
| 是否产生 mount | 隐藏已有 mount | 完全不产生 |

避免：

1. **同一个路径同时用 `sus_path` 和 `nm rule`**：结果取决于谁先处理，不要双写。
2. **同一个 App 同时配 SUSFS UID 过滤和 `nm uid add`**：选一个。
3. **同时装两个 metamodule**：NoMount 和 meta-overlayfs 只能二选一。

历史上 OnePlus + SUSFS + NoMount UID 排除出现过重启（issue #65 / #67），当前 v2.3.1 在 hummer 上验证正常；升级 NoMount/SUSFS/内核后仍建议回归：

```bash
nm uid add 20000
nm uid del 20000
```

### 5.4 LKM 文件还在，但不会加载

安装过 LKM 版本的模块目录里可能仍有：

```text
/data/adb/modules/nomount/lkm/nomount.ko
```

内建内核下它只是备份，**不要手动 `insmod`**；否则会变成 LKM + 内建同时存在，徒增风险。

### 5.5 升级顺序

- 本仓库升级 NoMount pin：改 `NOMOUNT_COMMIT`，先跑 CRC，再构建
- 上游元模块升级：先在测试机验证，再日常使用
- 内核更新：确认新内核仍有 `CONFIG_NOMOUNT=y`；如果关闭，元模块会回退到 LKM
- 升级后检查 `nm version`、`nm uid add/del`、模块文件是否仍被注入

### 5.6 故障兜底

如果刷入后异常：

1. 管理器里禁用 NoMount 模块
2. 或 recovery 创建：

   ```text
   /data/adb/modules/nomount/disable
   ```

3. 或刷回上一个 `-full-nft` 内核
4. 内核没有规则时基本惰性，通常不会阻止开机

### 5.7 许可证

- NoMount 内核部分：GPL-2.0
- NoMount 用户态/元模块：GPL-3.0
- 本仓库只分发内核部分，不包含元模块
- 详见 [`THIRD_PARTY_NOTICES.md`](../THIRD_PARTY_NOTICES.md)

## 6. 相关文件

| 文件 | 作用 |
|---|---|
| `scripts/integrate_nomount.py` | 复制源码并注册 `fs/nomount` |
| `config/hummer_nomount.config` | `CONFIG_NOMOUNT=y` |
| `.github/workflows/build.yml` | `enable_nomount` 开关、源码集成、配置守卫 |
| `.github/workflows/crc-test.yml` | `droidspaces-nomount` CRC 模式 |
| `THIRD_PARTY_NOTICES.md` | 许可证与对应源码说明 |

## 7. 验证时的一个设备状态

验证时 `/data/adb/modules` 里只有 `nomount`，之前的 `droidspaces`、`droidspaces_lkm`、`zygisk_lsposed` 不在。  
NoMount 安装脚本不会删除其他模块；如果这不是有意为之，需要重新安装这些模块后再观察 NoMount 的自动注入。
