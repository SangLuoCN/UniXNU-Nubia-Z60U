# NX721J · iOS 26.6.2 · RAM1 白苹果实测

**RAM1 记录已成功跨重启保留。** 当前最明确的异常在图形服务开始执行之后。画面交换与像素呈现计数均停在 3，随后至少 246.49 秒无增长。同期 PID 1 和内存盘仍持续活动。现有证据把问题缩小到启动界面交接及其依赖，尚不能指认哪一个进程或等待点造成停滞。

## 本轮身份与完整性

- [Windows 回执](../../../.local-build/nx26/r10-migration1/iphone-display1/device-ramlog1.NkLbcL/summary.json)、镜像、编译记录和回收页的编号一致。试验 ID 为 `84e8a0c6c097c1f93681fc5d69db2cc8`。镜像 SHA-256 为 `744066589d0083427687a69313605921d5ada86fded5da2f5081dd3bc2a5047e`。
- [回收窗口](../../../.local-build/nx26/ram1-recovery.BFNexo/capture/trace.bin) 的 SHA-256 为 `042f73220cf67f40d7b1a7173f1c39d2ddac6ce7769f90c03280088c4b43a821`。从分区与整盘两个视图分别读取，结束前再次复核。独立检查 136 个有效页的编号、地址、序号、尾标、CRC 和前页链，逐条比对解码结果，封尾后区域全零。
- [核验结果](../../../.local-build/nx26/ram1-recovery.BFNexo/analysis/validation.json)显示记录从交接点延续到 295.035105 秒，1,016 条事件，记录器丢弃计数为 0，正常封尾。封尾仅说明采样计时结束。不同事件有独立限额，例如 PID 1 非零系统调用返回只保存前 96 条，spawn 入口和返回合计上限 512 条。因此不能推断所有系统事件都被记录。
- 2026-12-30 15:21:31（UTC+8）完成[只读采集](../../../.local-build/nx26/ram1-recovery.BFNexo/capture/acquisition.json)并通知释放手机。已复核 [46 项文件清单](../../../.local-build/nx26/ram1-recovery.BFNexo/capture/files.json)、覆盖位图、主备 GPT、设备分区身份、写入和 discard 计数。旧持久卷 1,046,678 个已写页分为 514 个区间，双读一致，与 UniXNU1 回收副本相同。此前六个诊断窗口也完全相同。
- 留存 Recovery、dmesg 和 logcat 首尾快照。pstore 为空，last_kmsg 与 last_log 不存在。Recovery 内核的 PMIC 历史包含按键和硬复位记录，没有对应本轮的唯一标识。本轮完整 iOS 统一日志和 IPS 随内存卷重启丢失。旧 Data 中以前的激活错误、崩溃或 Setup 快照均未作为本轮运行证据。

## 启动时间线

秒数相对已验证根卷交接、诊断记录器启动时刻计算。进程执行返回 0 只确认内核的映像执行步骤成功，无法证明进程随后一直存活或服务已就绪。完整记录见[启动时间线](../../../.local-build/nx26/ram1-recovery.BFNexo/analysis/timeline.md)。

| 秒 | 阶段和结果 |
| ---: | --- |
| 0.000–0.038 | IOKitBSDInit 返回 0，存储驱动发布返回 2，内存盘完成种子导入及身份校验，进入 AA |
| 0.076–0.079 | 进入 Ab，BSD 设备已解析。PID 1 的 mount 返回 0 |
| 2.347–2.349 | 进入独立 Data 分支，13 项会话目录检查通过 |
| 2.351–10.508 | Wi-Fi 准备入口至 Metal 准备入口约 8.16 秒，随后启动继续推进 |
| 10.602–10.604 | DC 和 DD 均出现，launchd.ios 映像执行成功，PID 1 随后继续系统调用 |
| 12.939–14.219 | launchd_cache_loader、SpringBoard、backboardd、runningboardd 执行均返回 0。SpringBoard 为 13.686 秒，backboardd 为 14.061 秒 |
| 38.382–40.031 | lsd 和首个 datamigrator 执行返回 0 |
| 40.691–45.826 | 两个显示计数从 0/0 变为 3/3。只能定位到这个采样区间 |
| 45.241–53.594 | mobileactivationd、installd、PosterBoard 执行返回 0。没有捕获到激活状态值 |
| 89.312–91.599 | 187、188、189 齐全。准备请求已提交，工作线程已返回，input、prep、clocks 均为 0，phase=3，XO 已初始化 |
| 121.060 | 第二次 datamigrator 执行返回 0。未记录上一个实例的退出原因 |
| 281.229–292.316 | PID 1 系统调用计数到达 102,400。287.181 秒仍观察到内存盘写计数增加。最后一次显示采样仍为 3/3 |
| 295.035 | 日志正常封尾，无 E1/E2/E3 启动终止事件 |

