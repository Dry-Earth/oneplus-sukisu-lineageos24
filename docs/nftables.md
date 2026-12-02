# nftables 实现与验证记录

> 状态：**已实现并真机验证**（2026-12-02）  
> 默认：**关闭**（`enable_nftables=false`）  
> 验证 Release：`lineage-24.0-20261127-hummer-sukisu-susfs-full-nft-test`（prerelease）

## 1. 为什么不能直接开

`CONFIG_NF_TABLES` 会让 `struct net` 多出一个成员：

```c
/* include/net/net_namespace.h */
#if defined(CONFIG_NF_TABLES) || defined(CONFIG_NF_TABLES_MODULE)
	struct netns_nftables	nft;   /* 16 字节 */
#endif
```

`struct net *` 出现在大量导出函数签名里，成员插入后所有后续字段偏移改变。实测直接开：

| 指标 | 结果 |
|---|---|
| 导出符号 CRC 变化 | **2658 个** |
| 原厂模块失配 | **431 / 593** |
| 典型受影响模块 | `qca_cld3_*`、`mac80211`、`cfg80211`、`bluetooth`、`msm_kgsl`、`msm_drm`、`rmnet_core`、`sched_walt` |

所以不能通过 Kconfig 直接打开。

## 2. 实现方式

这个内核的 nf_tables 已经把绝大部分 per-net 状态放在 `struct nftables_pernet`（`net_generic` 分配）里，`struct net` 里只剩一个 8 位 `gencursor`。

补丁 `scripts/apply_nftables_netns_patch.py` 做三件事：

1. 从 `struct net` 删除 `struct netns_nftables nft;`
2. 给 `struct nftables_pernet` 增加 `u8 gencursor;`
3. 把全树 4 处 `net->nft.gencursor` 改为 `nft_pernet(net)->gencursor`

修改点：

```c
/* include/net/net_namespace.h */
-#if defined(CONFIG_NF_TABLES) || defined(CONFIG_NF_TABLES_MODULE)
-	struct netns_nftables	nft;
-#endif

/* include/net/netfilter/nf_tables.h */
 struct nftables_pernet {
 	...
 	u8	validate_state;
+	u8	gencursor;
 };

 static inline unsigned int nft_gencursor_next(const struct net *net)
 {
-	return net->nft.gencursor + 1 == 1 ? 1 : 0;
+	return nft_pernet(net)->gencursor + 1 == 1 ? 1 : 0;
 }

 static inline u8 nft_genmask_cur(const struct net *net)
 {
-	return 1 << READ_ONCE(net->nft.gencursor);
+	return 1 << READ_ONCE(nft_pernet(net)->gencursor);
 }

/* net/netfilter/nf_tables_api.c */
-	net->nft.gencursor = nft_gencursor_next(net);
+	nft_pernet(net)->gencursor = nft_gencursor_next(net);

/* net/netfilter/nf_tables_core.c */
-	bool genbit = READ_ONCE(net->nft.gencursor);
+	bool genbit = READ_ONCE(nft_pernet(net)->gencursor);
```

注意：`nft_pernet()` 原本定义在 `nft_gencursor_next()` 之后，补丁会把 `struct nftables_pernet` + `nft_pernet()` 移到前面，否则内联函数看不到完整类型。

这样 `struct net` 的类型定义与官方构建完全一致，不是“大小碰巧相同”。

## 3. 配置

`config/hummer_nftables.config`（全部内建 `=y`，因为项目只发 `Image`、不发 `.ko`）：

```ini
CONFIG_NF_TABLES=y
CONFIG_NF_TABLES_INET=y
CONFIG_NF_TABLES_NETDEV=y

CONFIG_NFT_NUMGEN=y
CONFIG_NFT_CT=y
CONFIG_NFT_CONNLIMIT=y
CONFIG_NFT_LOG=y
CONFIG_NFT_LIMIT=y
CONFIG_NFT_MASQ=y
CONFIG_NFT_REDIR=y
CONFIG_NFT_NAT=y
CONFIG_NFT_TUNNEL=y
CONFIG_NFT_QUEUE=y
CONFIG_NFT_QUOTA=y
CONFIG_NFT_REJECT=y
CONFIG_NFT_REJECT_INET=y
CONFIG_NFT_COMPAT=y
CONFIG_NFT_HASH=y
CONFIG_NFT_FIB=y
CONFIG_NFT_FIB_INET=y
CONFIG_NFT_SOCKET=y
CONFIG_NFT_OSF=y
CONFIG_NFT_TPROXY=y
CONFIG_NFT_DUP_NETDEV=y
CONFIG_NFT_FWD_NETDEV=y
CONFIG_NFT_FIB_NETDEV=y
CONFIG_NFT_REJECT_NETDEV=y
```

