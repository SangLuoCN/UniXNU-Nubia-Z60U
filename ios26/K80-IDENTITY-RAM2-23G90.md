# NX721J RAM2 · K80 平台身份对照镜像

目标为 iOS 26.6.2（23G90）。从 [K80 固定硬件规格](../../UniXNU-zorn/profiles/os/ios-26.6.2-23G90/k80-hw-adt-spec.json)和[默认生成器](../../UniXNU-zorn/scripts/build-zorn-ios26-adt.py)读取平台身份。保持 RAM1 的内存 Data、实际硬件与画面变换，用于单独检查平台身份对启动交接的影响。

[测试镜像](../../../.local-build/nx26/r10-migration1/iphone-display1/NX721J-23G90-R10-K80Identity-RAM2-1/boot/boot.img) 为 34,447,360 字节，SHA-256 为 `7f4b7731c74890b76adaeb0986829999b8b92d1c7924e860fb1cfcbe7a619d20`。未引导，未操作手机。

## 与 RAM1 的实际差异

| 配置 | RAM1 | RAM2 |
|---|---|---|
| 根 compatible | zte,nx721j → qcom,pineapple → qcom,sm8650 | V53AP → iPhone18,1 → AppleARM → zte,nx721j → qcom,pineapple → qcom,sm8650 |
| /product/model | zte,nx721j | 随 K80 省略 |
| /product/product-name | Nubia Z60 Ultra | 随 K80 省略 |
| /chosen/osenvironment | main | 随 K80 省略 |
| /chosen/certificate-production-status | 无 | 0 |
| /chosen/effective-production-status-ap | 无 | 0 |
| /chosen/certificate-security-mode | 无 | 1 |
| /chosen/effective-security-mode-sep | 无 | 1 |

最终解包仅这 8 项有静态差异。每轮独立产生的随机种子与 PAC 熵不公开。四项状态为参考板设备树中的平台声明，未修改物理熔丝，也不代表激活成功。根节点 model 仍为 iPhone18,1，target-type 为 V53，系统卷为 V53AP 对应版本。K80 默认生成树省略 target-sub-type、unique-model、sub-product-type、fdr-product-type 与 vmm-present，本版亦未额外添加。

## 硬件和校验边界

- [平台生成与检查](k80_identity26.py)保留 nx721j,hardware-model 以及 NX721J、pineapple、SM8650 三个实际兼容标识。K80 的 xiaomi,zorn、FT3683、基带、WLAN、音频、扫描输出保留区和物理地址未移入。保留本机 Goodix 9916R、UFS、GIC、SMMU、GPU 与网络配置。
- 保留 NX721J 的 amfi-only-platform-code、crypto-hash-method、固件熵输入及 sleep-disabled。它们沿用原有的代码签名、哈希、启动交接和电源策略。未改系统服务与激活记录。
- 仅在本次编译目录生成 ZornRootWindow26.h。根卷与 GPU 准备两处继续精确匹配整个 compatible 字节串。根卷摘要、窗口及受信组件保持原值。未改公共基线头文件。
- 逻辑画布 1206×2622，402×874 pt，3×，460 DPI。物理面板 1116×2480，行字节 4464。按 1240/1311 统一缩放，左右各裁约 12.34 个物理像素，触控仍使用对应逆变换。

## 回收与验证

[镜像对照回执](../../../.local-build/nx26/r10-migration1/iphone-display1/NX721J-23G90-R10-K80Identity-RAM2-1/checks/identity-readback.json)核对 RAM1 和 RAM2 最终镜像内的全部 246 个设备树节点，并检查原始硬件子树、实际内核常量、启动参数、UEFI、根卷、信任缓存与种子。15 个不一致输入均被拒绝。1590 个对象完整链接，未定义符号为零，8 GiB 加载模拟与独立解包均通过。已测试日志写入模拟、异常拒绝、屏幕分区、采集回放及旧 RAM1 实测记录的兼容解码。

[RAM2 日志配置](../../../.local-build/nx26/r10-migration1/iphone-display1/NX721J-23G90-R10-K80Identity-RAM2-1/checks/ram-trace.json)的试验编号是 `42f1ddd8a1564a7dc69071b31cb03fae`。实际启动时，内核会尝试将最多 2 MiB 的诊断记录写入 unixnu 预留区。使用 RAM1 后面的独立窗口，分区相对 4 KiB 块 14945792–14946303，绝对块 122170624–122171135。当前空白状态未实机核对，沿用主备 GPT、整段空白、逐页写前检查及写后读回。任何非空页都将阻止使用该窗口。RAM1 既有日志不复用。

诊断码沿用[RAM1 对照表](RAM1-STARTUP-23G90.md)。屏幕左侧 F1 代表首笔日志写入并回读成功。独立内存卷的常规统一日志仍随重启消失。采集器按镜像回执选择 RAM2，并保留前七个窗口。解码使用 read_trace26.py 的 RAM2 模式与本轮镜像回执。对照指标为是否超过原来的 3 次换帧与呈现、是否撤掉白苹果、是否启动 Setup，以及能否进入可交互桌面。仅有主机校验不足以判定上述结果。