## 关键判断

**显示停止推进早于 GPU 准备。** 首次采到 3/3 后，内存盘又增加 24,426 次写请求。最后累计读取 237 次、写入 25,473 次，所有采样 I/O 失败计数为 0，无 181 失败事件。驻留页采样峰值 650.91 MiB，低于 1280 MiB 上限。没有证据支持内存盘写满或整个内核停止运行。这里的写入是内存盘请求，与 Recovery 读取期间物理分区写入计数没有冲突。

[换帧计数](../../../.local-build/nx26/kernel/xnu-src/iokit/Kernel/MiniIOMobileFramebuffer.cpp#L2877)在请求成功排队时增加，[呈现计数](../../../.local-build/nx26/kernel/xnu-src/iokit/Kernel/MiniIOMobileFramebuffer.cpp#L3945)在写过像素时增加。数字 3 不能说明帧内容、面板实际显示或客户端调用是否被更早拒绝。两项同步停住，比起持续排队而显示积压，更应先核对是否有后续提交、请求是否在排队前被拒绝及 SpringBoard 是否完成就绪交接。GPU 的 120 秒延迟从更早的平台注册时计时，和本轮记录器的零点不同。其工作线程已返回，phase=3 也仅代表板级准备，不证明 Metal 已可用。

**没有观察到 Setup 执行。** [本轮跟踪列表](ram_trace26.py#L75)明确包含 /Applications/Setup.app/Setup。共观察到 10 种服务的 13 对执行请求与返回，均为 0，未出现 Setup 或 SBRendererService。本轮不能沿用上次 Software Update Complete 页的定因，也不能断言已跳过整个设置流程。

**两次迁移进程启动不足以判定挂死。** [本机 layout3](../../../.local-build/nx26/layout3-full-capture1/analysis/current-session-summary.json)也曾出现两个 datamigrator PID，随后 [backboardd 确认迁移完成并撤掉启动标志](../../../.local-build/nx26/layout3-full-capture1/analysis/backboardd-readable.txt#L971)。[K90 同版记录](../../../hackios-redmi-k90-annibale/hackios-xnu-userland/userland/src/inject/inject_sb26.c#L256)表明启动覆盖层会等待 SpringBoard 报告可交互。[K80 同版主线](../../UniXNU-zorn/docs/ios26-mainline.md#L737)在已有应用完成安装后恢复了两份迁移偏好，而 RAM1 为新内存卷并省略了应用暂存和旧迁移恢复，不能机械套用同一个完成条件。RAM1 没有采集迁移完成消息、用户会话返回或系统界面就绪回调，几个可能原因尚不能区分。

**其他错误需要保留但尚无因果证据。** 11.568 秒有一次未标明目标的 spawn 返回 2。74.652–75.728 秒出现三条 decmpfs 校验 EINVAL 样本，未记录解压获取失败。对本地同版 HFSX 根卷的 [属性与目录索引](../../../.local-build/nx26/ram1-recovery.BFNexo/analysis/compression-candidates.json)核对发现，类型 4 的 62,860 和 65,073 字节分别只匹配 PowerUI 两个充电预测模型，类型 9 的 96 字节有 533 个候选。事件没有文件路径和卷标识，无法唯一归因，且这些错误均晚于换帧停滞。

## 下一轮应补的证据

优先沿用 RAM1 的种子与显示配置，只增加能区分故障的记录。第一组取 [K80 SpringBoard 生命周期](../../../.local-build/nx26/kernel/xnu-src/EXTERNAL_HEADERS/zorn26/ZornSBLifecycle26.h)的 spawn、退出、异常和重启信息，并确认 backboardd 是否仍存活。第二组记录迁移等待与完成、插件宿主、用户会话、启动覆盖层解除。第三组取 [K80 已有显示进度](../../../.local-build/nx26/kernel/xnu-src/iokit/Kernel/MiniIOMobileFramebuffer.cpp#L4911)中的打开、开始、交换结束、首个返回值和首帧阶段，区分未请求、排队拒绝及等待完成。当前不建议继续改 Setup 偏好、重复触发 Home 或重置 Data。

本轮仅采集和离线分析，未重新引导或更改启动代码。RAM1 已非空，不能把原窗口当作下一轮的空白区。