### 必须保持关闭

| 配置 | 原因 | 实测影响 |
|---|---|---|
| `CONFIG_NFT_SYNPROXY` | 会 `select CONFIG_SYN_COOKIES`，改变 `struct tcp_request_sock_ops` | 119 个符号 CRC 变化，`__skb_get_hash` 失配，`mac80211` / `qca_cld3` 受影响 |
| `CONFIG_SYN_COOKIES` | 同上（原厂配置本来就是 `n`） | 保持 `n` |
| `CONFIG_NF_FLOW_TABLE` | 会往 `struct net` 加 `struct netns_ft ft` | 破坏 `struct net` 布局 |
| `CONFIG_NFT_FLOW_OFFLOAD` | 依赖 `NF_FLOW_TABLE` | 不启用 |

代价：没有 nft `synproxy` 表达式，没有硬件 flow offload；普通 table / chain / rule / NAT / set / map / log / counter 等不受影响。

## 4. 构建集成

`build.yml` 新增输入：

```yaml
enable_nftables:
  type: boolean
  default: false
```

开启后：

1. 应用 `scripts/apply_nftables_netns_patch.py`
2. 合并 `config/hummer_nftables.config`
3. 构建守卫强制检查：
   - `CONFIG_NF_TABLES=y`
   - `SYN_COOKIES` / `NFT_SYNPROXY` / `NF_FLOW_TABLE` / `NFT_FLOW_OFFLOAD` 不能为 `y`
   - 源码里不能残留 `net->nft`
4. `build-info.txt` 写入 `nftables_enabled` / `nftables_synproxy`
5. 未指定 `tag_suffix` 时自动使用 `-nft-test`（prerelease，不占 Latest）

两种测试变体：

| tag | 内容 |
|---|---|
| `-nft-test` | 默认开关 + nftables（用于单独验证 nft） |
| `-full-nft-test` | 全开（cgroup / USB / BBR / NTSync / extras）+ nftables |

## 5. CRC 验证

CI 模式：`CRC (droidspaces-nftables)`（`crc-test.yml`）。

### 第一次：5 / 593

| 变体 | 模块失配 |
|---|---|
| `droidspaces`（对照） | 0 / 593 |
| `droidspaces-nftables` | **5 / 593** |

5 个模块全部卡在 `__skb_get_hash`（`mac80211`、`qca_cld3_*`）。根因是 `NFT_SYNPROXY` 连锁打开了 `SYN_COOKIES`，改变 `struct tcp_request_sock_ops`；genksyms 展开 `struct sk_buff` 时受影响，共 119 个已有 CRC 变化。

### 修复后：0 / 593

关闭 `NFT_SYNPROXY` / `SYN_COOKIES` 后重新构建：

| 指标 | 结果 |
|---|---|
| 模块 CRC 失配 | **0 / 593** |
| 已有符号 CRC 变化 | **0** |
| 新增导出符号 | **63** |
| `__skb_get_hash` | `0xfb31362b` → `0xfb31362b`（回到官方值） |

## 6. 真机验证（`-full-nft-test`）

设备：OnePlus Ace 5 Pro / hummer，LineageOS 24.0 20261127。

### 内核与配置

```
Linux 6.6.144-4k-g01ee97578159
#1 SMP PREEMPT Wed Dec 2 08:46:21 UTC 2026
```

```
CONFIG_NF_TABLES=y
CONFIG_NF_TABLES_INET=y
CONFIG_NF_TABLES_NETDEV=y
CONFIG_NFT_NAT=y
CONFIG_NFT_COMPAT=y
# CONFIG_SYN_COOKIES is not set
# CONFIG_NFT_SYNPROXY is not set
# CONFIG_NF_FLOW_TABLE is not set
CONFIG_CFS_BANDWIDTH=y
CONFIG_CGROUP_PIDS=y
CONFIG_USB_SERIAL_CH341=y
CONFIG_USB_SERIAL_CP210X=y
CONFIG_USB_SERIAL_PL2303=y
CONFIG_DEFAULT_TCP_CONG="bbr"
CONFIG_DEFAULT_NET_SCH="fq"
```

