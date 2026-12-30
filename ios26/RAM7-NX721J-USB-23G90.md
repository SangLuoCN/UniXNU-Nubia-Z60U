# Z60 Ultra NX721J · RAM6 USB 实测与 RAM7 适配

**RAM6 已进入 iOS，USB 卡在为 DWC3 选取地址映射资源的阶段。** 固件没有给 USB 留下可继承的流匹配项。RAM6 尝试创建专用映射，选位时返回容量错误。此时尚未发布 DMA 事件环，也没有启动 USB 端点，电脑收不到描述符。RAM7 是针对此阶段的候选修复，尚未实机引导。

## 同轮证据

- [采集清单](/Users/zyy/Documents/ChatGPT/Z60U-IOS/.local-build/nx26/ram6-recovery.1LgKuk/capture/acquisition.json)与[USB 状态](/Users/zyy/Documents/ChatGPT/Z60U-IOS/.local-build/nx26/ram6-recovery.1LgKuk/recovery-usb.txt)来自本机 Recovery，设备和 GPT 已核验。514 段、1,046,678 页双读摘要一致。通过 APFS 克隆复用已核对的基础数据并逐段解压校验，元数据、追踪记录及写入和 discard 计数稳定。pstore 空，last_kmsg 和 last_log 不可用，重启后没有本轮内存 Data 的新增统一日志或 IPS。
- [运行时间线](/Users/zyy/Documents/ChatGPT/Z60U-IOS/.local-build/nx26/ram6-recovery.1LgKuk/analysis/timeline.md)和[临时引导回执](/Users/zyy/Documents/ChatGPT/Z60U-IOS/.local-build/nx26/r10-migration1/iphone-display1/device-ram6.S3zMVt/result.json)的标识均为 3a369dae5c195aebb2b1abdc9b390c36。144 帧有效，295.047 秒封口，保存 1,752 条事件，源端丢弃 4 条。首次丢弃在追踪约 220.44 秒时出现。普通事件恰好达到 768 条，启动关键事件和周期统计未超限。解码器因此返回 2，不能称为零丢失。
- 计时从追踪器启动算起。以下事件先于任何已记录的丢弃。

| 时间 | 事件 | 设备端结论 |
|---|---|---|
| 1.119 ms | 1A2，7 / 0 | MissingStream，SID 0x40 未命中。RAM5 停在此处，RAM6 继续进入修复分支。 |
| 1.119 ms | 1A5 | ID0=0x4c017e6b，ID1=0x60000047，ID2=0x5111，SCR0=0x002b0406。 |
| 42.057 ms | 1A6，phase=2，rc=4 | ArmSmmu4KCapacity。对照 [RAM6 选择器](/Users/zyy/Documents/ChatGPT/Z60U-IOS/.local-build/nx26/r10-migration1/iphone-display1/NX721J-23G90-R10-UsbRoute-RAM6-1/source/emitted/NX721JUsbSelect6.h)，空闲流槽和上下文选择失败均走此返回值。失败后输出结构保留零值，不能解读为使用了槽 0 或上下文 0。此时尚未进入页表构建。 |
| 42.059 ms | 1A3，rc=17 | 地址绑定或检查失败，USB 事件与 SETUP 均为 0。结合上一条确定是选择资源失败。 |
| 42.059 ms | 1AA | DCTL=0x10f00000，软复位位已清，两路 PHY 参考时钟回读均为 1。没有证据把这次退出归因于 PHY 复位超时。 |

## 以本机为准的硬件核对

