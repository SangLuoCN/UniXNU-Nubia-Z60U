# NX721J · iOS 26.6.2 23G90 · RAM6 USB CDC 测试

**RAM5 在 USB 控制器复位前就因缺少 DMA 路由停止。** RAM6 给这个分支增加了专用映射。下述修复已通过离线测试和镜像回读，实际 USB 连接尚待验证。

## RAM5 实机证据

[只读采集回执](/Users/zyy/Documents/ChatGPT/Z60U-IOS/.local-build/nx26/ram5-recovery.SIbWZS/capture/acquisition.json)显示，已采集 514 个区间、1,046,678 页，基础种子、元数据、页数据解压与双读校验通过，写入和 discard 计数未变化。Recovery 日志、内核日志、logcat 和设备树可用。pstore 为空，last_log、last_kmsg 不可用。RAM5 重启前写入内存的统一日志和 IPS 未持久化。持久基础卷的种子、覆盖流、元数据、区间索引及主备 GPT 摘要与 RAM3 留存的清单相同。

[启动时间线](/Users/zyy/Documents/ChatGPT/Z60U-IOS/.local-build/nx26/ram5-recovery.SIbWZS/analysis/timeline.md)与[本轮桥接回执](/Users/zyy/Documents/ChatGPT/Z60U-IOS/.local-build/nx26/r10-migration1/iphone-display1/device-ram5.aOB0S2/result.json)的试验标识一致。追踪正常封口，覆盖 295.052 秒、147 帧记录、1,746 条事件、零丢弃。计时起点是签名根卷交接后的追踪启动，不是按下电源键。

| 证据 | 解释 |
|---|---|
| 0.000959 秒，事件 1A2，result=1，a=7，b=0 | [RAM5 预检](/Users/zyy/Documents/ChatGPT/Z60U-IOS/.local-build/nx26/r10-migration1/iphone-display1/NX721J-23G90-R10-Live-RAM5-1/source/emitted/ZornUsbCdcProbe26.h)枚举值 7 为 MissingStream。电源、部分核心时钟、控制器身份、设备角色、停机和 SMMU 识别检查已过，SID 0x40 匹配数为零。 |
| 无 1A3、1A4 | [RAM5 调用条件](/Users/zyy/Documents/ChatGPT/Z60U-IOS/.local-build/nx26/r10-migration1/iphone-display1/NX721J-23G90-R10-Live-RAM5-1/source/emitted/NX721JCdc5.inc)仅接受 IdentityRoute。线程未进入 CDC 发送函数，尚未执行 PHY 参考时钟准备、控制器复位、端点配置和 DTR 握手。 |
| Windows 等待 360 秒，0 字节，用户未见新增设备 | 与设备端记录一致。当前证据足以解释本轮不枚举，但无法确定哪一阶段没有建立或清除了固件路由，也无法提前排除后续 PHY 或主机驱动问题。 |
| 桌面观测 | 主屏替代快照已装入内存。之后观察到对应页读 14、写 807 次，不能据此判定用户最终看到的壁纸。最后一次样本的显示写入为 2,381 次。未根据静置窗口推算交互帧率。 |

## 与 K80 对照

