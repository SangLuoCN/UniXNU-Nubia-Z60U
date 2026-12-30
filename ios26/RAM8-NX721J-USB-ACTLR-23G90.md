# NX721J · RAM7 实机复盘与 RAM8 USB CDC 修复

**RAM7 找到了 100 个干净的流匹配项，但没有选到可用的地址转换上下文。** USB 在发布 DMA 事件环前退出。RAM8 针对本机观测到的 ACTLR 值修正选择逻辑。实际枚举和收包有待实机测试。

## 证据和结论

[采集证明](/Users/zyy/Documents/ChatGPT/Z60U-IOS/.local-build/nx26/ram7-recovery.vePhvQ/capture/acquisition.json)对应 [RAM7 引导回执](/Users/zyy/Documents/ChatGPT/Z60U-IOS/.local-build/nx26/r10-migration1/iphone-display1/device-ram7.cuCrzU/result.json)。本轮试验 ID 为 `8e2d4da7e92f55aa6f8ac0c244353f1b`。追踪窗口双读一致，基础卷的 514 个覆盖区间各核验两遍，元数据稳定，写入和丢弃计数未变化。已验证旧数据段复用副本，采集过程没有改动设备。Recovery 下本机 DWC3 已配置为高速设备。pstore 为空，last_log 和 last_kmsg 不可用。重启后无法恢复 iOS 内存覆盖区新增的日志与崩溃文件。

[时间线](/Users/zyy/Documents/ChatGPT/Z60U-IOS/.local-build/nx26/ram7-recovery.vePhvQ/analysis/timeline.md)正常封口，覆盖 295.035 秒，145 帧、1,752 条事件、零丢弃。时间从追踪器启动计算。

| 时间 | 事件 | 证据 |
|---|---|---|
| 1.028 ms | 1A2、1A5 | SID 0x40 无继承路由，进入本机专用映射分支。ID0/1/2 为 0x4c017e6b、0x60000047、0x5111，SCR0 为 0x002b0406。 |
| 28.883 ms | 1AB | 107 个流匹配组中 2 个有效，105 个无效。100 个符合严格空槽条件，另外 5 个不采用。 |
| 28.883 ms | 1AC、1AD | 71 个上下文中 3 个占用或保留，4 个故障状态非零，64 个命中旧版 ACTLR 非零排除条件。最后一个此类样本为 0x3。旧代码在该条件处提前跳过，无法判断这些上下文是否都能通过后续检查，也无法知道全部 64 个的取值。 |
| 28.883 ms | 1A6 | phase=15、rc=4，匹配项可用但上下文为空。所打印的 slot=0、bank=0 是未提交计划的初值。 |
| 28.884–28.885 ms | 1A3、1AA | 退出码 17，USB 事件和 SETUP 均为 0。复位位已清，两个 PHY 参考时钟回读均为 1。该次退出早于端点启动及 Windows 串口驱动绑定。 |