| 项目 | Z60U 实测或本机设备树 | 对适配的影响 |
|---|---|---|
| USB 与角色 | DWC3 0x0a600000，SPI 133，GIC 165。Recovery 为 device、sink、configured、high-speed | 本机控制器和数据线在 Recovery 下可用，不能据此认定 iOS 已初始化它们。 |
| 设备地址 | SID 0x40，mask 0，IOVA 池 0x90000000–0xefffffff，使用 36 位 IOVA 的 ANOC1 | 地址与 RAM6 对得上，专用域只映射前三个 4 KiB 页面，TX 仍只读。 |
| APPs SMMU | QSMMU v500，0x15000000，107 组、71 个上下文，36 位输出。Recovery 内核也报告 107/71 | 数量来自芯片能力，不能推算引导时实际空闲数量。 |
| 板级链路 | eUSB2 PHY 0x088e3000，PM8550B 设备侧中继器 fd00，Nubia USB/DP 开关，设备侧调参 0c/51、03/54、07/57 | 已记录本机参数，没有证据要求重写 PMIC 或切换引脚。仅在 USB 启动成功但无主机请求时继续查此链路。 |
| 与 K80 的差别 | [K80 实测](/Users/zyy/Documents/ChatGPT/Z60U-IOS/references/UniXNU-zorn/docs/ios26-geni-uart.md#L35)继承了一个匹配项，指向上下文 4。本机 RAM5、RAM6 均为零 | 不能照抄 4 号上下文。两者 SCR0 有差别，但都通过 RAM6 的全局策略掩码检查。 |
| 数据来源 | [实机提取摘要](/Users/zyy/Documents/ChatGPT/Z60U-IOS/.local-build/nx26/r10-migration1/iphone-display1/NX721J-23G90-R10-NXUSB-RAM7-1/source/NX721J-USB-BOARD7.json)和[提取程序](/Users/zyy/Documents/ChatGPT/Z60U-IOS/.local-build/nx26/r10-migration1/iphone-display1/NX721J-23G90-R10-NXUSB-RAM7-1/source/nx_usb_board7.py) | UEFI 仓库中名为 nx721j.dtb 的静态文件标明 giulia。RAM6 的 boot.img 没有追加该 DTB，因此不能把这个文件当成本次故障原因。RAM7 绑定本机 FDT 和同轮内核识别值。 |

## 修复和验证

RAM6 借用了 K80 触控的保守判断，只有 SMR 全零且 S2CR 恰为零或 FAULT 才算候选，还要求上下文控制寄存器全零。[本机现有 UFS 选择代码](/Users/zyy/Documents/ChatGPT/Z60U-IOS/.local-build/nx26/kernel/xnu-src/iokit/Kernel/houji-ufs-root/SmmuTakeover.h)和[SM8650 外设选择实现](/Users/zyy/Documents/ChatGPT/Z60U-IOS/references/UniXNU-zorn/native/video/platform/Sm8650AppsSmmuPlan.h)会区分有效位、占用状态和复位值。RAM6 缺少逐类统计，暂不能证明真实寄存器中究竟哪个值被排除了。

- [RAM7 选位逻辑](/Users/zyy/Documents/ChatGPT/Z60U-IOS/.local-build/nx26/r10-migration1/iphone-display1/NX721J-23G90-R10-NXUSB-RAM7-1/source/NX721JUsbSelection7.inc)先扫描所有有效流，避免覆盖任何活动项。优先原有空白槽，再考虑 VALID 为零、匹配内容为空或仅保留本机 USB SID 的已知复位形式。忽略未激活项的 SHCFG 差异，绝不发布直通映射。重复读取候选，首次写入前再次确认同一槽仍未生效。先设为 FAULT 并要求读回一致，再绑定专用页表。
- 跳过 0 号上下文、UFS、活动流和在用 ASID。只接受未启用且符合限定控制值的上下文，保留非空页表、异常、未知 ACTLR 和不兼容类型。找不到合格项则停止，绝不全局复位 SMMU。
- 阶段 14 表示没有合格流槽，15 表示没有合格上下文，16 表示两者均无。1AB 记录各类流槽计数和选择级别，1AC 记录上下文排除原因，1AD 记录有限寄存器样本。普通事件配额从 768 调至 832，总队列仍为 8192。
- [模拟测试](/Users/zyy/Documents/ChatGPT/Z60U-IOS/.local-build/nx26/r10-migration1/iphone-display1/NX721J-23G90-R10-NXUSB-RAM7-1/checks/route-test.log)覆盖 22 种情形，含非零复位、候选变化、页表异常、重叠、超时和资源不足分类。[镜像回读](/Users/zyy/Documents/ChatGPT/Z60U-IOS/.local-build/nx26/r10-migration1/iphone-display1/NX721J-23G90-R10-NXUSB-RAM7-1/checks/resume-readback.json)确认 RAM6 的启动参数、根卷、固件、信任缓存、Data 驱动及触控缩放不变，设备树保留启动随机熵差异。[传输验证](/Users/zyy/Documents/ChatGPT/Z60U-IOS/.local-build/nx26/r10-migration1/iphone-display1/NX721J-23G90-R10-NXUSB-RAM7-1/checks/end.log)使用本机回环 SSH 和模拟 Fastboot、COM，逐字节核对 6,821 条事件。实际端口出现和首包接收仍待验证。

## 上机

关闭原 Windows 桥接窗口，用同一账户将 [RAM7 离线包](/Users/zyy/Documents/ChatGPT/Z60U-IOS/.local-build/nx26/r10-migration1/iphone-display1/NX721J-23G90-R10-NXUSB-RAM7-1/NX721J-LAN-V3-RAM7.zip) 解压到新目录，运行 START.cmd，保留现有配对与已尝试记录。Mac 打开 [实时查看器](/Users/zyy/Documents/ChatGPT/Z60U-IOS/.local-build/nx26/r10-migration1/iphone-display1/NX721J-23G90-R10-NXUSB-RAM7-1/Mac-Live/查看实时日志.command)。手机保持连接 Windows，避免在测试中换线。新包只匹配本轮标识，不复用 RAM6 采集器。

本轮 [boot.img](/Users/zyy/Documents/ChatGPT/Z60U-IOS/.local-build/nx26/r10-migration1/iphone-display1/NX721J-23G90-R10-NXUSB-RAM7-1/boot/boot.img) 的 SHA-256 为 `7e7c5394bba0e7ce5552383591d8c95504d26702f53653494bc60a9c358d5059`。试验 ID 为 `8e2d4da7e92f55aa6f8ac0c244353f1b`。获准后走已配对的 V3 单次临时引导流程，先检查 cdc_version=7 和本轮摘要。独立追踪窗口相对块 14948352、绝对块 122173184，512 个 4 KiB 块，先检查空白。无数据时回收 RAM7 追踪，不自动重试引导。

验收以 1A6 的 phase=9、rc=0，随后 1A8 控制器启动、1A9 有 SETUP、1A4 配置和 DTR 成功、Windows 与 Mac 收到相符首包为准。单凭进桌面无法确认 USB 已恢复。
