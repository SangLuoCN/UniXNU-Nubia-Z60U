# NX721J iOS 26.6.2 P0 进度与 RAM11 资源验证

沿用现有项目与 23G90 系统卷。此次没有对实机执行命令。RAM11 是资源验证镜像。它会请求板级资源、时钟、电源域和受保护的寄存器映射，扫描输出保持原样。它没有启用 Adreno 命令执行、Metal 系统合成或 DPU 直接翻页。下列测试结果来自构建主机。

## 固定工具与镜像

- Windows 使用工作区根目录的 `NX721J-LAN-V3-AutoCDC.zip`，首次使用需解压到独立目录，在原配对账户运行 START.cmd。兼容的后续镜像沿用同一窗口，不需要逐轮换包。既有配对与 consumed 记录保留。仅可临时引导，仍需逐轮授权。
- Windows 端采用 V3、cdc_auto=true，独立校验每次上传的摘要、内嵌产品名、序列号与二进制轮次。串口按 VID/PID 和完整序列号筛选。无 CDC 描述的普通镜像走原版校验。不同轮次按摘要回收日志，未关闭的旧采集仍在运行时拒绝新引导。
- Mac 继续使用 .local-build/nx-lan/v3/connect.py 的原配对和固定主机密钥。授权后依次 status、upload、verify、boot、status。必须验证设备匹配、pineapple、bootloader Fastboot、已解锁、BOOT 开启及独立回读结果。使用包内 Mac-Live 的查看器。未授权、存在其他测试或回执不明确时不引导，不自动重试。
- 发布包只使用 `RAM11-测试包/boot/boot.img`。当前摘要为 `f0c4d2955729124823f2f93faa57b4703fc786ca90ee934330f8858c122ce40f`。此前离线构建的中间包不用于引导。试验标识为 `84ac1c0378f17720395d69b3c08e518f`，此次专用诊断保留区相对块 14950400、绝对块 122175232，共 512 个 4096 字节块。保留已有空白检查。Data 以只读基础和临时 COW 运行，若引导则诊断记录仍使用专用保留区。
- 完整日志复核用 `check_graphics_trace26.py <测试包目录> <cdc.raw>`。会话结束、帧连续、事件无丢失与单项阶段达标分别检查。没有实机回执前不能标注通过。

## 功能证据

| 编号 | 本轮实现与离线结果 | 缺少的实机证据 |
|---|---|---|
| G01–G03 | 保留 CPU 准备，新增独立资源分支和返回码。编译检查 18 个 ARC 节点、7 条供电边和 CX/SMMU 的真实引用。驱动只通过现有根服务调度，无需串口回调。 | 189、1D0–1D7、1DE、1DF。须同时看返回标志与结果，不能把初始零当成功 |
| G04–G07 | 已请求受保护映射。编译保留中断、静态资源和时钟校验。 | 需测得资源所有权、实际 GPU 档位、温度、SMMU 与 IRQ 状态，继续接通 GMU/HFI、提交与完成 |
| G08–G11 | 保留 Route 3 组件。基于 K80 ZornMetalProbe193.metal 构建独立 arm64e 探针。Mac M5 上 2 队列、3 块 IOSurface、12 次提交、12288 个像素读回通过。该探针未嵌入 RAM11。 | 本机设备发布、独立客户端绘制、表面一致性、多进程及硬件完成证据 |
| G12 | 保留 CPU 显示与 backboardd 同步合成兼容配置 | 系统客户端 GPU 提交、呈现、重启与异步对照 |
| G13–G16 | 从本机交接、时钟检查、控制器、取数、双 VIG、TE 及 SMMU 流读取状态。使用 Q21 单一缩放比，验证 1116 列、2480 行、源跨度和中线，几何计算不写寄存器。 | 1D8–1DD、1E0、1E1。4864 字节是离线几何试算行距。实际映射必须逐表面取真实行距，禁止沿用 K80 地址或假设 bank 3 |
| G17–G19 | 脚本区分提交、扫描计数和几何预检 | 真实 DPU 映射、QSEED 生效、锁存、三缓冲生命周期、失败回退及实显帧间隔 |

## 复核

工作区根目录通过 .local-build/venv/bin/python 运行以下脚本，脚本位于 references/Z60U-26.6.2/ios26。构建时使用 build_iphone_display26.py 的 --ram-trace --resume-cow --k80-identity --graphics RAM11 并传入全新的 --work 和 --output 目录。不要覆盖发布包。Mac 查看器使用 live10/package_viewer.py 生成，Windows 工具独立构建一次。

- test_graphics26.py 对照本机 FDT，测试不匹配输入、图形参数冲突、SMMU 歧义和 QSEED 数学。后两项以 ASan/UBSan 执行。
- test_graphics_image26.py 重新解包，逐文件校验 FAT 载荷、参数及实际 ADT。与 RAM10 排除熵后仅 4 个属性差异，分别来自 3 条 regulator 父供电引用的规范化和旧拼写移除。固件、系统卷、信任缓存和 COW 驱动不变。
- test_ram_trace26.py 和 live10/test_replay10.py 模拟保留区、损坏与不完整窗口。live10/test_universal.py 用真实镜像与本地 SSH、模拟 Fastboot 和串口验证两轮独立记录、失败、重放拒绝、归档恢复。Windows 硬件未参与。
- build_metal_proof26.py 将 K80 着色器分别编译成 macOS 和 iOS 库。Mac 使用独立离屏进程运行，不能用来证明 Z60U 已启用 GPU。
