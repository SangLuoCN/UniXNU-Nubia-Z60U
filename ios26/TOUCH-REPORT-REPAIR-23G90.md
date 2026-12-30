# iOS 26 设置页面触控修复

## 对应现场

针对本轮 iOS 26 / 23G90 会话 `58DBE451-C9B4-4CBF-A189-C53410792278`。
Setup 已进入 `BuddyUpdateFinishedController`；Goodix 9916R 和 HID 已注册，
但内核大量出现 `discard result=4 status=80 count=1`，一度累计成功 63 帧、
错误 160 次。Result 4 为 Unsupported。详情及原始证据目录见
`LAYOUT3-SETUP-ANALYSIS-23G90.md`。

## 按参考实现修正接触类型

先核对 `references/UniXNU-nx769j/package/touch/GoodixTouch.cpp` 的同类
Berlin-D 处理：接触 ID 为高 4 位、type 为低 4 位；type 1/3 作为 stylus
跳过，其余按触点处理。Linux Goodix Berlin 的现行公开实现也使用该区分。
没有把修改 iOS 27 作为本轮修复；目标对象仍是 iOS 26 的原触控对象槽。

原 `NX721JGoodix26.h` 以“type 非零”直接拒绝整帧，和参考行为不一致。
新实现：

- 先校验完整头和负载 checksum、接触数量、ID 范围及重复 ID，再输出。
- type 1/3 只跳过对应 stylus，其余合法触点保留，不因混合帧中的 stylus
  丢弃全部手指；被保留的坐标继续核对本机面板范围。
- stylus-only 报告生成有效空手指帧，经原 HID 集合处理释放之前的手指，
  不再将其算成错误并触发不必要的协议重初始化。
- ACK、总线失败、校验失败和边界失败仍保留真实失败语义；ACK 失败不
  提交帧或新的诊断状态。
- 限量记录实际 contact type mask、报告数／接受数／跳过数，以及前 8 次
  实际送入 HID 的按下。旧日志没有保存 contact type，所以上述修改没有
  声称“已经从实机读到 type 2”；新版本可以直接验证这个问题。

## 与高度铺满显示配套

原 HID 把整个物理面板简单归一化到整个逻辑画布。显示改为按高度铺满、
宽度居中裁切后，两者横向范围不再完全相同。

新增 `NX721JTouchLayout26.h` 反算显示变换：使用同一高度比例，补偿横向
居中裁切，保持纵向映射不变。1206×2622 的画布和 1116×2480 的面板
保持不变；不会把 NX769J 旧画布的固定偏移照搬进来。

该逆变换只在显式 iPhone display 构建中编入，普通配置保留全画布映射。
`touch_gpio26.py` 生成固定的 profile 源并保存摘要；`iphone_display26.py`
审核触摸逆变换必须与显示配置一致。旧候选保留原回执，不覆盖其内容。

## 构建和验证

原触控基线使用旧版协议头，通过固定 SHA 的 clang VFS overlay 恢复原始
编译输入，重编后仍与原对象逐字节一致。没有删掉或放宽基线相等检查。
然后才将新驱动编译到同一个 `1305-NX721JTouch26.cpo` 槽。

已通过：

- 实际 Reader 传输和解析的 ASan/UBSan 测试：0–10 触点、分段读、多种接触
  类型、混合 stylus、全 stylus 释放、坏 checksum、重复 ID、越界及失败 ACK。
- 32,768 个横向归一化采样点与连续显示逆变换比较，单调、左右对称，
  纵向保持原值；非法输入不部分提交。
- 所有 1116 个物理横坐标与实际显示矩形变换往返比较，误差小于 1 像素。
- GPIO-SPI/RPMh 供电、超时与资源异常回归；真实 NX721J 输入保持。
- 无 Home 键／手机素材配置及硬件／存储字段回归。
- GPU owner 复用和真实 XNU 参数解析回归。
- 1590 个对象完整链接，0 未定义符号；8 GiB 加载模拟、原根卷及信任输入、
  固件 RNG、返回策略和独立 V3 解包审核。
- 最终再解包 boot.img，确认触摸映射和限量诊断字符串确实编入，机型、
  按键、素材和真实 NX721J compatible 与本轮目标一致。

成品：
`.local-build/nx26/r10-migration1/iphone-display1/NX721J-23G90-R10-iPhone17Pro-touch4/boot/boot.img`

大小 33,656,832 字节，SHA-256：
`c7654df8725a4e9b0cfff3d574e1a446fd36084a23877e250145208e2eb9e824`。

内核 SHA-256：
`d8b85d89e424e188f8af2317ea69eb12431706837843e4a4eae1dfbf9bf2301c`。

关键回执在 `checks/actual-image-input.json`、`checks/touch-gpio.json`、
`checks/gpu-owner-regression.json`、`checks/independent-audit.json`。
源码快照和完整 SHA 清单随成品保留。

## 尚需实机验证

本轮未操作手机或执行引导，候选未消费。下一次须通过原配对 Windows
协议 3 通道进行一次临时引导，不能改用 Mac fastboot 或复用旧摘要。

验收应检查实际类型报告、down/move/up 是否到达，点击位置与高度铺满的
画面是否一致，Continue 控件是否可见／响应以及设置页是否推进。当前
Recovery 没有运行时视图树，因此没有声称触控修复会直接恢复缺失的控件。

本轮没有修改 Setup/激活状态、重置 Data 或伪造 Metal 设备。完整 GPU
runtime 尚未启用；Metal 及 activation 仍是独立的待解决／待验证条件，
不能把本次输入修复写成黑底和进入桌面均已实机通过。
