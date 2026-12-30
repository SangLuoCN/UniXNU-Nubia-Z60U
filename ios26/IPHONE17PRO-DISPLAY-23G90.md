# iPhone 17 Pro 型号与显示配置

最新补充：实机已确认下面的型号和画布生效，但原候选遗漏无 Home 键及
部分素材配置。已另建 `iPhone17Pro-layout2` 修复候选，完整变更、摘要、
主机验证与剩余图形限制见 `PHONE-LAYOUT-OWNER-REPAIR-23G90.md`。
以下保留原候选及其引导记录，不将其改写为新候选的实机结果。

用户更正目标为 iPhone 17 Pro 后，当前活动配置改为：

| 配置项 | 值 |
| --- | --- |
| UI 产品名称 | iPhone 17 Pro |
| ProductType / 根 ADT model | iPhone18,1 |
| 显示画布 | 1206 × 2622 像素 |
| 缩放 | 3× |
| 点尺寸 | 402 × 874 pt |
| DPI | 460 |

这次改动替换前一个 iPhone 18 Pro / iPhone19,2 候选的 UI 机型标识，
保留用户要求的画布。`ui_identity26.py`、显示诊断字符串、测试及构建
记录同步使用 iPhone 17 Pro / iPhone18,1，不能只改展示名称。

真实 NX721J compatible、硬件型号、面板 1116×2480、stride 4464、
BootVideo 映射、UFS/GIC、已安装根卷和 Data 均保持。呈现器将逻辑画布
缩放到真实面板，触摸继续使用归一化坐标。保留上一轮同步合成兼容
设置 `exec_env=backboardd:CA_DISABLE_ASYNCHRONOUS=1`。

GPU 准备入口的内建 root 参数冲突仍未在本次型号更改中处理；没有
声称真实 GPU/Metal 已运行。MobileGestalt 最终分类以及是否消除黑屏
必须用这轮实机画面和日志验证，构建成功不代替实机结果。

验证包括：手机机型及 ADT 硬件身份回归、真实面板裁剪/采样器执行
（ASan/UBSan）、GPU 树篡改负例、实际 XNU exec_env 路径回归，以及
原显示对象逐字节复编、完整链接、8 GiB 加载模拟和独立 V3 回读审计。

旧 iPhone 18 Pro 成品与临时引导回执保留为历史记录，不覆盖其内容或
清除 consumed 标记。当前新候选另存，未刷写手机。

成品：
`.local-build/nx26/r10-migration1/iphone-display1/NX721J-23G90-R10-iPhone17Pro1/boot/boot.img`。
33652736 字节，SHA-256：
`efc9e8554f9a6ec53a08978d7f325db13a48af63a446815406de35e5776fd5d0`。
本次完整构建和独立审计通过，`iphone_display_checked=true`、
`ui_identity_checked=true`。

用户本轮确认连接后，于 2026-12-29 20:48:03 UTC 通过配对的 Windows
协议 3 桥接临时引导一次。上传和 Windows 回读与本轮同一摘要一致，
Sending/Booting 均为 OKAY；桥接计数由 12 增至 13。初始 last_boot
为另一摘要，不将其归为本会话操作。未执行 flash、erase 或槽位操作。

回执目录：`.local-build/nx26/r10-migration1/iphone-display1/device-test2`。
引导后 status 未找到符合 Fastboot 要求的设备，系统启动与画面尚待
确认。本候选已标记 consumed，不自动重复 boot。后续需用画面和
Recovery 日志验证型号识别、实际几何和同步合成结果。
