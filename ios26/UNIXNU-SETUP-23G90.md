# NX721J iOS 26.6.2 独立 Data 测试

## 官方方案的实际范围

[UniXNU d1559e69 的种子脚本](../../UniXNU/scripts/seed-data-skip-setup.py)处理首次设置偏好。[payload.py](../../UniXNU/scripts/unixnu/payload.py#L66)要求提供 Data 和板级工具，按原始输入摘要命名缓存，最终将副本作为 scratch-data.img 交给加载器。缓存名只绑定原种子，改变工具或 build 时不能根据缓存名认定配置已更新。本轮使用全新目录，核对脚本版本、目标系统、编码文件摘要和逻辑种子身份。

上游脚本将 DBRDISK1 展为稀疏原始镜像，挂载 APFS，检查 mobile 目录，读取每个 plist 后做顶层更新，按 binary plist、0600 写回。它只新建缺失的容器目录，卸载后检查 NXSB，再重新打包。原脚本没有显式比较前后 UUID。它给 migration 与 SpringBoard 写入的嵌套字典会替代同名旧字典，本项目额外保留未知子键，并在已有迁移状态与目标冲突时停止。

[sheng 的启动记录和配置](../../UniXNU/docs/zh/devices/sheng.md#L201)还涉及板级设备树、服务、存储路径和图形环境。官方的设备树身份配置与 Data 工具分开实现。NX721J 本轮只对照五域种子，不改安全身份、激活服务、原有机型、显示几何或任务列表。上游固定版本没有自动息屏开关，本版也不增加。设置完成、激活成功、进入桌面是三个不同的验收项。

## 与 buddy1 回收的持久化 Data 比较

| 偏好域 | 本机旧 Data | 独立种子 |
| --- | --- | --- |
| com.apple.purplebuddy | 已有官方四项，另有 ForceNoBuddy 与运行时哨兵 | SetupDone 和 SetupFinishedAllSteps 为真，SetupVersion 为整数 11，daemonizeNeedsToRun 为假，不带 ForceNoBuddy |
| com.apple.purplebuddy.notbackedup | 文件为空字典 | 诊断、HSA2、钥匙串同步、Mesa、支付、标准 MiniBuddy 和 SilentICDPUpgrade 七键显式为假 |
| com.apple.migration | 两项当前版本已为 23G90，SyntheticDidUpgrade 为假，还保留旧迁移结果 | LastSystemVersion 和 DMUserDataDisposition.buildVersion 均为 23G90，SyntheticDidUpgrade 为假，不创建迁移成功历史 |
| com.apple.managedconfiguration.notbackedup | 没有该文件 | LockdownActivationIndicatesCloudConfigurationAvailable 为假 |
| com.apple.springboard | 小写域缺三项，另有同名大小写不同的空字典 | BKNoWatchdogs 为真，FBLaunchWatchdogExceptions 中 com.apple.purplebuddy 为 100.0，MCForceShowCloudConfigurationUI 为假 |

官方的 BKNoWatchdogs 会影响用户态看门狗行为，使用范围限于该内存测试卷。硬件看门狗与原来的返回策略保留。此前新启动明确记录 Activation，七项 MiniBuddy 的运行日志已经为零，无法提前判断本次是否可以离开更新完成页。

## 为什么使用隔离卷

原始 4 GiB 的种子是空 HFSX 卷，首次启动由 PID 1 根据 /redwood/etc/var.skel 初始化。之前手机已写入超过 104 万页，使用持久化卷时 PID 1 还会根据标记保留已有文件。新种子的身份与旧 SHNGDATA 不同，不能与旧位图和旧覆盖页拼接。官方脚本直接处理本项目空种子也会因为缺少 mobile 和 APFS 格式而失败。

[种子生成器](unixnu_setup26.py)从只读系统卷核对 ProductVersion=26.6.2 及 ProductBuildVersion=23G90，读取固定的 12,870 项模板。按照 [K80 首启方案](../../UniXNU-zorn/patches/storage/ios26-unixnu-ramblock/prepare-fresh-data.py)补会话目录、日志初始化标记和模板完成标记。四个容器路径为 containers/Bundle、containers/Data/System、containers/Shared/SystemGroup 和 containers/Temp。Bundle 保持 23G90 的 33:33，其余三个为 0:0，均为 0755。五个偏好文件为 501:501、0600。根目录明确改为 0:0、0755 以通过启动时的会话目录检查。模板与数据均在本地新副本处理。

[内存卷适配](setup_ram26.py)复用 [K80 isolated migration 驱动](../../UniXNU-zorn/patches/storage/ios26-unixnu-ramblock/build-writable.py#L429)。现有启动器拒绝另挂 loader RAMDisk，因此把 DBRDISK1 内嵌进 NativeRamBlock。入口校验逻辑长度、非零页身份和选择参数。仅允许 zorn26_migration_ram_data=1，排斥写穿和只读历史覆盖层。原 PID 1 最大只接受模式 2，沿用其 HFSX 挂载接口。物理 UFS Data 模式为 0，存储驱动只在 RAM 中读写。原系统根卷仍从已安装且验证的根卷读取，保留其信任缓存。

保留 R10 原有构建链的 migration_resume 组件校验，因此通用回执仍标记该组件存在。隔离分支在启动时不执行旧迁移偏好回填和完整系统应用暂存。专用 checks/isolated.json 的 migration_resume_active 和 stock_app_staging_active 均为 false。该分支限制 RAM 数据页驻留量为 1280 MiB，完整暂存应用会占用大部分配额。此镜像只验证首启界面，应用清单会与原系统不同，不能代替日用持久化镜像。

## 产物与核验

- [一次性临时引导镜像](../../../.local-build/nx26/r10-migration1/iphone-display1/NX721J-23G90-R10-UniXNU1/boot/boot.img) 共 34,447,360 字节，SHA-256 为 `9c7293b33b6edf4ada451d1cb34e51738f6acfa4c06bf6e9a59e6dd098b6e361`。
- [独立 Data 种子](../../../.local-build/nx26/unixnu-setup26/seed4/data-skip-setup-23G90.dbr) 共 7,803,184 字节，SHA-256 为 `bb8cf4d58a5c4c931e84bc98d0c62f96d04343d225323cf8f2f999283fca6bc5`。镜像已内嵌，不能再向设备单独写入。
- [生成回执](../../../.local-build/nx26/unixnu-setup26/seed4/seed.json)中记录原始种子、逻辑全盘 SHA-256 与稀疏页身份。三种摘要有不同用途。卷 UUID 保持 `862D8079-D6DB-3125-BEDC-448CC49A140A`。
- [最终镜像解包结果](../../../.local-build/nx26/r10-migration1/iphone-display1/NX721J-23G90-R10-UniXNU1/checks/embedded-setup.json)独立核对了 UEFI 负载、启动参数、唯一内嵌种子、五域内容及目录。另已完成 12,881 项类型与属主权限核验、fsck_hfs、完整展开回读、1590 对象链接和 8 GiB 加载窗口模拟。主机回归覆盖错误版本、嵌套记录保留、错误选择器、种子变异和页分配上限。
- 生成器每次都使用新目录，HFSX 时间戳可能改变摘要。构建入口只接收已核验的当前种子。新种子必须重新校验并更新固定摘要，不能复用原镜像的单次引导回执。

## 实机验收

尚未引导。后续获准使用手机时以 Windows V3 进行一次临时引导。请在重启前保留屏幕录像或照片，区分苹果标志、锁屏、更新完成页和可交互桌面。该镜像上的统一日志及临时 Data 会随重启消失，Recovery 读出的旧持久化 Data 不能用来判定本轮运行结果。若仍重入设置，先确认本轮画面及可用的实时日志，不应推断升级实际未完成，也不应覆盖旧卷。
