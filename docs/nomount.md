# NoMount 内建支持与验证记录

> 状态：**内核支持已实现，默认开启**（2026-12-03）  
> 开关：`enable_nomount=true`  
> 内核配置：`CONFIG_NOMOUNT=y`  
> 上游：`maxsteeel/nomount` v2.3.1 @ `dcd77d03e9912f397a586d7da81694d1628f170e`  
> 验证 Release：`lineage-24.0-20261127-hummer-sukisu-susfs-full-nomount-nft`

## 1. 为什么要内建

NoMount 的内核部分可以通过上游 Release 里的预编译 `nomount.ko` 加载，但那样有几个问题：

- LKM 必须和当前内核版本/ABI 匹配
- 会出现 `no symbol version for module_layout` 警告
- 内核更新后 LKM 可能失效，需要重新找匹配版本
- LKM 加载依赖模块签名/CRC 策略

内建 `CONFIG_NOMOUNT=y` 后，内核直接提供 VFS 重定向 API，元模块检测到后会跳过自己的 LKM。

**注意：内建只替换内核层。** 用户态的 `nm` 命令、模块扫描、`metamount.sh`、WebUI、UID 排除列表仍然来自 NoMount 元模块。

## 2. 分层关系

| 层 | 负责什么 | 来源 |
|---|---|---|
| 内核 | VFS 重定向、keyring API | 本仓库内建 `fs/nomount` |
| 用户态/元模块 | `nm`、扫描模块、开机注入、WebUI、UID 排除 | 用户安装 NoMount 元模块 |
| 管理器 | 安装模块、执行脚本、维护 metamodule 槽位 | SukiSU Nova |

`CONFIG_NOMOUNT=y` **不能替代元模块**。不装元模块时只能手动执行 `nm rule add`，规则也不会持久化。

## 3. 构建集成

开关：

```yaml
enable_nomount:
  type: boolean
  default: true
```

构建步骤：

1. 按 commit 克隆 NoMount 仓库
2. 校验 `kernel/src/Kconfig`
3. `scripts/integrate_nomount.py`：
   - 复制 `kernel/src/*` → `ws/common/fs/nomount/`
   - 在 `fs/Kconfig` 的最后一个 `endmenu` 前插入 `source "fs/nomount/Kconfig"`
   - 在 `fs/Makefile` 追加 `obj-$(CONFIG_NOMOUNT) += nomount/`
4. 合并 `config/hummer_nomount.config`：

```ini
CONFIG_NOMOUNT=y
```

5. 配置守卫检查：
   - `CONFIG_NOMOUNT=y`
   - `fs/nomount/nomount.c` / `nomount.h` 存在
   - `fs/Kconfig` / `fs/Makefile` 已注册
6. `build-info.txt` 写入：

```
nomount_enabled: true
nomount_mode: built-in
nomount_commit: dcd77d03e9912f397a586d7da81694d1628f170e
```

关闭 `enable_nomount=false` 时不会复制源码，也不会出现 `CONFIG_NOMOUNT`。

## 4. CRC 验证

CI 模式：`droidspaces-nomount`。

结果：

| 指标 | 结果 |
|---|---|
| 模块 CRC 失配 | **0 / 593** |
| 已有符号 CRC 变化 | **0** |
| 新增导出符号 | **0** |
| 移除导出符号 | **0** |

NoMount 不 `EXPORT_SYMBOL`，所以连新增符号都没有；`fs/nomount` 的代码完全内部化。

对比：

```
base syms    16760
nomount syms 16760
changed 0  added 0  removed 0
CONFIG_NOMOUNT=y
CONFIG_KEYS=y
CONFIG_MODVERSIONS=y
```

## 5. 真机验证

### 5.1 内建前的 LKM 模式

设备：OnePlus Ace 5 Pro / hummer，内核 `6.6.144-4k-g01ee97578159`。

安装 NoMount v2.3.1 元模块后：

```
/data/adb/metamodule -> /data/adb/modules/nomount
nm version -> 23 (785)
nomount 61440 0 - Live ... (O)
```

dmesg：

```
nomount: Loading LKM...
nomount: no symbol version for module_layout
Key type nomount registered
NoMount: Loaded successfully
nomount: boot completed safely.
```

功能测试：

```bash
nm rule add /system/etc/nomount-test.conf /data/local/tmp/nomount-real.conf
cat /system/etc/nomount-test.conf
# hello-from-nomount

ls -l /system/etc/nomount-test.conf
# 虚拟文件存在

mount | grep nomount
# 无挂载
```

删除规则后：

```
cat: /system/etc/nomount-test.conf: No such file or directory
```

UID 隔离：

```bash
nm uid add 20000
nm uid list   # [20000]
nm uid del 20000
nm uid list   # []
```

没有重启、没有 panic；OnePlus 上历史上 `nm uid add` 的崩溃没有复现。

同时 SUSFS 保持启用，未出现 BUG / Oops / panic，taint 仍为 4608。

### 5.2 内建模式

刷入 `-full-nomount-nft` 后应确认：

```bash
zcat /proc/config.gz | grep '^CONFIG_NOMOUNT=y'
nm version
dmesg | grep -i nomount
```

预期：

- `CONFIG_NOMOUNT=y`
- `nm version` 正常
- 不再出现 `nomount.ko` 的 LKM 加载、`no symbol version for module_layout`
- `nm rule add/list/del`、`nm uid add/del` 正常
- 元模块自动跳过 LKM

## 6. 使用

1. 安装 NoMount 元模块（当前 v2.3.1）。
2. 内核内建支持会被自动识别，元模块不会加载 `nomount.ko`。
3. 普通模块带 `system/` 文件时，由 NoMount 的 `metamount.sh` 扫描并通过 `nm rule` 注入，不产生 mount。

常用命令：

```bash
nm version
nm rule add /system/etc/foo.conf /data/local/tmp/foo.conf
nm rule add --whiteout /system/etc/bar.conf
nm rule list
nm rule del /system/etc/foo.conf
nm uid add <uid>
nm uid list
```

## 7. 注意事项

- **默认开启**：`enable_nomount=true`，包括定时构建；不想要时关闭开关。
- **仍然需要元模块**：内核只提供 API，不负责模块扫描和持久化。
- **只能有一个 metamodule**：NoMount 占用后不能再装 `meta-overlayfs`。
- **与 SUSFS 共存**：目前真机测试正常；历史上 OnePlus + SUSFS + UID 排除有过问题，升级后仍建议回归 `nm uid add/del`。
- **用户态许可证**：NoMount 用户态是 GPL-3.0，不随本仓库分发；内核部分 GPL-2.0。
- **Release 不带 NoMount 元模块**：用户需自行从上游安装。

## 8. 相关文件

| 文件 | 作用 |
|---|---|
| `scripts/integrate_nomount.py` | 复制源码并注册 `fs/nomount` |
| `config/hummer_nomount.config` | `CONFIG_NOMOUNT=y` |
| `.github/workflows/build.yml` | `enable_nomount` 开关、源码集成、配置守卫 |
| `.github/workflows/crc-test.yml` | `droidspaces-nomount` CRC 模式 |
| `THIRD_PARTY_NOTICES.md` | 许可证与对应源码说明 |
