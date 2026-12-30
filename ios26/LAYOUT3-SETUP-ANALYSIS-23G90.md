# iOS 26 更新完成页面停留：本轮实机分析

后续已按本报告及 NX769J 方案修复触控类型分类和高度铺满逆映射，生成
新的 touch4 候选并完成主机检查，尚未实机引导。见
`TOUCH-REPORT-REPAIR-23G90.md`；本文保留 layout3 的原始运行结论。

## 范围与结论

本报告只分析用户明确指定的 **iOS 26.6.2 / 23G90**，不使用 iOS 27 的运行日志代替本轮证据。用户说明 26 与所附示例照片表现相同；照片本身不作为本轮 26 的版本或像素验收证据。

本轮日志直接确认进入 `BuddyUpdateFinishedController` 后没有记录切换到下一个设置控制器。现有证据指向三项分别存在的问题：

1. **触控解析大量丢弃报告**，会直接影响点击和上滑可靠性。
2. **运行时设置流程仍要求 activation**，磁盘上的 Setup 完成偏好没有使运行时认为设置已完成。
3. **GPU 准备入口已经修好并执行成功，但完整 Metal 渲染器仍不可用**，不能把准备成功等同于背景和特效恢复。

没有证据证明系统再次回退成 iPod，也没有证据证明此次是 SpringBoard/backboardd 反复崩溃导致的全系统卡死。Continue 按钮为何不可见、是否存在但禁用，需要运行时视图／布局与主线程状态才能精确确认，Recovery 持久日志不包含这些完整信息。

## 采集与旧日志清理

于 2026-12-30 05:42:00（UTC+08:00）完成 Mac 直连 Recovery 只读采集，并立即通知用户手机已释放。

- 设备配对摘要、Recovery 身份、`unixnu → sda13`、分区起始和大小、未挂载状态以及 GPT 固定摘要均核对通过。
- 完整可重建 4 GiB 逻辑 Data：固定种子、33 页元数据、全部 **1,046,668 个已写页面**，共 **514 个区间**。
- 每个区间从手机两次读取摘要一致；本地压缩解码校验通过；元数据和 R10 追踪区稳定；分区写入／discard 计数未变。
- 已保存 R6/R7/R8/R9/R9B/R10 六个保留追踪窗口、可读取的 Recovery 日志／dmesg、启动及分区属性、FDT 和 Recovery 附加文件。
- `/proc/last_kmsg`、`/cache/recovery/last_log` 不存在，pstore 为空；不能声称已获得这些缺失内容。
- 本地回放 HFS journal 17 个事务并提取 898 个日志文件、315,480,345 字节。所有回放都在内存／本地副本进行。
- 统一日志解码 **2,087,639 条事件**；按新 boot UUID 提取本轮 **198,540 条事件**。

按用户要求，已删除此前六轮 iOS 26 的原始采集和解码／提取副本，清理当时实际释放 3,333,083,136 字节，约 3.1 GiB。源码、构建镜像、引导回执和本轮数据保留。新采集使用独立 APFS 克隆，与已删除旧目录没有文件依赖；完成采集后又离线移除不被本轮索引引用的压缩流，文件缩小 582,812,231 字节。整理后的当前覆盖文件 **2,084,687,723 字节**，全部本轮区间再次解压校验通过。

完整原始数据仍可重建、补提文件，不需要再次连接手机。清理明细在 `cleanup.json`，采集证据在 `capture/acquisition.json`、`capture/files.json`，本地整理在 `capture/local-compaction.json`。

## 本轮身份和修复效果

新会话 UUID：`58DBE451-C9B4-4CBF-A189-C53410792278`。

关联镜像：`NX721J-23G90-R10-iPhone17Pro-layout3`，SHA-256：
`e6b6bf93ce4aebe0cd7d250f0de8fa785f5678634ecfa36a1f2ba63bdd2cabdd`。

关联依据是本轮桥接一次引导回执、新会话 UUID、相符的型号和新增 owner 复用运行日志；不是从设备直接读出了镜像摘要。R10 保留追踪窗口的 trial ID 与 layout3 不同，因此没有把它当作本轮新运行的证据，见 `trace-association.json`。

