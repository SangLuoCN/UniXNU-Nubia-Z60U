# NX721J 23G90 后续迁移等待的兼容修复

本轮日志位于 NX721J-23G90-R10-network-diagnosis1，boot UUID 为
3F7DE810-31EF-45DC-B6F8-F3F7ADFFBCEF。00LaunchServicesMigrator 用
0.0237287 秒完成；SystemAppMigrator 用 64.6112 秒完成。Data 已保存
48 个系统应用，staged_system_apps 无文件，安装服务 MigrationInfo.plist
为 397 字节，mobile 的 migration.plist 仍是 156 字节。

后续停在 CoreLocationMigrator。5 分钟预防性快照中 SpringBoard →
backboardd.migration → datamigrator → migrationpluginwrapper PID415
等待；一次快照不能证明内核永久死锁。MobileSafari 与 SpringBoard
migrator 同时因 Safari 容器目录查询返回 nil 而崩溃。PosterBoard 明确
报告 /Library/Wallpaper/Collections/Collections.plist 缺少有效 order。
这些后续硬件和用户空间问题没有因本次兼容配置而得到完整实现。

固定 K80 提交 87a1a2733979c9b20c8dbabdcabd13239a2070b4 的
docs/ios26-mainline.md 第 737–744 行记录了同版本 HFSX 持久 Data 的
成功启动方法：安装完成后恢复完整迁移偏好。其 build-writable.py
中的 zorn26_hide_placeholders_reset_once 内置 138/295 字节偏好；
NX721J 旧 helper 在原生安装完成前执行，同次启动不会再次交接。

migration26.py 通过显式 migration_resume 模式，在 PID1 原准备流程前
核对 23G90 Data 模板、含 23G90 的安装服务 MigrationInfo 以及本轮
已安装的 48 项应用位图。缺少模板、安装标记或应用时继续原安装流程。
安装完成后恢复 K80 原始偏好，跳过尚不受支持的剩余迁移；这不是
剩余迁移已实际成功执行的证明，也不代表定位硬件已适配。

NX721JMigrationPolicy26.h 保存与 K80 逐字节相同的两个偏好。
NX721JMigration26.inc 仅在选定 writable Data mount 上写入这两个文件，
使用独占临时文件、完整写、501:501/0600、fsync、rename、卷同步和
完整读回。匹配内容不重复写，缺失或同长度损坏按内容修复；短读、
权限、空间与同步错误返回，不清 Data，不修改原厂系统根。

构建和审核显式匹配迁移模式及源码回执。R10 七项 XNU 与 UFS 原对象
先逐字节重编对照，再通过同一个生成目录编译迁移版本。保留不限时、
硬件看门狗和网络身份配置；K80 参考仓库保持干净。

test_migration26.py 执行真实决策代码，覆盖首次安装、缺应用、错误构建、
156 字节旧文件、同长度损坏、匹配内容不重复写、XML/binary 安装记录、
写入与读回错误。主机已通过 arm64e 链接、8 GiB 加载模拟及完整启动包
独立解包核验。尚未真机引导，不能确认进度条或桌面已恢复。

用户最新指定在内置硬盘构建，当前工作目录为
.local-build/nx26/r10-migration1/build4，成品 migration2，入口为
build_migration26.py。最终 SHA 与测试边界见成品 checks/independent-audit.json。

最近桥接计数由本任务的 23 增至 24，last_boot 为另一镜像 434ac9f8…。
构建期间 Mac 没有检测到手机。引导前须重新核对桥接状态、镜像摘要和
恢复状态，不能自动复用任何已消耗镜像。