与 `-full` 的 `.config` 对比：**40 行差异，全部是 nftables 相关**。

### 模块与符号

- 原厂模块 CRC 拒绝：**0**
- 已加载模块：570 个
- 关键模块：`msm_drm` / `msm_kgsl` / `qca_cld3_peach_v2` / `camera` / `oplus_chg_v2` / `sched_walt` 全部正常
- nftables 内核符号：**1041 个**，包括 `nf_tables_newtable`、`nft_do_chain`、`nft_do_chain_ipv4` 等

### nftables 实际规则测试

设备没有自带 `nft`，临时使用 Debian `nft 1.1.7` + Kali rootfs 的 glibc，在 `unshare -n` 新网络命名空间里运行（不影响主机）：

```
table inet nftverify {
	set s {
		type ipv4_addr
		elements = { 192.0.2.1 }
	}

	chain input {
		type filter hook input priority filter; policy accept;
		tcp dport 12345 counter packets 0 bytes 0 accept
	}
}
```

创建 table / chain / rule / set / element → 查询 → 删除，全部成功；退出 netns 后规则自动消失。测试用的二进制、库、脚本已全部删除。

### cgroup 测试

CPU（`/dev/cpuctl`）：

```
cpu.cfs_period_us=100000
cpu.cfs_quota_us=50000
3 秒忙循环：
nr_periods 30
nr_throttled 29
throttled_time 1434966829 ns (~1.43s)
```

PID（cgroup v2）：

```
pids.max=1
第 1 个进程加入成功，第 2 个进程加入失败（rc=1）
pids.current=1
```

测试结束后临时 cgroup 全部删除，`cgroup.subtree_control` 恢复为原来的 `memory`。

### 日志

- 无 nftables 相关报错
- 无 Oops / BUG / panic / hung task / RCU stall
- WARNING 仅为已知项：`pmic_arb_wait_for_done`（原厂 SPMI）、`fsck.f2fs` linker、unprivileged eBPF Spectre 提示
- taint = 4608（WARN + OOT 模块），与稳定版一致

## 7. 使用

```bash
# 开启构建
enable_nftables=true

# 自动 tag
-nft-test          # 默认配置 + nft
-full-nft-test     # 全开 + nft

# 设备上确认
zcat /proc/config.gz | grep -E '^CONFIG_NF_TABLES=|^CONFIG_NFT_NAT='
nft list ruleset

# 基本规则
nft add table inet test
nft add chain inet test c '{ type filter hook input priority 0; }'
nft add rule inet test c tcp dport 22 counter accept
nft delete table inet test
```

LineageOS 默认没有 `nft` 命令；可以从 Magisk 模块或容器（Kali）里使用。内核支持本身不会改变 netd 的 iptables-legacy 行为。

## 8. 维护注意事项

1. 升级内核后先确认 `net->nft` 仍只有 4 处（`grep -rn 'net->nft'`），且 `struct netns_nftables nft` 仍是 `struct net` 里唯一的 nft 成员。
2. 不要开启 `NFT_SYNPROXY` / `SYN_COOKIES` / `NF_FLOW_TABLE` / `NFT_FLOW_OFFLOAD`。
3. 每次改动后先跑 `CRC (droidspaces-nftables)`，确认 **0 / 593** 再出正式版。
4. 如果未来内核把 `gencursor` 也移进 `nftables_pernet`，可以直接删掉这个补丁，只保留配置开关。

## 9. 相关文件

| 文件 | 作用 |
|---|---|
| `scripts/apply_nftables_netns_patch.py` | 构建期 ABI 补丁（带严格断言） |
| `config/hummer_nftables.config` | `NF_TABLES` / `NFT_*` 配置 |
| `.github/workflows/build.yml` | `enable_nftables` 开关、补丁步骤、配置守卫、tag |
| `.github/workflows/crc-test.yml` | `droidspaces-nftables` CRC 模式 |