本轮内核记录：

```
NX721J IPHONE DISPLAY model=iPhone18,1 logical=1206x2622 scale=3 dpi=460 panel=1116x2480 stride=4464
```

BackBoard 同一会话确认主屏 `1206×2622、3×`。Data 的 MobileGestalt artwork 字典已包含：

```
ArtworkDisplayGamut = sRGB
ArtworkDeviceScaleFactor = 3
ArtworkDeviceSubType = 2622
ArtworkDeviceIdiom = phone
```

这证明新增素材属性已被系统消费。`home-button-type=2` 已在实际 boot.img 中离线解包核对，但本轮持久日志没有直接打印该 MG 答案，不把其手势效果写成已实机验收。

## 页面是怎样进入的

按同一 boot UUID 和 machTimestamp 排序：

| machTimestamp | 进程 | 关键记录 |
| --- | --- | --- |
| 7548110139 | SpringBoard | `FBSServiceMilestoneDataMigrationCompleted` |
| 7607660842 | SpringBoard | `MobileActivation says the device is: [Unactivated], state is 1` |
| 7734823979 | SpringBoard | `Setup mode state did change - required reason: activation` |
| 7827191186 | Setup | `Device is not activated: Unactivated`，错误 -8 |
| 7839772960 | Setup | `Missing or corrupt data when restoring migration state!` |
| 7843969049 | Setup | `Starting initial flow with BuddyUpdateFinishedController...` |
| 7845697752 | Setup | `Setup showing controller BuddyUpdateFinishedController` |
| 8944355945 | SpringBoard | `_finishUIUnlockFromSource: HomeButton` |

系统墙钟在启动中回调，不能按日志文件名中的日期或显示时间推断先后，因此这里保留原始单调时钟值。

结论：已经画出更新完成页，后续 Home 事件也到达了 SpringBoard，但 Home 事件并不等于点中了 Continue 或完成了整个设置流程。磁盘 `com.apple.purplebuddy.plist` 仍有 SetupDone/SetupFinishedAllSteps，运行时却明确要求 activation；只反复写完成标志不能作为完成正常设置流程的证据。

同时已有 DataMigrationCompleted 里程碑，不能仅凭 migration-state 告警就判定所有系统迁移死锁。

## 触控：当前最具体的交互缺陷

内核已完成 Goodix 9916R 握手、事件地址解析、HID 注册：

```
9916R running event=0x10308 ... normalized 17856x39680
state=4
```

BackBoard 随后记录 `digitizer attached` 和 `acquired main display digitizer`，设备为 `ZornTouchEventService26`，SPI，built-in、authenticated。它不是“完全没有移植触控”的状态。

但开始触摸后，内核反复出现：

```
discard result=4 status=80 count=1
polls=20000 frames=42 errors=104 active=0
polls=22500 frames=63 errors=160 active=0
```

`NXGoodix::Result` 中 **4 是 Unsupported**。当前 `NX721JGoodix26.h` 在合法帧的每个接触点上执行：

```
if ((q[0] & 15) != 0) return Result::Unsupported;
```

结合这批 `status=0x80、count=1` 的日志及解析分支，可以确定存在接触类型被拒绝，而非所有失败都能解释成 checksum 错误或 SPI 总线读失败。当前日志没有打印具体接触类型，不能断定它一定为 2，或直接把所有非零类型当作手指放行。

### NX769J 是如何处理的

参考 `references/UniXNU-nx769j/package/touch/GoodixTouch.cpp`：

- 按高 4 位读 contact ID，低 4 位读 type；显式跳过 type 1/3，其余进入接触处理。当前 NX721J 的“只接受 type 0”比此实现更严格。
- 校验有效报告、处理坐标与接触集合，通过 `sweet_hid_touch` 发送 down／move，并为消失的 ID 发送 up；处理后 ACK 状态。
- 坐标变换与显示方式配套，不能把 NX769J 旧 1125×2436 居中画布的固定偏移照搬到本机 1206×2622 高度铺满的方案。