1. [K80 USB 预检和实测](/Users/zyy/Documents/ChatGPT/Z60U-IOS/references/UniXNU-zorn/docs/ios26-geni-uart.md#L31)从固件继承了 SID 0x40 的唯一匹配，实测上下文为 4。[实机寄存器记录](/Users/zyy/Documents/ChatGPT/Z60U-IOS/references/UniXNU-zorn/docs/evidence/k80-ios26-usb-cdc-ref-observed-2026-11-13.json)显示路由有效但当时两路 PHY 参考时钟原本关闭。完成参考时钟投票、上电与复位检查后，Mac 收到 49 字节，设备记录 124 个事件、22 个控制请求。RAM5 的失败时间更早，单改 Windows 驱动或延长握手时间不会让这段代码执行。
2. [K80 v362–363](/Users/zyy/Documents/ChatGPT/Z60U-IOS/references/UniXNU-zorn/docs/handoff-2026-11-19-k80-ios26-v362-v363.md#L11)在触控外设上遇到过没有匹配项的情况。[路由选择与受控绑定](/Users/zyy/Documents/ChatGPT/Z60U-IOS/references/UniXNU-zorn/native/display/ZornFt3683AppsSmmuLease.h)扫描有效槽位及占用中的上下文和 ASID，保留 UFS，建立并审计 4 KiB 粒度页表。[v370 的接口](/Users/zyy/Documents/ChatGPT/Z60U-IOS/references/UniXNU-zorn/native/ios26/board/include/ZornFt3683AppsSmmuLink26.inc)在共享配置锁外有界等待，并在操作前复核控制器已停机。RAM6 把这套外设处理方式适配到 USB。K80 的 USB 实测只覆盖已有路由，不能当作此新分支的真机证明。
3. [本机 FDT](/Users/zyy/Documents/ChatGPT/Z60U-IOS/.local-build/nx26/ram5-recovery.SIbWZS/capture/fdt.bin)给出 DWC3 基址 0x0a600000、SID 0x40、IOVA 池起点 0x90000000。RAM6 保留已验证的唯一继承路由分支。只有 MissingStream 且匹配数为零时才尝试分配，拒绝重叠、翻译状态不明、控制器忙或全局故障。不会把 K80 的上下文 4 写死到本机。

## RAM6 做了哪些改动

- [地址映射](/Users/zyy/Documents/ChatGPT/Z60U-IOS/.local-build/nx26/r10-migration1/iphone-display1/NX721J-23G90-R10-UsbRoute-RAM6-1/source/NX721JUsbDomain6.h)和[内核接入](/Users/zyy/Documents/ChatGPT/Z60U-IOS/.local-build/nx26/r10-migration1/iphone-display1/NX721J-23G90-R10-UsbRoute-RAM6-1/source/NX721JUsbAttach6.inc)只在 DWC3 停止、全局策略符合要求并持有共享配置锁时绑定一条精确 SID。复用已链接的 ArmSmmu4K 接口，动态选择空闲槽和上下文，重新检查占用状态，发布后回读。没有修改全局路由策略，不接管其他设备。新页表仅映射 12 KiB，前 8 KiB 供事件环、控制和描述符读写，发送页 4 KiB 为设备只读。表和缓冲区在本次引导期间保留，发生不确定状态时不复用。
- [CDC 驱动](/Users/zyy/Documents/ChatGPT/Z60U-IOS/.local-build/nx26/r10-migration1/iphone-display1/NX721J-23G90-R10-UsbRoute-RAM6-1/source/usb5/NX721JUsbCdc5.c)用设备地址写事件环和传输描述符，CPU 缓存维护仍用物理地址。检查故障并停止后续提交。沿用 RAM5 的 NXLIVE05 格式、独立环形缓存和约 30 分钟采集时限。设备端只发送结构化诊断，不开放终端。
- [独立回读](/Users/zyy/Documents/ChatGPT/Z60U-IOS/.local-build/nx26/r10-migration1/iphone-display1/NX721J-23G90-R10-UsbRoute-RAM6-1/checks/resume-readback.json)核对了 RAM5 与 RAM6 的启动参数、固件、根卷、信任缓存、触控、显示几何、Data 驱动及设备树，保留启动随机熵差异。新的保留窗口起始相对块 14947840，绝对块 122172672，512 个 4 KiB 块。先检查整段空白，约 295 秒封口，保留 RAM5 记录。不刷写 boot，不重置 Data。
- [主机测试](/Users/zyy/Documents/ChatGPT/Z60U-IOS/.local-build/nx26/r10-migration1/iphone-display1/NX721J-23G90-R10-UsbRoute-RAM6-1/checks/route-test.log)复用 K80 寄存器数据和模拟槽位，先验证单一继承路由，再移除 USB 匹配项，复现 MissingStream。覆盖 UFS 与 ASID 排除、只读发送页、页表损坏、已有路由冲突、失去停机条件、读写故障和超时。[传输测试](/Users/zyy/Documents/ChatGPT/Z60U-IOS/.local-build/nx26/r10-migration1/iphone-display1/NX721J-23G90-R10-UsbRoute-RAM6-1/checks/end.log)使用真实 RAM6 包、本机回环 SSH、模拟 Fastboot 与 COM 口，6,818 条模拟事件逐字节一致。均未操作手机。

## 下一次测试

1. 在原 Windows 账户关闭旧版桥接器，将 [RAM6 Windows 离线包](/Users/zyy/Documents/ChatGPT/Z60U-IOS/.local-build/nx26/r10-migration1/iphone-display1/NX721J-23G90-R10-UsbRoute-RAM6-1/NX721J-LAN-V3-RAM6.zip) 解压至新目录，运行 START.cmd。无需清除旧配置或重新配对。RAM5 版只认旧镜像，无法自动收取这次记录。手机留在 Windows，不要同时打开其他串口软件。
2. Mac 使用 [查看实时日志.command](/Users/zyy/Documents/ChatGPT/Z60U-IOS/.local-build/nx26/r10-migration1/iphone-display1/NX721J-23G90-R10-UsbRoute-RAM6-1/Mac-Live/查看实时日志.command)。Windows 的 waiting 会说明未找到匹配 VID/PID 的 COM 口、设备标识不一致或端口无法打开。connected 表示串口已打开，receiving 才表示收到通过校验的首包。Mac 可关闭后再打开续读。
3. 仅在本轮得到明确授权后走既有 V3 临时引导流程。引导前核验 protocol=3、armed=true、cdc_version=6、cdc_state=idle、当前试验标识和摘要、配对设备身份及 Fastboot 模式，无其他测试占用后再上传和回读。单次引导，回执不明仅查状态。
4. 回收检查顺序如下。1A2 为原始预检，若先报 7，再看 1A6。1A6 的 rc=0 且 phase=9 表示专用映射通过回读。1A7 表示 DMA 保护停止，1A8 为 DWC3 启动，1A9 为 USB 事件、SETUP 和发送进度，1A4 为配置与 DTR，1A3 和 1AA 为退出及 PHY 记录。没有看到 1A6 时还要检查是否采用了原有继承路由，以及复位是否已完成。若串口无数据，回收 RAM6 保留窗口，不重复引导同一摘要。

本轮试验 ID 为 `3a369dae5c195aebb2b1abdc9b390c36`。[boot.img](/Users/zyy/Documents/ChatGPT/Z60U-IOS/.local-build/nx26/r10-migration1/iphone-display1/NX721J-23G90-R10-UsbRoute-RAM6-1/boot/boot.img) SHA-256 为 `337063301c5aaf86efa54942c528c3b4117918e52c98264d7fe4ad18ffc17134`。
