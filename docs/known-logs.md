# 三条良性日志判定：pmic / fsck.f2fs / unprivileged eBPF

真机 `dmesg` 里经常能看到下面三条。它们都不是本仓库编译的 `Image` 引入的故障，**不需要修**；本文记录原文、触发原因、影响和可选处理方式，避免以后重复排查。

| 日志关键字 | 来源 | 性质 | 建议 |
|---|---|---|---|
| `pmic_arb_wait_for_done` | 原厂 SPMI/PMIC 模块 | 硬件节点不应答导致的 probe 超时 | 不要修 |
| `fsck.f2fs: linker: Warning` | AOSP 用户态 linker | 启动早期 linker 配置未就绪 | 不要修 |
| `Unprivileged eBPF is enabled` | arm64 Spectre-BHB 缓解代码 | 安全姿态提示 | 可选加固 |

---

## 1. `pmic_arb_wait_for_done`

### 原始日志

```text
spmi spmi-0: pmic_arb_wait_for_done: 0xd 0x104: transaction failed (0x3)
WARNING: CPU: 6 PID: 81 at drivers/spmi/spmi-pmic-arb.c:312
  pmic_arb_wait_for_done+0x134/0x16c [spmi_pmic_arb]
...
pmic-spmi: probe of 0-0d failed with error -5
```

### 原因

Qualcomm SPMI/PMIC 仲裁器访问从地址 `0x0d` 的寄存器 `0x104` 时等不到完成位，状态 `0x3` 表示 transaction failure，驱动因此打印 `WARN`，probe 返回 `-EIO`（-5）。

- 设备树里声明了 `qcom,spmi-pmic` 节点（`0x04` / `0x0d`），但这块板上的 PMIC 组合并不在该地址响应。
- `spmi_pmic_arb` / `qcom_spmi_pmic` 属于 **vendor_dlkm 里的原厂模块**，本仓库只编译 `Image`，不参与这些模块的构建。
- `CONFIG_MFD_SPMI_PMIC=m` 也是从官方 `boot.img` 提取的配置，官方 stock boot 同样会打印。

### 影响

无。充电、电量、温度、振动分别走 `qti_pmic_glink`、`qcom_spmi_adc5_gen3` 等驱动，功能正常。该 WARN 只在对应启动时把内核标记为 `W`（warning taint）。

### 结论

**不要修。** 为消掉它去关闭 `CONFIG_MFD_SPMI_PMIC`、修改 DTB 或屏蔽 `spmi-pmic-arb`，可能连带影响电源管理，收益为负。

---

## 2. `fsck.f2fs` 的 linker 警告

### 原始日志

```text
init: [libfs_mgr] Running /system/bin/fsck.f2fs -a -c 10000 --debug-cache /dev/block/by-name/metadata
fsck.f2fs: linker: Warning: failed to find generated linker configuration from "/linkerconfig/ld.config.txt"
...
fsck.f2fs: Info: No error was reported
```

### 原因

`fsck.f2fs` 是动态链接的 Android 程序，使用 bootstrap linker（`/system/bin/bootstrap/linker64`）。init / fs_mgr 在启动早期、或在独立 mount namespace 中调用它时，init 生成的 `/linkerconfig/ld.config.txt` 尚未生成或不可见，linker 回退到默认搜索路径并打印 Warning。

- 这是 AOSP 自带行为，不是内核日志，也不代表文件系统损坏。
- 紧跟着的 `Info: No error was reported` 说明 fsck 实际执行完成，`/metadata` / `/data` 正常。

### 影响

无。要彻底消除只能调整 init 的调用时机或把 fsck 静态链接，没有实际收益。

### 结论

**忽略。**

---

## 3. unprivileged eBPF 的 Spectre 提示

### 原始日志

```text
WARNING: Unprivileged eBPF is enabled, data leaks possible via Spectre v2 BHB attacks!
```

### 原因

来自 arm64 的 `arch/arm64/kernel/proton-pack.c`：

```c
#ifdef CONFIG_BPF_SYSCALL
#define EBPF_WARN "Unprivileged eBPF is enabled, data leaks possible via Spectre v2 BHB attacks!\n"
void unpriv_ebpf_notify(int new_state)
{
	if (spectre_v2_state == SPECTRE_VULNERABLE ||
	    spectre_bhb_state != SPECTRE_MITIGATED)
		return;

	if (!new_state)
		pr_err("WARNING: %s", EBPF_WARN);
}
#endif
```

触发条件是两个同时成立：

1. `kernel.unprivileged_bpf_disabled = 0`，即允许非特权进程加载 eBPF 程序；
2. CPU 的 Spectre-BHB 缓解处于 `SPECTRE_MITIGATED`。

eBPF 程序运行在内核上下文，理论上可绕过 BHB 缓解做 Spectre-v2 侧信道读取，因此内核打印这条提示并在 `spectre_v2` sysfs 中报告 vulnerable。它**不是错误**，不会触发 panic，也不影响功能。

当前内核配置没有开启 `CONFIG_BPF_UNPRIV_DEFAULT_OFF`，所以设备上读到：

```text
kernel.unprivileged_bpf_disabled = 0
```

### 影响

仅为理论攻击面。Android 自身的 netd / bpfloader 等以 root/system 身份加载 BPF，不依赖非特权开关。

### 可选加固

```bash
# root shell
echo 2 > /proc/sys/kernel/unprivileged_bpf_disabled

# 或等价写法
sysctl -w kernel.unprivileged_bpf_disabled=2
```

- 用 `2` 而不是 `1`：`1` 在本次开机内不可逆；`2` 之后仍可改回 `0`。
- 只有少数以普通应用身份加载 eBPF 的第三方工具会受影响。

持久化（示例，写入任意开机执行的模块 `service.sh`）：

```sh
#!/system/bin/sh
[ -w /proc/sys/kernel/unprivileged_bpf_disabled ] && \
    echo 2 > /proc/sys/kernel/unprivileged_bpf_disabled
```

或者在下次构建时加入：

```text
CONFIG_BPF_UNPRIV_DEFAULT_OFF=y
```

### 结论

**可以不动。** 如果希望减少攻击面，可按上面的方式设为 `2`；不需要就不要改。

---

## 复现与检查

```bash
# 当前内核是否允许非特权 BPF
cat /proc/sys/kernel/unprivileged_bpf_disabled

# 本次启动的日志
dmesg | grep -E 'pmic_arb_wait_for_done|fsck\.f2fs|Unprivileged eBPF'

# 通过 LogBox 导出的日志
grep -rE 'pmic_arb_wait_for_done|fsck\.f2fs|Unprivileged eBPF' \
    /sdcard/Download/LogBox/ 2>/dev/null

# 本次启动的 taint
cat /proc/sys/kernel/tainted
```

## taint 说明

`taint=4608` = `0x1200`：

| 位 | 值 | 含义 |
|---|---|---|
| bit 9 | 512 | staging driver |
| bit 12 | 4096 | unsigned module |

来自第三方 / OOT 模块，与上面三条日志没有直接因果关系。`pmic` 的 WARN 只在触发它的那次启动额外置 `W` 位（256）。
