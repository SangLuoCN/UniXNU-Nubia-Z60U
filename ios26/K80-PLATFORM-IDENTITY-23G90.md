# K80 与 Z60U 的 iOS 26.6.2 平台身份核对

K80 的 iOS 26 专用配置选择 iPhone 17 Pro 系统镜像。产品标识是 `iPhone18,1`，板型是 `V53AP`。Z60U RAM1 使用同一系列的系统卷和根节点产品标识。两者有板型声明差异，尤其是根节点兼容列表的第一项。没有发现 RAM1 混入 iPhone 18 Pro 系统卷的证据。

[平台身份及启动参数逐项表](../../../.local-build/nx26/k80-identity-23g90/平台身份逐项对比.md) · [全设备树 2743 行对照](../../../.local-build/nx26/k80-identity-23g90/ADT-全部字段对照.tsv) · [实际镜像回读数据](../../../.local-build/nx26/k80-identity-23g90/metadata.json) · [固件组件重算摘要](../../../.local-build/nx26/k80-identity-23g90/firmware.json)

## 核对依据

K80 取本地 UniXNU-zorn 主分支 `87a1a2733979c9b20c8dbabdcabd13239a2070b4`。按 [README 的 iOS 26 路线](../../UniXNU-zorn/README.md#L52)和[打包脚本](../../UniXNU-zorn/scripts/package-zorn-ios26-boot.py#L337)，实际运行 [ADT 生成器](../../UniXNU-zorn/scripts/build-zorn-ios26-adt.py#L193)并解析默认结果。没有将根目录 board.toml 的历史 iPadOS 配置、iOS 27 的 houji 模板或单独试验当作这份输出。K80 列没有声称是 r36 设备的实时回读。

Z60U 取 [RAM1 已引导镜像的回执](../../../.local-build/nx26/r10-migration1/iphone-display1/device-ramlog1.NkLbcL/summary.json)。同时对 layout3、buddy1、UniXNU1 和早期 iPhone18Pro1 的 boot.img 核对整包、FAT、内核、信任缓存、ADT 摘要及实际启动菜单。动态随机量不输出。只比较启动包内的配置，运行时回填字段与 MobileGestalt 最终答案另计。

## 核心对照

| 配置项 | K80 专用默认配置 | Z60U RAM1 实际镜像 |
|---|---|---|
| 物理主板 | Redmi K80，xiaomi,zorn，SM8650 | nubia Z60 Ultra，zte,nx721j，SM8650 |
| 用户空间 | iOS 26.6.2，23G90 | iOS 26.6.2，23G90 |
| IPSW 产品与板型 | iPhone18,1，V53AP | iPhone18,1，V53AP |
| 根 model、target-type | iPhone18,1、V53 | iPhone18,1、V53 |
| 根 target-sub-type | 未设置 | 未设置 |
| 根 compatible 顺序 | V53AP → iPhone18,1 → AppleARM → xiaomi,zorn → qcom,sm8650 | zte,nx721j → qcom,pineapple → qcom,sm8650 |
| /product/model | 未设置 | zte,nx721j |
| /product/product-name | 未设置 | Nubia Z60 Ultra |
| /product/unique-model、sub-product-type、fdr-product-type | 均未设置 | 均未设置 |
| 架构、内核页 | arm64e、16 KiB | arm64e、16 KiB |
| /product/app-macho-architecture | 未设置 | 未设置 |
| 设备类别、倍率、素材子类型、色域 | phone、3、2622、sRGB | phone、3、2622、sRGB |
| 逻辑画布 | 1125×2436，375×812 pt，458 DPI | 1206×2622，402×874 pt，460 DPI |
| 物理面板及行字节 | 1440×3200，5760 | 1116×2480，4464 |
| 启动内存窗口 | 8 GiB | 8 GiB |
| /defaults/vmm-present | 未设置 | 未设置 |
| /defaults/sleep-disabled | 未设置 | 1 |
| Data | 默认启用持久化 | RAM1 独立内存 Data，持久化启动事件单独保存 |

## 三个容易混淆的地方

1. [V53 原厂设备树组件](../../../.local-build/nx26/ipsw-volumes/DeviceTree.v53ap.im4p)解压后，根 target-sub-type 与产品 unique-model 都为 V53AP，sub-product-type 与 fdr-product-type 都为 iPhone18,1，product-name 及 product-description 都为 iPhone 17 Pro。K80 [硬件规格](../../UniXNU-zorn/profiles/os/ios-26.6.2-23G90/k80-hw-adt-spec.json#L12)只选择了其中一部分，不能从原厂值反填 K80 未写出的键。原厂设备规格可对照 [Apple](https://support.apple.com/en-ie/125090)，产品号可对照 [IPSW Downloads](https://ipsw.me/iPhone18%2C1/info/)。
2. [内核 sysctl](../../../.local-build/nx26/kernel/xnu-src/bsd/kern/kern_mib.c#L526)通过不同入口获取产品和板型。[平台专家](../../../.local-build/nx26/kernel/xnu-src/iokit/Kernel/IOPlatformExpert.cpp#L1790)的 getModelName 读兼容列表首串，getMachineName 读根 model。按这条 ARM 路径推导，产品名都为 iPhone18,1，板型名分别是 V53AP 和 zte,nx721j。这是源码推断，未在 RAM1 上直接读到 sysctl。Z60U 的 [板型检查](tree26.py#L176)及 GPU 准备入口还核对整串 NativeCompatible，单改设备树会与内核预期冲突。
3. [当前默认 K80 规格](../../UniXNU-zorn/profiles/os/ios-26.6.2-23G90/k80-hw-adt-spec.json#L105)直接包含四个生产与安全状态属性。上轮仅追到独立试验，遗漏了它们也已进入主线默认规格。RAM1 未声明四项。两边均未声明 vmm-present。静态字段差异本身不能证明实际激活状态或白苹果原因。

## 显示与固件

K80 的 [逻辑缓冲尺寸](../../UniXNU-zorn/patches/ios26-from-scratch/k80-xnu-overlay/EXTERNAL_HEADERS/zorn26/ZornLogicalScanout480.h#L8)、[物理输出](../../UniXNU-zorn/native/ios26/board/include/ZornScanoutHandoff345.h#L13)与[实机记录](../../UniXNU-zorn/docs/evidence/k80-gpu-v277-manual-acceptance-observed-2026-11-17.json#L786)须与素材子类型 2622 分开理解。[K80 固定依赖的默认画布和点数](../../UniXNU-Nubia-Z60U/out/nx721j-23g90/sources/hakios-arm64e-dada/base/xnu/files/iokit/Kernel/MiniIOMobileFramebuffer.cpp#L102)与当前源码基线一致。Z60U 的[实际编译配置](../../../.local-build/nx26/r10-migration1/iphone-display1/NX721J-23G90-R10-UniXNU-ramlog1/checks/iphone-display.json)保留高度铺满、宽度居中裁切。

原始 IPSW 已不在当时的下载位置。本轮核对了[旧整包校验记录](../../../Z60U-output/NX721J-iOS26.6.2/checks/ipsw-lock.json)，并重新计算本地六项提取产物的摘要。OS 和 SystemOS 分别为 LuckG23G90.V53OS 和 LuckG23G90.V53SystemCryptex，摘要匹配 [K80 所保留的卷记录](../../UniXNU-zorn/docs/evidence/local-space-cleanup-2026-11-15.json)。AppOS、原厂内核、设备树、信任缓存对照本地锁定记录。移植环境使用重编的 XNU 和生成的 ADT，不能把 IPSW 中的原厂 kernelcache 或设备树当成移植包实际加载的版本。

## 对白苹果的解释力

layout3、buddy1、UniXNU1 与 RAM1 四份镜像绑定同一根卷，除每轮随机种子和 PAC 熵外，其设备树键值差异为零。旧 iPhone18Pro1 的 model 才是 iPhone19,2。layout3 与 buddy1 已经能显示设置助手，UniXNU1 与 RAM1 的主要变化包括新 Data 及应用暂存路径。因此平台身份不一致值得单独做对照，但现有证据不能把新出现的白苹果归因于更换机型。本轮只做身份审核，未更改测试镜像或手机。
