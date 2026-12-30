# iOS 26.6.2 更新完成页实测与参考项目复核

## 参考项目怎样处理这道页面

在已核对的本地版本里，没有找到对 `BuddyUpdateFinishedController` 的 Continue 控件进行修复并实机点通的记录。已有的桌面方案主要改变设置助手是否启动。上一轮把 K80、K90 共同具有的偏好当作最优先的修复点，遗漏了两者的运行时差异。NX721J 本轮实测已排除单独添加 ForceNoBuddy 足以解决此问题的假设。

### K90 的同版实现最明确

- [偏好模板](../../../hackios-redmi-k90-annibale/hackios-xnu-userland/userland/var/mobile/Library/Preferences/com.apple.purplebuddy.plist)包含 SetupDone、SetupVersion=11、SetupState 和 ForceNoBuddy。
- [构建目标](../../../hackios-redmi-k90-annibale/hackios-xnu-userland/userland/compile_targets.py#L66)和[默认启动配置](../../../hackios-redmi-k90-annibale/hackios-xnu-userland/userland/build.sh#L118)共同证明，23G90 默认还把专用兼容库加载进 SpringBoard。[文件头说明](../../../hackios-redmi-k90-annibale/hackios-xnu-userland/userland/src/inject/inject_sb26.c#L1)明确讲了用途。它改变 SpringBoard 本地所见的激活状态，让桌面继续启动。K90 固定版本为 dc56b5ad159d2fa745763aec85a8098ee2fcea99。
- [服务实测记录](../../../hackios-redmi-k90-annibale/hackios-xnu-userland/userland/mkjobs.py#L143)仍记录 MobileActivation 返回未激活、错误 -8。进入桌面与原生激活服务成功是独立的验收项。[启动信号量](../../../hackios-redmi-k90-annibale/hackios-xnu-userland/userland/src/boot/init.c#L985)处理的是 Wi-Fi 门户抢先查询，也不能解释本轮按钮缺失。

### K80 有三种不同的证据

1. [首启与持久化](../../UniXNU-zorn/docs/evidence/k80-ios26-pid1-first-boot-23g90.json)保留了 ForceNoBuddy 和两项完成标志，首启记录本身明确 desktop_proven=false。[检查代码](../../UniXNU-zorn/patches/storage/ios26-stock-app-view/inspect-data.py#L210)把两项完成标志为真记为 skipsetup。这个值没有查询 SpringBoard 是否还要求 Setup。[四键对照](../../UniXNU-zorn/docs/evidence/k80-ios26-buddy-seed-control-23g90.json#L87)也明确没有测试设置助手。
2. [早期 CPU 实机记录](../../UniXNU-zorn/docs/evidence/k80-CPU-platform-identity-observed-2026-11-12.json#L269)显示 redwood26 已加载到 SpringBoard，并分别记录激活状态替换失败、设置助手被拒绝。该轮仍无首帧，不能用它证明进桌面。另一份[同源实现说明](../../UniXNU-Nubia-Z60U/out/nx721j-23g90/sources/hakios-arm64e-dada/userland/userland/src/inject_sb.c#L1)也把这两个动作分开。该同源代码仅用于解释日志语义，和 K80 的发布二进制没有逐字节同一性证明。
3. [后期 HFSX 主线 r32–36](../../UniXNU-zorn/docs/ios26-mainline.md#L737)已保留 skipsetup，重点是完成应用登记并恢复 138/295 字节迁移偏好。r36 实机上滑进入桌面。当前本地材料没有把该轮 SpringBoard 的运行时决策、所加载库与早期试验逐一绑定，不能声称 r36 靠某一个键或某个特定库进桌面。K80 固定版本为 87a1a2733979c9b20c8dbabdcabd13239a2070b4。

本项目 [根卷构建](mac_root.py#L188)调用 [K80 安装模板生成器](../../UniXNU-zorn/scripts/prepare-zorn-ios26-install.py#L398)。[根卷审核](../../../Z60U-output/NX721J-iOS26.6.2/checks/root-audit.json)中模板只有 PurpleBuddy 和 launchd disabled 两个常规文件。不能由该安装模板推断本机也具备参考项目测试用的 SpringBoard 运行环境。

### 其他项目提供的对照

| 项目 | 可复核的做法 | 与本机差异 |
| --- | --- | --- |
| [houji](../../UniXNU-houji-ios27/docs/progress-2026-11-13.md#L1155) | r66 预置偏好后升级页消失，r67 另补齐密钥存储状态才出现锁屏，r69 验证自动 Home 到桌面 | iOS 27，原画面为 Press home to upgrade。三个阶段分开验收 |
| [fuxi](../../unixnu-fuxi/scripts/prepare-fuxi-data-seed.py#L161) | 在新种子中合并主偏好、迷你向导、管理配置、SpringBoard 与迁移五个域 | 本轮迷你向导触发项均为 0，明确启动原因是 Activation |
| [NX769J](../../UniXNU-nx769j/docs/DEVICE-EVIDENCE.md#L157) | iOS 16 的 Setup 创建场景被看门狗终止，改用预置 Data 后见锁屏 | 本轮 Setup 创建窗口并接收了触摸事件，无相同的场景超时报告 |

## 本机实测怎样验证这一判断

[Windows 临时引导回执](../../../.local-build/nx26/r10-migration1/iphone-display1/device-buddy1/summary.json)绑定 buddy1 镜像，SHA-256 为 `58dfeb65dae818c83739399f923ed053bd0cd485036845995dbafef7ec8cb3c8`。与上次日志集合对比，只有一个新启动 UUID `26F4A56C-275A-4D0D-9120-921FDA7C62F9`。保留的 R10 追踪窗口与上一轮相同，trial ID 不匹配，故以下使用新会话统一日志和文件证据。

| machTimestamp | 同一会话中的观察 |
| --- | --- |
| 2683351618 | 内核记录 NX721J BUDDY apply status=0 changed=1，说明替换并读回通过 |
| 3238391223 | SpringBoard 收到 DataMigrationCompleted |
| 3304590497 | SpringBoard 发布 Posting Buddy finished |
| 3305969305 | MobileActivation 返回 Unactivated |
| 3394901379 | SpringBoard 明确要求设置，原因 activation |
| 3524270365 | Setup 读取激活记录失败，错误 -8 |
| 3536988360 | Setup 自报 Start up cause: Activation |
| 3537279062 | 显示 BuddyUpdateFinishedController，留存期内没有下一控制器 |
| 3551484502 | SpringBoard 写出 [1206×2622 原始页面快照](../../../.local-build/nx26/buddy1-full-capture1/analysis/setup-snapshots/255630.png) |
| 3584811713 | SBRendererService 报无可用 Metal 渲染器，随后报告不支持软件渲染并出现 SIGABRT |
| 3934775250 | Setup 回到前台，随后系统移除快照 |
| 3983202711 | UIKit 记录向 Setup 的 BFFWindow 派发触摸事件 |

[Setup 日志](../../../.local-build/nx26/buddy1-full-capture1/analysis/Setup-readable.txt)与 [SpringBoard 日志](../../../.local-build/nx26/buddy1-full-capture1/analysis/SpringBoard-readable.txt)相互印证。Setup 自身还有迁移状态恢复告警、无可用 Wi-Fi 接口及离线 -1009。缺少网络是正常设置链路的障碍，日志没有证明具体哪一个请求控制 Continue 的显示。

**恢复限制有变化。** [回读结果](../../../.local-build/nx26/buddy1-full-capture1/analysis/state-verification.json)保留了 ForceNoBuddy=true。系统还更新了 lastPrepareLaunchSentinel，当前文件为 198 字节，已经不同于注入时的 194 字节。上轮 restore 镜像精确匹配条件不成立，若文件保持现状会拒绝写入。不能拿它当作此次实测后的有效还原方案。

**触控与画面需要分别核对。** 最后一条周期采样为 22,500 次轮询、404 帧、0 错误。backboardd 留存 21 次触下和 21 次释放。Setup 向同一 BFFWindow 派发 248 次事件，其中包括移动，不能解释为 248 次点击。系统切换器明确记录未拥有 Home 手势，反复底边上滑没有退出 Setup。没有证据表明事件命中 Continue。

系统快照文件名与本轮 SpringBoard 写入记录匹配。[原图像素统计](../../../.local-build/nx26/buddy1-full-capture1/analysis/pixel-report.txt)显示非白像素仅在 y=796–1012，下半屏全部为白。至少在该帧，Continue 在逻辑画布阶段就不可见，物理面板左右裁切无法解释。快照在锁屏切换时生成，比渲染服务崩溃更早，不能用它证明回到前台后按钮一直未创建，也不能把后续崩溃当成这张快照缺按钮的直接原因。

**后续定位建议。** 停止重复改完成标记、增加 Home 次数或重置 Data。优先在回到前台并结束过渡后核对控制器的按钮区域是否存在、位置、隐藏状态、透明度、启用状态及实际命中视图。并行核对原生设置流程能否获得可用网络与有效激活记录。若控件存在且命中正常但没有像素，再针对对应视图的合成与渲染路径做对照。未取得该状态之前，不宜断言按钮隐藏的原因。

## 采集和校验

2026-12-30 14:20:08（UTC+8）完成只读采集，已通知释放手机。[采集清单](../../../.local-build/nx26/buddy1-full-capture1/capture/acquisition.json)包含固定种子、33 页元数据、1,046,678 个覆盖页及六个保留追踪窗口。514 个区间均双读一致，可完整重建 4 GiB Data。另有 Recovery、dmesg、logcat 等，pstore 为空，last_kmsg 和 last_log 不存在。分区写入与 discard 计数未变。

离线回放 17 个 HFS 日志事务，[校验结果](../../../.local-build/nx26/buddy1-full-capture1/final-verification.json)覆盖 1,251 份日志文件。统一日志共 2,278,045 条，本次 190,406 条。按 incident ID 去重得到 syncdefaultsd 八次、SBRendererService 一次，未见 Setup、SpringBoard 或 backboardd 本轮崩溃报告。区分大小写的两份 SpringBoard 偏好已分开导出并分别验证。本次分析没有再次使用手机，也没有生成或引导新镜像。
