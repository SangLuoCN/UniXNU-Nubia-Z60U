# iOS 26.6.2 更新完成页的处理与验证

## 结论

NX721J 目前最值得做的单项对照是恢复 K80 持久化桌面路线中的
`ForceNoBuddy=true`。本轮只针对已经完成设置的 23G90 移植测试环境。
目标是让 SpringBoard 不再重入设置助手。是否生效需要实测，Continue
控件本身的绘制与事件分发仍未得到验证。该选项不会赋予系统激活状态。

## 本机现场

复核 [layout3 日志](LAYOUT3-SETUP-ANALYSIS-23G90.md) 及本地 Data
回放，启动 UUID 为 `58DBE451-C9B4-4CBF-A189-C53410792278`。
按 machTimestamp 排序，SpringBoard 先后记录以下事件。

| 时刻 | 观察 |
| --- | --- |
| 7548110139 | 完成 DataMigration 里程碑 |
| 7606808958 | Posting Buddy finished |
| 7607660842 | MobileActivation 返回 Unactivated |
| 7734823979 | Setup mode state did change - required reason: activation |
| 7845697752 | Setup 显示 BuddyUpdateFinishedController，留存期内没有下一控制器记录 |

移动用户的 PurpleBuddy 文件已有 SetupDone、SetupFinishedAllSteps、
SetupVersion=11、daemonizeNeedsToRun=false 和 lastPrepareLaunchSentinel。
迁移偏好 LastSystemVersion 和 disposition.buildVersion 均为 23G90，
SyntheticDidUpgrade=false。旧迁移结果中另有 K80 数据沿用的 20F66，
不能据此判定本轮系统仍在升级。Setup 报告各 mini-buddy 入口均为 0。
重复写完成状态和迁移版本缺少依据。

## 参考项目差异

下表路径以工作区为基准。K80 固定在 `87a1a2733979c9b20c8dbabdcabd13239a2070b4`。

| 实现 | 证据和适用范围 |
| --- | --- |
| [K80 同版持久化主线](../../UniXNU-zorn/docs/ios26-mainline.md#L737) | r32–36 保留 skipsetup、恢复安装后迁移偏好，r36 由操作者上滑确认桌面。相邻的持久化快照记录及[首启回收](../../UniXNU-zorn/docs/evidence/k80-ios26-pid1-first-boot-23g90.json)均记录 ForceNoBuddy。没有单独证明这个键足以解决本页。 |
| [K80 四键对照](../../UniXNU-zorn/docs/evidence/k80-ios26-buddy-seed-control-23g90.json) | 只用于新的 Data 模板。两个输入都标记完成，测试目标是应用注册，明确未测试设置助手。本机已经包含四键。 |
| [K90](../../../hackios-redmi-k90-annibale/hackios-xnu-userland/userland/var/mobile/Library/Preferences/com.apple.purplebuddy.plist) | SetupVersion=11 与 ForceNoBuddy 同时使用。[init.c](../../../hackios-redmi-k90-annibale/hackios-xnu-userland/userland/src/boot/init.c#L985) 另建的 POSIX sentinel 针对 Wi-Fi WebSheet 抢先查询的时序，当前并无此证据。 |
| [houji](../../UniXNU-houji-ios27/package/BootWatchdogPolicy.c) | 首次预置设置和迁移偏好，已有 SetupDone 时保留原文件。该入口在本机很可能直接返回。它的系统版本和迁移值不适用于 23G90。 |
| [K80 平台状态对照](../../UniXNU-zorn/docs/evidence/k80-CPU-platform-identity-observed-2026-11-12.json) | 该次仍无首帧，无法据此推导可进入桌面。本版保持原平台状态，未更改安全属性、激活服务、激活记录或 Setup 可执行文件。 |

这些证据支持先试单一偏好差异。尚未找到参考项目专门修复该控制器
Continue 按钮的记录。触控沿用 [touch4](TOUCH-REPORT-REPAIR-23G90.md)，
逻辑画布、等比高度铺满和左右居中裁切均不变。Metal 仍未接通。

## 范围与恢复

构建入口 `build_iphone_display26.py` 默认不启用本策略。显式指定
`--buddy apply` 或 `--buddy restore`，分别传入新的 work 和 output 目录。
独立审计也须选择一致的模式。构建和审计只操作主机文件。

引导 apply 镜像会尝试**持久写入**一个偏好。PID 1 在原生 launchd 之前，
沿用 R10 的 Data 挂载、23G90 模板、安装标记和 48 个应用检查，迁移交接
成功后再处理。仅接受无符号链接、501/501、0600、单硬链接的普通文件。
[匹配策略](NX721JBuddyPolicy26.h) 将输入与 [固定样本](buddy26.py)
逐字节比较，仅合入一个键，保留原时间戳精度。使用独占临时文件、fsync、
rename、卷同步和完整读回。未知内容、权限不符或缺失均不覆盖。
可选处理失败时记录错误并继续原有启动流程。若 rename 后同步或读回失败，
文件可能已更新，须先核对实际内容。

| 文件状态 | 字节 | SHA-256 |
| --- | ---: | --- |
| layout3 原始 | 180 | `c6243cc78cc437e3e99541346d6447a13553301e06aceaf5ab547f3803b31903` |
| 新增一键 | 194 | `13c53699c39ceb10b7aae733f5f24c2fb8cdf37090a1609ce4b606e6c12e0a80` |

普通旧镜像不会主动撤销已落盘的偏好。restore 仅在文件仍精确等于
194 字节目标时还原原始 180 字节。若系统已重写文件，必须对照新副本
保留后续变更。切勿直接覆盖或重置 Data。

## 验收

主机已通过双向策略测试、逐字节变异拒绝、重复运行、缺失、权限、
空间和读回异常测试，另已通过迁移、触控与显示回归。独立解包核对
实际内核包含预期的偏好内容，和 touch4 比较时核对原根卷、信任缓存、
固件、启动参数以及剔除每轮随机量的完整设备树。

尚未操作手机。获准临时引导后，按项目约定使用 Windows 桥接和本轮摘要。
先验证屏幕上能否正常解锁进入可操作桌面，再按同一启动 UUID 对照日志。

- `NX721J BUDDY apply status=0 changed=1` 表示写后读回一致，0/0 表示已有目标内容。
- 非零状态或没有该标记时，先查迁移门槛、输入摘要和权限，不能直接认定偏好无效。
- 若确认写入后仍出现 `required reason: activation` 和更新控制器，说明该环境下单键不足。保留激活服务原始返回，进一步核对受支持的设置流程及控件运行状态。
- 接受标准是可以离开设置、进入桌面并能交互。仅有引导成功、偏好读回成功、页面消失或黑屏都不满足要求。
