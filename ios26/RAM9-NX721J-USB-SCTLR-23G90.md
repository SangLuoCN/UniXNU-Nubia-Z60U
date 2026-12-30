# Z60 Ultra NX721J · iOS 26.6.2 23G90 · RAM9 USB CDC

**RAM9 已移除对停用状态 SCTLR 整字值的白名单。** 允许选位要同时满足硬件归属、控制器停机、上下文未启用、无在用映射和故障等条件。只有按本轮页表生成的配置通过写入、同步、读回与绑定复核后，才能启动端点。已完成离线测试，没有引导手机。

## 实机问题与证据边界

[RAM8 追踪](/Users/zyy/Documents/ChatGPT/Z60U-IOS/.local-build/nx26/ram8-recovery.zvLXB8/analysis/timeline.md)有 97 个有效帧、1,129 条事件和约 97.2 秒的有效前缀，未封尾，前缀内无丢弃。使用新版解码器重读后与原解码逐字节一致。关键失败出现在约 40 毫秒处。

| 事件 | 实测结果 | 对 RAM9 的约束 |
|---|---|---|
| 1A2、1A5 | USB SID 0x40 没有继承项，SMMUv2 识别值为 4c017e6b / 60000047 / 5111，SCR0 为 002b0406 | 仅在缺少对应项、角色与停机检查通过时建立独立映射，冲突或未知路由仍退出 |
| 1AB | 107 组，2 个有效，105 个无效，100 个干净 | 原因不在流匹配槽数量 |
| 1AC、1AE | 71 个上下文中 3 个占用或保留，4 个有故障，余下 64 个 ACTLR 全为 3，通过 ACTLR 但全部被 SCTLR 条件排除 | 保留本机 ACTLR 检查和原值，不复制其他机型的辅助控制配置 |
| 1AD | 最后一个被拒样本为 0x2a0d6304，最低位为 0 | 仅证明该样本地址转换未启用。不是 64 个完整值，也不是所有权证明。该值仅用于测试 |
| 1AF、1A6、1A3 | 编程阶段 0，选位阶段 15，返回 4，CDC 退出 17 | 在 DMA 启动前已经退出，尚未进入 Windows 驱动绑定或 DTR 握手 |

## 其他项目怎样处理 SCTLR

