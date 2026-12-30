# 用户指定的 iPhone 18 Pro 型号和画布

## 配置

按用户明确选择设置：

| 字段 | 新配置 |
| --- | --- |
| 对应产品名称 | iPhone 18 Pro |
| UI ProductType / 根 ADT model | iPhone19,2 |
| 逻辑像素画布 | 1206 × 2622 |
| UIKit 缩放 | 3× |
| 逻辑点尺寸 | 402 × 874 pt |
| 向系统报告的 DPI | 460 |
| 真实 NX721J 扫描输出 | 1116 × 2480，stride 4464 |

`iPhone18,1` 是前一配置使用的内部标识，不能因为名称含 18 就把它当作
iPhone 18 Pro。此次同时更新型号、宽高、点尺寸和 DPI，避免只换尺寸。

官方参数依据为 Apple iPhone 18 Pro 技术规格页；内部标识依据为
DeviceKit 主仓库 `Device.swift.gyb` 的 iPhone 18 Pro 条目。已只读保存
所用页面、URL、时间和 SHA-256，位于
`.local-build/nx26/iphone-geometry-research1/requested-iphone18pro-sources.json`。

需要保留的兼容性事实：当前移植系统是 iOS 26.6.2 / 23G90，Apple
列出该机型随 iOS 27 推出。用户明确指定型号不等于已验证旧系统识别
它。当前成品仅确认相关字段与画布一致，不宣称 MobileGestalt 一定识别
为此机型，也不宣称它会解决已发现的 QuartzCore surface 断言。

## 实现

- `ui_identity26.py` 的 `SYSTEM_MODEL` 改为 `iPhone19,2`，另保留固定
  K80 参考标识检查。根 `compatible`、`/product` 的 NX721J 硬件身份、
  根卷窗口、UFS/GIC 与固件输入均保持，`nx721j,hardware-model` 仍记录真机。
- `iphone_display26.py` 从原 MiniIOMobileFramebuffer 源文件生成新对象，
  更改默认宽高、DPI、点尺寸五个定义。实际 DisplayWidth/Height、显示
  时序描述、默认 BGRA surface 和 GetDisplaySize 均从 fWidth/fHeight
  获取，因此使用同一份新几何；GetDotPitch 的默认宽度分母也同步更新。
- 完整源对象先使用原编译 recipe 复编，摘要必须与原对象逐字节相同，
  才编译适配对象进入同一个链接槽。没有直接修改旧内核二进制。
- 物理面板、BootVideo 地址、物理像素宽高与扫描 stride 没有伪装成
  iPhone。已有 CPU 呈现器把完整新画布缩放到面板，触摸仍用归一化坐标。
- 增加 `iphone-display.json`，绑定源码、原/新对象、链接内核摘要和
  型号/几何。打包及独立审计必须显式选择 `iphone_display`，旧 profile
  拒绝带该 receipt 的内核。
- 保留上一同步合成候选的 `backboardd:CA_DISABLE_ASYNCHRONOUS=1`
  兼容策略。GPU 准备入口的内建 root 冲突仍未改变，不冒充已启用 Metal。

启动几何日志为：

```text
NX721J IPHONE DISPLAY model=iPhone19,2 logical=1206x2622 scale=3 dpi=460 panel=1116x2480 stride=4464
```

## 验证

`test_iphone_display26.py` 执行实际保留的 zorn26PanelAxis、采样器，检查
1206→1116 和 2622→2480 的全幅覆盖及边界裁剪，无越界；ASan/UBSan
通过。手机 UI 模型、真实硬件身份及错误机型/存储篡改的负例通过。
原 GPU 树准入与同步合成 exec_env 回归通过。

新画布像素数比旧 1125×2436 约增加 15.4%；每帧内存按新宽度分配。
主机验证不能替代 iOS 26 对新机型的运行识别，实机仍需读回
MobileGestalt 缓存、实际显示几何、Home 后 backboardd/SpringBoard 是否
持续存活以及屏幕画面。

用户确认本轮已连接后，于 2026-12-29 20:25:48 UTC 通过 Windows
协议 3 桥接临时引导一次。设备 product=pineapple、is-userspace=no、
unlocked=yes，上传与 Windows 回读均对应本轮相同摘要；Sending 和
Booting 均返回 OKAY，桥接计数由 10 增至 11。初始 last_boot 是其他
摘要，未将其归为本会话测试。未执行 flash、erase 或槽位操作。

回执：`.local-build/nx26/r10-migration1/iphone-display1/device-test1`。
引导后 status 未找到符合 Fastboot 要求的设备；不等于 iOS 已启动。
本候选已标记 consumed，禁止自动重复 boot。画面、实际系统几何和
MobileGestalt 型号识别尚待本轮反馈及 Recovery 日志确认。

成品：
`.local-build/nx26/r10-migration1/iphone-display1/NX721J-23G90-R10-iPhone18Pro1/boot/boot.img`。
33652736 字节，SHA-256：
`677f6269d325a202d8cb5fa68511966b14b3cfa98683fed47193d0495056ea2b`。
完整 1590 对象链接、零未定义符号、原显示对象逐字节复编、8 GiB 加载
模拟及独立 V3 回读审计通过。独立命令再次审计确认
`iphone_display_checked=true`、`ui_identity_checked=true`。