[RAM7 选择器](/Users/zyy/Documents/ChatGPT/Z60U-IOS/.local-build/nx26/r10-migration1/iphone-display1/NX721J-23G90-R10-NXUSB-RAM7-1/source/emitted/NX721JUsbSelect6.h)继承了 [K80 触控实现](/Users/zyy/Documents/ChatGPT/Z60U-IOS/references/UniXNU-zorn/native/display/ZornFt3683AppsSmmuLease.h#L125)对非零 ACTLR 的排除条件。K80 的 [USB 实测](/Users/zyy/Documents/ChatGPT/Z60U-IOS/references/UniXNU-zorn/docs/ios26-geni-uart.md#L35)使用继承路由。其 [SM8650 外设规划代码](/Users/zyy/Documents/ChatGPT/Z60U-IOS/references/UniXNU-zorn/native/video/platform/Sm8650AppsSmmuPlan.h#L60)按占用和控制状态选择上下文。这里以本机实测为准，不套用 K80 的上下文编号、GPU 调参或其他外设的 SID。

## RAM8 改动

- 从 [Z60U 本轮设备树和追踪](/Users/zyy/Documents/ChatGPT/Z60U-IOS/.local-build/nx26/r10-migration1/iphone-display1/NX721J-23G90-R10-UsbAux-RAM8-1/source/NX721J-USB-BOARD8.json)重新提取板级参数。USB SID 0x40、IOVA 池 0x90000000–0xefffffff、36 位地址、107 个流匹配组和 71 个上下文与上一轮一致。APPs SMMU 的 qcom,actlr 表没有覆盖该 USB SID 的专用规则。没有证据需要改动 PM8550B 中继器、USB/DP 开关或 Windows 驱动。
- [本机选择逻辑](/Users/zyy/Documents/ChatGPT/Z60U-IOS/.local-build/nx26/r10-migration1/iphone-display1/NX721J-23G90-R10-UsbAux-RAM8-1/source/emitted/NX721JUsbSelect6.h)优先选择 ACTLR 为 0 的合格项，其次只接纳观测值 0x3。逐个实读，不推定所有上下文相同。保留有效流、UFS、在用 ASID、页表残留、故障、控制寄存器与类型检查。未知值仍拒绝。不写 ACTLR，不关闭 SMMU，不扩大原 12 KiB 映射。
- [上下文编程](/Users/zyy/Documents/ChatGPT/Z60U-IOS/.local-build/nx26/r10-migration1/iphone-display1/NX721J-23G90-R10-UsbAux-RAM8-1/source/emitted/NX721JUsbDomain6.h)将 ACTLR 纳入两次计划比较，首次修改、编程前、绑定前与运行期均核对其稳定性。变化则不再提交。1AE 输出通过前置筛选后的 ACTLR 零值、0x3 和未知值数量、最终可选数量及选定与回读值。1AF 记录上下文编程阶段、状态位和故障状态。若 1AE 输出 ffffffff，表示未选定或尚无回读。
- 保留 RAM7 启动参数、固件、根卷、信任缓存、触控和显示几何、临时 Data 驱动与 30 分钟的 CDC 采集时限。新的保留窗口相对块 14948864、绝对块 122173696，512 个 4 KiB 块。先检查空白，约 295 秒封口，保留旧轮次数据。

## 验证与实机验收

[选位对照](/Users/zyy/Documents/ChatGPT/Z60U-IOS/.local-build/nx26/r10-migration1/iphone-display1/NX721J-23G90-R10-UsbAux-RAM8-1/checks/ab.log)使用两版实际生成的选择器和相同模拟输入。两种与 RAM7 统计相符的输入中，分别将 64 个或仅 1 个非零样本设为 0x3，RAM7 均返回容量不足，RAM8 分别选出 64 个或 1 个。全是未知值时两版均拒绝。这些是模拟分布。[29 项场景验证](/Users/zyy/Documents/ChatGPT/Z60U-IOS/.local-build/nx26/r10-migration1/iphone-display1/NX721J-23G90-R10-UsbAux-RAM8-1/checks/route-test.log)还覆盖了寄存器变化、故障、映射越界和冲突保护。[传输测试](/Users/zyy/Documents/ChatGPT/Z60U-IOS/.local-build/nx26/r10-migration1/iphone-display1/NX721J-23G90-R10-UsbAux-RAM8-1/checks/end.log)通过本机回环 SSH 与模拟 COM、Fastboot 验证 6,823 条事件。[镜像回读](/Users/zyy/Documents/ChatGPT/Z60U-IOS/.local-build/nx26/r10-migration1/iphone-display1/NX721J-23G90-R10-UsbAux-RAM8-1/checks/resume-readback.json)已通过。未执行实机引导。

使用同一 Windows 账户关闭旧桥接窗口，解压 [RAM8 离线包](/Users/zyy/Documents/ChatGPT/Z60U-IOS/.local-build/nx26/r10-migration1/iphone-display1/NX721J-23G90-R10-UsbAux-RAM8-1/NX721J-LAN-V3-RAM8.zip) 至新目录，运行 START.cmd，保留原有配对。旧版只匹配先前镜像。Mac 可打开 [查看实时日志.command](/Users/zyy/Documents/ChatGPT/Z60U-IOS/.local-build/nx26/r10-migration1/iphone-display1/NX721J-23G90-R10-UsbAux-RAM8-1/Mac-Live/查看实时日志.command)。本轮明确授权后按现有 V3 流程临时引导。核验 cdc_version=8、cdc_state=idle、目标摘要与设备身份，手机保持连接 Windows。单次尝试，不自动重试。

[boot.img](/Users/zyy/Documents/ChatGPT/Z60U-IOS/.local-build/nx26/r10-migration1/iphone-display1/NX721J-23G90-R10-UsbAux-RAM8-1/boot/boot.img) SHA-256 为 `046daa523635dbc07571176b8c9cd102050a84635893ebab2ea5a18205d61f7d`，试验 ID 为 `fe7e60445aa8d34a62b034d9d48aeaf4`。优先核对 1AE、1AF、1A6，映射成功为 phase=9 且 rc=0。之后查看 1A8 控制器启动、1A9 的 SETUP 次数和 1A4 的配置与 DTR 状态。Windows 和 Mac 均收到本轮有效首包后才能确认 CDC 工作。若仍未枚举，回收独立窗口。
