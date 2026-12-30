# UniXNU1 实机停在苹果标志与 bC

## 结论

[用户拍摄的屏幕](../../../.local-build/nx26/unixnu1-recovery1/screen.jpg)能辨认出苹果标志和两位七段码 bC。当前证据确认延迟执行的内核线程在等候 120 秒之后，已经从 GPU 准备请求函数返回。屏幕未显示桌面，也没有本轮证据证明设置助手已启动、已跳过或已完成。不能从 bC 定位阻塞进程。

## 参考实现

- [K80 同版 23G90 对照](../../UniXNU-zorn/docs/evidence/k80-ios26-buddy-seed-control-23g90.json#L122)的一轮已经确认挂载根卷并验证应用暂存，末屏仍是苹果标志。该试验没有验证 Setup 助手交互。K80 使用了串口和相机，不能仅凭相似画面将启动深度照搬到本机。
- [K90 同版记录](../../../hackios-redmi-k90-annibale/hackios-xnu-userland/userland/src/inject/inject_sb26.c#L256)说明，backboardd 会在 SpringBoard 报告可以交互前保留苹果标志。屏幕可能尚未完成交接。记录不足以证明本轮 backboardd 已启动。
- [houji 的 r66、r67](../../UniXNU-houji-ios27/docs/progress-2026-11-13.md#L1150)分别出现过更新页面消失后白苹果、补齐密钥存储状态后显示锁屏。这是不同系统版本的排查方向，本机已编入 MiniAppleKeyStore，不能据此认定同一缺陷。

## 本轮证据

[桥接回执](../../../.local-build/nx26/r10-migration1/iphone-display1/device-unixnu1.jmYMCT/summary.json)与本地镜像摘要一致，SHA-256 为 `9c7293b33b6edf4ada451d1cb34e51738f6acfa4c06bf6e9a59e6dd098b6e361`。本轮 trial ID 为 `88fa8b831878f9a84824ec973d526cfb`。已核对打包清单、内核摘要、实际生成的 GPU 源码和本轮编入的七段码字形表。详细结果见[核验记录](../../../.local-build/nx26/unixnu1-recovery1/verification.json)。

1. [生成的内核线程](../../../.local-build/nx26/r10-migration1/iphone-display1/build-unixnu1/progress/gpu-start/NX721JGpuRootPlatform26.cpp#L649)按顺序等待 120000 ms、画 0xBB、调用 stageGpuOnly、打印提交结果、画 0xBC，然后释放对象并结束。该函数只尝试提交准备工作。实测内核中两个阶段调用的立即数也分别为 0xBB 和 0xBC。
2. [主机回归](../../../.local-build/nx26/unixnu1-recovery1/deferred-check.log)通过了提交成功及失败两条路径，两者都会显示 0xBC。此码不包含返回值，不表明 GPU 硬件已完成准备或 Metal 已工作，也不是 panic 原因码。
3. [七段显示函数](../../../.local-build/nx26/kernel/xnu-src/osfmk/arm64/houji_recovery26.c#L131)在 1116×2480 面板底部清空 x=238–877、y=2000–2479，然后绘制两位码。该范围与[早期六位进度码](../../../.local-build/nx26/unixnu1-recovery1/NX721JProgress26.inc)的中央区域重叠。即使早期进度曾经显示，照片也无法还原被覆盖的内容。该线程和用户态启动可以并行，看到它不能推断系统恰好卡在此函数。
4. [实际引导配置](../../../.local-build/nx26/r10-migration1/iphone-display1/NX721J-23G90-R10-UniXNU1/checks/isolated.json)使用独立 4 GiB HFSX 内存卷，RAM 数据页上限 1280 MiB，关闭了持久化迁移恢复与完整系统应用暂存。是否挂载成功、是否耗尽内存和首次用户会话建立情况未观测到。完整应用清单也不能与上一轮等同。

## 日志采集和证据边界

2026-12-30 14:55:21（UTC+8）完成 Recovery 只读采集和校验，随后通知释放设备。[采集回执](../../../.local-build/nx26/unixnu1-recovery1/capture/acquisition.json)及[44 项文件清单](../../../.local-build/nx26/unixnu1-recovery1/capture/files.json)保存在本地。

- 设备配对摘要、Recovery 模式、unixnu 对应的 sda13 位置与长度、未挂载状态、两份 GPT 摘要均已核对。读取期间写入和 discard 计数未变。
- 保留 Recovery 日志、dmesg、logcat 首尾两次快照，另含可读取的 Recovery 附加文件、属性、FDT、分区信息等。pstore 为空，/proc/last_kmsg、/cache/recovery/last_log 不存在。Recovery 的 PMIC 历史含硬复位与电源键事件，缺少与本轮 iOS 对应的唯一标识，不能归因于自动重启或看门狗。
- 原持久化 Data 的固定种子、33 页元数据、1,046,678 个覆盖页的 514 个区间可完整重建。设备侧两轮独立读取的摘要与本地解压内容一致，全部区间与 buddy1 相同，使用独立 APFS 克隆保留。可复用旧日志解码作为历史对照，无法从同一份持久化数据中提取新的本轮 iOS 事件。
- 6 个追踪窗口均与上轮相同，R10 窗口仍为 `aa74189e34431507fa1abaeb2d3e6d22`。核对[编入本版的追踪条件](../../../.local-build/nx26/unixnu1-recovery1/NX721JTraceStore26.inc)可知，写入要求物理 Data 模式 2 且计时为 300 秒，本版物理模式为 0 且计时为 0。两个条件都不满足。
- 进入 Recovery 后内存卷内容已丢失。本次没有取到本轮 iOS 统一日志、崩溃报告或运行中的进程状态。未将上轮的 Activation、触控帧数、渲染服务崩溃当作本轮证据。

## 优先排查顺序

下一轮优先保留独立内存卷，在不覆盖彼此的位置显示启动主线和 GPU 线程结果，并用可用的实时通道或连续录像留证。按顺序观察内存盘导入、BSD 设备解析、HFSX 挂载和模板检查、PID 1 切换到 launchd、用户会话、backboardd 与 SpringBoard 启动以及首帧交接。另记录 RAM 驻留峰值、首次分配失败和 I/O 错误。只有确认已进入 Setup 后，才有依据继续分析更新完成页。此次没有修改启动代码、重置 Data、引导新镜像或写入手机。