下一步应先补齐拒绝原因／类型与有限原始帧观测，并对照控制器协议及参考实现修正类型分类；保留校验、边界、stylus 区分和抬手语义。随后验证真实点击／上滑进入 Setup，而非只验证 HID 注册。

当前高度铺满缩放的触摸逆变换也应一起核对；它只改变有限的横向映射，不能解释 type=Unsupported 这种帧在坐标分发前就被丢弃的错误。高度方向满屏的约定保持。

## GPU：本次入口已执行，完整渲染仍缺失

本轮新日志：

```
GPU preparation deferred worker queued
GPU preparation submitted=1 storage-owner=reused-staged-root
GPU deferred preparation submitted=1
GPU preparation result input=0 prep=0 phase=3 clocks=0 xo=1
```

固定参考头文件把 phase 3 定义为 `ZornGen7BoardPreparedPhase26`。因此之前“内建 root 参数导致入口被拒”这一故障已越过，不能继续用旧 refused 日志描述本轮。

但本轮也同时出现：

```
backboardd: Failed to initialize Metal or OpenGLES contexts!
SBRendererService: Failed to obtain default Metal device
SBRendererService: No Metal renderer available.
SBRendererService: Fail: Software renderer is unsupported
```

当前构建仍未接通完整 GPU runtime；phase 3 准备成功不是 GMU/HFI、CP、提交/fence、像素或 MTLDevice 就绪的证明。插件覆盖挂载 status=0、15861248 字节说明插件已提供，也不是设备就绪。Route 3 NativeMetal 的 turnip=0 是当前架构选择，不能为消除这个数值把另一路 ABI 混进来。

当前保留的崩溃报告中，KaleidoscopePoster 有 3 份、AegirPoster 有 2 份；后者栈进入 NanoUniverse 的渲染 pipeline 创建及 ClockKitUI Metal quad。保留这些作为独立渲染问题。SBRendererService 虽有失败日志，本轮没有它的 IPS，不能把旧会话的 IPS 误当本轮报告。

## K80 的做法与适用范围

参考固定版本 `87a1a2733979c9b20c8dbabdcabd13239a2070b4`：

1. 无 Home 键由 `/buttons/home-button-type=2` 描述，与机型和素材属性分开。当前候选已经补齐这些输入。
2. K80 的 `k80-ios26-buddy-seed-control-23g90.json` 对照使用已标记设置完成的测试 Data；记录明确说明 **没有测试实际运行 Setup Assistant**，不能据此声称 K80 修好了这个更新完成页的 Continue 控件。其主线后续有进入锁屏并上滑看到桌面的实机记录，但仍不能证明与本机当前前置状态相同。
3. K80 壁纸主线包含实际 GPU／用户态驱动与 Poster 初始化、客户端支持和相关复制兼容修复；当前只到 GPU 准备阶段，不能等同于该完整结果。
4. 触控协议的直接参考是同类 Goodix 的 NX769J，其类型和 down/up 集合处理对本轮具体错误更相关。

因此下一步应修触控报告分类／分发，取得 Setup 按钮视图状态与主线程证据，并按受支持的正常设置／激活流程核对状态；同时继续接通真实 GPU 渲染。没有用清空 Data、删除现场或伪造激活状态掩盖问题。

## 当前验收边界

SpringBoard 只见 PID 28，backboardd 只见 PID 62，Setup 只见 PID 255；本轮保留 IPS 中三个进程均没有新增崩溃报告。日志仍持续记录场景和输入策略变化，所以不能仅凭一张静止页面断言整个内核或所有 UI 线程死锁。也不能凭没有 IPS 排除每一种线程阻塞。

本次交付是完整只读采集、旧日志清理及本轮 iOS 26 分析，没有重新引导手机或更改其分区／Data。原始本轮数据及紧凑证据保留，历史派生副本不持续累积。

## 派生副本整理

完成上述校验后，已保留本轮事件、当前进程可读日志和本轮 9 份 IPS，删除可从原始 Data 重新生成的全部历史解码流及完整提取目录。原始本轮 Data 重建输入和各区间摘要仍完整保留，详见 `derived-cleanup.json`。
