# NX721J Upgrade 黑屏与 iPod 设备类别修复

2026-12-29，本轮接续 ios26-k80 的 migration2 真机记录。手机当前处于
Recovery，ADB 只读复取 Data 元数据及 R10 诊断区，两者与 12:41 UTC 的
完整采集逐字节一致。采集目录为外置盘的
`/Volumes/MAC/Z60U-iOS26/NX721J-23G90-R10-upgrade-diagnosis1`，包含
754 个提取文件。分区写入及 discard 计数没有变化。

## 根因与证据

分析限定在 boot UUID `34F85130-F32E-44E2-8EEB-C556AFF155CF`。
设备日志时间为 2026-12-20，采集时间为 2026-12-29；设备时钟不能用作
区分这两次操作的依据。日志里的 Setup 和 SpringBoard 均已进入界面，
BackBoard 报告 1125×2436、scale 3 的主显示。

1. 旧 ADT 根节点的 `model` 为 `Nubia Z60 Ultra NX721J`。
   K80 的 `GenericARMPE::getMachineName` 将该节点作为 `hw.machine`
   发布。固定 K80 源码明确说明：未知机型会令 MobileGestalt 回退为
   iPod touch，并影响 CoreFoundation 的 `~iphone` 资源选择。
   本机实际提取的 MobileGestalt 缓存包含多项 `iPod`、`iPod touch`。
   因此左上角显示 iPod 有直接的设备类别依据。
2. 壁纸服务日志显示：按设备名 `iPod` 解析通用文件
   `/Library/Wallpaper/Collections/Collections.plist`，随后抛出
   `NSInvalidArgumentException`，说明 `order` 无效。PosterBoard 和
   CollectionsPoster 各有 31 次对应异常。
3. 只读挂载已安装根卷的本地原始镜像，确认该目录只有
   `Collections~iphone.plist`，没有通用 `Collections.plist`。
   iPhone 配置为 476 字节，plist 可正常解析，含 10 项 order。
   所以并非缺少所有壁纸资源，而是设备类别导致选错资源文件。

这些证据确认壁纸崩溃及设备类别错误。它们不能单独证明改正之后所有
Upgrade 控件、动画或图形功能都会正常，完整画面仍须真机确认。

## 修改

`ui_identity26.py` 从固定 K80 提交
`87a1a2733979c9b20c8dbabdcabd13239a2070b4` 的同版 ADT 核对
`iPhone18,1`。显式 UI 兼容模式仅替换根节点 `/model`，把原值保存到
`nx721j,hardware-model`。根 compatible 保留 NX721J/SM8650，
`/product` 的真实机型与名称、CPU、寄存器、面板、根卷窗口等均保留。

`trial26.py` 和 `audit_trial26.py` 要求显式启用该模式，逐项核对新旧
字段。原配置拒绝包含新型号的树；新配置拒绝更换硬件匹配串、UFS
地址及其他机型。启动包和独立审核均保存 `ui-identity.json`。

现有内核在 PID1 执行原生 launchd 前已删除两个固定路径的
MobileGestalt 缓存；本轮保留此实现，让下一次启动从正确型号重建缓存。
未直接篡改已采集缓存里的混淆键值。无需修改根卷中的 Apple 资源。

## 构建与验证

在内置盘执行：

```sh
.local-build/venv/bin/python3 -B references/Z60U-26.6.2/ios26/build_ui_identity26.py \
  --work .local-build/nx26/r10-migration1/ui-identity1/build \
  --output .local-build/nx26/r10-migration1/ui-identity1/NX721J-23G90-R10-ui-identity1
```

通过完整树的正常与错误输入检查、旧网络身份回归、原对象逐字节重编
对照、arm64e 内核链接、8 GiB 加载仿真、V3 结构及完整载荷独立解包。
相对 migration2，根卷摘要和 UUID、启动参数、UEFI 组件、TrustCache、
开发网络地址均相同；内核刷新本轮诊断 ID。不限时模式及硬件看门狗保留。

生成 boot.img 为 33,640,448 字节，SHA-256 为
`d5ea564b03cc4b4a6a392bc179bb4b9b9bf6e917e3d2210e7ecbe5df9af082fa`。
成品保留在上述内置盘目录。外置盘当前剩余约 283 MiB，未继续向其写入
构建中间产物。

## 真机状态

截至本记录，未发送该镜像的启动命令。刚刚读取的 misc 第一页中
BCB command 和 recovery 均为空，不能声称已预置 Recovery 回退。
临时启动前需要按既有 NX721J 流程重新准备并核验恢复标记。
这次只读采集没有修改手机分区。

通过标准为：MobileGestalt 不再回退 iPod；WallpaperKit 选择有效的
iPhone 集合配置；PosterBoard/CollectionsPoster 不再因 order 退出；
现场确认 Upgrade/锁屏内容完整显示。若仍有缺失，再用新的启动日志
区分界面资源、CPU 合成和触控问题。