| 实现 | 代码中的判断与使用场景 | RAM9 的处理 |
|---|---|---|
| [K80 FT3683](/Users/zyy/Documents/ChatGPT/Z60U-IOS/references/UniXNU-zorn/native/display/ZornFt3683AppsSmmuLease.h#L60) | 为两个触控外设取得资源。排除占用和 ASID 冲突，要求 SCTLR、页表、故障状态、ACTLR 为零。其 [USB 原型](/Users/zyy/Documents/ChatGPT/Z60U-IOS/references/UniXNU-zorn/docs/ios26-geni-uart.md#L35)实际继承了上下文 4 | 采用双扫描和占用保护，移除对本机不成立的触控复位假设 |
| [K80 SM8650 外设规划](/Users/zyy/Documents/ChatGPT/Z60U-IOS/references/UniXNU-zorn/native/video/platform/Sm8650AppsSmmuPlan.h#L40) | 先避开活动流和保留上下文，再按 SCTLR.M、CBAR.TYPE 选位 | 按功能位判断未启用状态，继续拒绝不支持的类型与读取异常 |
| [K90 Annibale USB](/Users/zyy/Documents/ChatGPT/Z60U-IOS/hackios-redmi-k90-annibale/hackios-xnu-kernel/xnu/files/iokit/Kernel/AnnibaleUsbSmmuNub.h#L378) | 逐项检查 USB SID 的重复与掩码匹配、保留上下文、CBAR 类型和 M 位，停机后才进入配置流程。该平台有自己的上下文探查与初始化方式 | 复用分阶段检查思路，选位保持只读，不照搬试写 CBAR、固定编号或平台启用常量 |
| [本机 UFS](/Users/zyy/Documents/ChatGPT/Z60U-IOS/.local-build/nx26/kernel/xnu-src/iokit/Kernel/houji-ufs-root/SmmuTakeover.h#L42)及 [NX729J](/Users/zyy/Documents/ChatGPT/Z60U-IOS/references/UniXNU-nx729j/package/SmmuBypass.h#L42) | 对空闲候选和已有映射复用使用不同条件。M 位用于排除启用项，复用已有配置要满足更严格的条件 | USB 不借用 UFS 上下文，缺失路由分支只建立有页表的受限映射 |
| [Linux SMMUv2 位定义](https://github.com/torvalds/linux/blob/master/drivers/iommu/arm/arm-smmu/arm-smmu.h#L132-L141)与[上下文初始化](https://github.com/torvalds/linux/blob/master/drivers/iommu/arm/arm-smmu/arm-smmu.c#L535-L614) | M 位为位 0。新配置按页表、地址格式和故障策略构造，启用控制值在上下文配置之后写入 | 区分旧状态、停用回读、新目标和实际读回四个阶段。原始控制值不参与生成目标字，也不直接按位拼接到新配置中 |

## 本机适配

本轮使用 [NX721J 实机资料](/Users/zyy/Documents/ChatGPT/Z60U-IOS/.local-build/nx26/r10-migration1/iphone-display1/NX721J-23G90-R10-UsbCtl-RAM9-1/source/NX721J-USB-BOARD9.json)。从设备树提取 DWC3 0x0a600000、GIC 165、SID 0x40、APPs SMMU 0x15000000、IOVA 池 0x90000000 起、36 位输出、PM8550B 中继器及 PHY 资料。使用 [RAM8 有效前缀](/Users/zyy/Documents/ChatGPT/Z60U-IOS/.local-build/nx26/ram8-recovery.zvLXB8/analysis/summary.json)核验识别值和筛选统计。没有改动中继器、USB/DP 开关、时钟表或 GPU 路径。

1. [选位](/Users/zyy/Documents/ChatGPT/Z60U-IOS/.local-build/nx26/r10-migration1/iphone-display1/NX721J-23G90-R10-UsbCtl-RAM9-1/source/emitted/NX721JUsbSelect6.h)从 ID 寄存器计算页跨度、上下文基址和仅供第二阶段使用的区域。保留 0 号、UFS、所有有效流关联的上下文和启用项的 ASID。检查 M、CBAR 类型、CBA2R、TTBR、FSR、ACTLR、全局状态和读出有效性。未启用的 SCTLR 其余位只参与稳定性核验和统计。
2. [归属复核](/Users/zyy/Documents/ChatGPT/Z60U-IOS/.local-build/nx26/r10-migration1/iphone-display1/NX721J-23G90-R10-UsbCtl-RAM9-1/source/emitted/NX721JUsbDomain6.h)在共享配置锁保护下二次选位，比较两次完整快照，第一次修改前再核对 DWC3 停机、目标流槽和上下文。若所选槽本已处于 FAULT，则不重复写入，仍必须读回 FAULT 并再次确认槽未生效。没有修改其他设备或全局策略。
3. [原有编程器](/Users/zyy/Documents/ChatGPT/Z60U-IOS/references/UniXNU-zorn/native/ios26/board/ArmSmmu4KProgram.c#L85)只在获得未启用上下文后执行。RAM9 在首次停用写入之后立即加屏障和回读。读回不为零就停止，不能继续写页表。保留原 [上下文编码及回读规则](/Users/zyy/Documents/ChatGPT/Z60U-IOS/.local-build/nx26/kernel/xnu-src/iokit/Kernel/houji-ufs-root/ArmSmmu4KContext.c#L24)，其中 ASIDPNE 和 TCR2 已有明确的单方向回读规则；没有放宽其他读回要求。
4. 继续只映射 12 KiB，前 8 KiB 供事件与控制读写，TX 4 KiB 只读。对照生成目标检查完整配置、TLB 同步、M 位、故障及 [USB 流绑定](/Users/zyy/Documents/ChatGPT/Z60U-IOS/.local-build/nx26/kernel/xnu-src/iokit/Kernel/houji-ufs-root/ArmSmmu4KStreams.c)。运行期核对控制寄存器与已通过验收的读回值，变化后停止新提交，不重试、不回收归属不明确的资源。

## 实测时看哪些记录

| 记录 | 说明 |
|---|---|
| 1AB、1AC、1AE | 流槽、上下文排除项和 ACTLR 分布。RAM9 的 1B0 另列通过安全筛选后的停用值分布 |
| 1B0 | 零值和非零数量、两类 CBAR 计数、候选 SCTLR 的按位 AND 与 OR。AND 与 OR 不同表示存在差异 |
| 1B1 | 接管前、停用写入后、生成目标、实际读回。ffffffff 表示无可用样本。目标由本轮配置生成 |
| 1B2 | 控制步骤 0 未开始、1 尝试停用、2 已验证停用、3 已尝试启用。包含流绑定阶段、原始寄存器差异位图与流路由封锁前后状态。差异位只用于排障，需与 1AF、1A6 联判。TTBR 只报告是否不同，不输出地址 |
| 1AF、1A6 | 上下文编程阶段、同步标志、故障及整体结果。只有 phase=9、rc=0 才能认定专用映射完成。阶段 6、7、8 分别检查流隔离、上下文编程、SID 绑定 |
| 1A8、1A9、1A4 | 控制器是否运行、USB 事件和 SETUP、配置与 DTR。最终以电脑收到本轮通过 CRC 校验的首包为准 |

## 主机验证与使用

[对照测试](/Users/zyy/Documents/ChatGPT/Z60U-IOS/.local-build/nx26/r10-migration1/iphone-display1/NX721J-23G90-R10-UsbCtl-RAM9-1/checks/compare.log)把 RAM8 的最后一个被拒样本统一赋给 64 个模拟候选。RAM8 筛选返回 4，RAM9 在相同条件下返回 0。该分布是假设，不能推断真实 64 个原值相同。另测 4,096 组配对的 M 位状态和 13 条编程或拒绝路径，包括二次选位期间被占用、停用写入丢失、AFE 或 MAIR 不符、流发布失败和运行期状态变化。[既有 29 个场景](/Users/zyy/Documents/ChatGPT/Z60U-IOS/.local-build/nx26/r10-migration1/iphone-display1/NX721J-23G90-R10-UsbCtl-RAM9-1/checks/route-test.log)与[模拟传输](/Users/zyy/Documents/ChatGPT/Z60U-IOS/.local-build/nx26/r10-migration1/iphone-display1/NX721J-23G90-R10-UsbCtl-RAM9-1/checks/end.log)均通过。真实 SSH 仅连本机回环，Fastboot 和串口使用模拟设备。

[镜像回读](/Users/zyy/Documents/ChatGPT/Z60U-IOS/.local-build/nx26/r10-migration1/iphone-display1/NX721J-23G90-R10-UsbCtl-RAM9-1/checks/resume-readback.json)验证 RAM8 启动参数、固件、根卷、信任缓存、Data 驱动、触控和高度等比居中裁切不变，设备树仅更新启动随机熵。新的独立窗口从相对块 14949376、绝对块 122174208 开始，512 个 4 KiB 块。要求整段空白，约 295 秒封口，不设置系统运行超时。

在原 Windows 账户退出旧窗口，把 [RAM9 离线桥接器](/Users/zyy/Documents/ChatGPT/Z60U-IOS/.local-build/nx26/r10-migration1/iphone-display1/NX721J-23G90-R10-UsbCtl-RAM9-1/NX721J-LAN-V3-RAM9.zip) 解压至新目录并运行 START.cmd。沿用已有配对和已尝试记录。Mac 打开 [实时日志](/Users/zyy/Documents/ChatGPT/Z60U-IOS/.local-build/nx26/r10-migration1/iphone-display1/NX721J-23G90-R10-UsbCtl-RAM9-1/Mac-Live/查看实时日志.command)。核验 V3、cdc_version=9、BOOT、设备身份、本轮试验 ID 和镜像摘要后，待收到本轮明确授权再临时引导。保持手机连接 Windows。若未出现串口，建议自进入桌面后再等待至少 5 分钟才进入 Recovery，以覆盖追踪封尾。

[测试镜像](/Users/zyy/Documents/ChatGPT/Z60U-IOS/.local-build/nx26/r10-migration1/iphone-display1/NX721J-23G90-R10-UsbCtl-RAM9-1/boot/boot.img) SHA-256 为 `287372ec85d62cf44d81aebb982ec0847a61c3931d544272ecabb4d08694055c`，试验 ID 为 `2c440620fc254cc9c88eb0e8125bc6c1`。
