# NX721J · 23G90 R3 启动链核验

## 首次上机结果

R3 已临时引导一次。实机运行至 A3，随后自动返回 TWRP。首版 Data 头部标识不匹配的问题已按 [Data 回读与原版消费端复验](HOST-23G90.md#独立-data-的种子标识) 修正，设备回读和 K80 消费端均返回 `checkHeader=0`。尚未确认根卷挂载或用户态运行。

## 上机前的主机结果

R2 实机最后显示 `Not Ready`。录像确认高地址内存注册与载荷发布成功，没有拍到加载器失败阶段。缺少可用随机源能在原始 DarwinBoot26 代码中复现相同状态。R3 为这一情况补齐随机源和失败显示。下述结果只涵盖源码、构建产物和主机仿真。尚未确认 R2 的唯一失败原因。

## 逐项对照

对照版本为 [UniXNU-zorn 87a1a27](https://github.com/kerrinz/UniXNU-zorn/tree/87a1a2733979c9b20c8dbabdcabd13239a2070b4) 及 [uefi-zorn 34a8766](https://github.com/kerrinz/uefi-zorn/tree/34a876667c8a895c2048f4dd93ef423dc65804e2)。对照的是可复核的公开代码和实机记录。历史成功引导所用的全部私有二进制没有随仓库提供。

| 环节 | K80 的实际路径 | Z60U R3 |
| --- | --- | --- |
| UEFI 构建 | [构建脚本](https://github.com/kerrinz/UniXNU-zorn/blob/87a1a2733979c9b20c8dbabdcabd13239a2070b4/scripts/build-zorn-ios26-uefi.py#L369-L454) 从 zorn.dsc 和 zorn.fdf 的暂存副本移除内嵌 DarwinBoot，再从 FAT 加载它 | 保留原有 Z60U 内嵌式固件。核对 UniXNU、DarwinBoot、磁盘驱动、RngDxe 和复位驱动各出现一次，禁止再注入第二份加载器 |
| 随机数服务 | [K80 DXE 清单](https://github.com/kerrinz/uefi-zorn/blob/34a876667c8a895c2048f4dd93ef423dc65804e2/Platforms/Xiaomi/zornPkg/Include/DXE.inc#L111) 和 [启动顺序](https://github.com/kerrinz/uefi-zorn/blob/34a876667c8a895c2048f4dd93ef423dc65804e2/Platforms/Xiaomi/zornPkg/Include/APRIORI.inc#L104) 引用 giulia 厂商驱动。二进制目录来自 Mu-Silicium 的 Device-Binaries 子模块 | 在精简固件中编译 EDK II 的 ARM RngDxe，只为该驱动绑定 BaseRngLib 与 ArmTrngLib，令其在 BDS 前尝试注册。走标准 [EFI_RNG_PROTOCOL](https://uefi.org/specs/UEFI/2.10/37_Secure_Technologies.html) 接口。没有可用后端时不发布虚假成功 |
| PAC 与启动随机输入 | [设备树生成器](https://github.com/kerrinz/UniXNU-zorn/blob/87a1a2733979c9b20c8dbabdcabd13239a2070b4/scripts/build-zorn-ios26-adt.py#L224-L249) 刷新 256 字节系统种子。[加载器](https://github.com/kerrinz/UniXNU-zorn/blob/87a1a2733979c9b20c8dbabdcabd13239a2070b4/patches/ios26-from-scratch/uefi/darwinboot26/DarwinBootPkg/Driver/DarwinPacEntropy.h) 另支持单次主机输入。不能从公开脚本推断历史镜像用了该选项 | [本机原有生成器](../scripts/make-nx721j-adt.py) 在单次模式下独立调用系统随机源。保留硬件优先、长度检查、消费后擦除、硬件写回核对、签名和重定位检查。日志只含状态 |
| 复位与错误显示 | [打包器](https://github.com/kerrinz/UniXNU-zorn/blob/87a1a2733979c9b20c8dbabdcabd13239a2070b4/scripts/package-zorn-ios26-boot.py#L352-L373) 设置自动选择和失败复位。K80 默认返回倒计时 1 秒 | 调用上游管理器补丁函数，原样使用 ReturnPolicy.h。失败信息保留 8 秒，启动项返回后再倒计时 8 秒，发起一次冷复位。成功准备好 PAC 及次级 CPU 跳板后显示约 1.5 秒。PSCI 复位库用符合 Mu 类别的构建实例，保留上游实现 |
| 早期看门狗 | [ZornBootMemoryDxe](https://github.com/kerrinz/uefi-zorn/blob/34a876667c8a895c2048f4dd93ef423dc65804e2/Platforms/Xiaomi/zornPkg/Drivers/ZornBootMemoryDxe/ZornBootMemoryDxe.c#L45-L105) 处理模式 1 | 主备 FAT 引导扇区都校验模式 1，嵌入式 DXE 在载荷校验通过后执行上游逻辑，60 秒预警、65 秒复位。进入 XNU 后仍使用原有的内核看门狗及 300 秒期限。这些时间从不同阶段开始计算 |
| 内存与设备树 | 按本机内存布局发布连续区间，根卷身份与内核固定值匹配 | 沿用 R2 的 8 GiB 请求、8 个 CPU、PSCI、GIC 和 IOMMU 描述。按已采集的实机树补入 DDR 类型和五个 UFS 寄存器名称，核对每个地址与长度。显示比例取自本版内核默认值和参考配置，设备类型为手机 |
| 认证与存储 | 使用已签名的独立 HFSX 根卷、持久 Data 和记名引导策略 | 最终镜像内的 kernel.macho 和 TrustCache 与 R2 逐字节一致。启动参数按 K80 参考启用 launchd_unsecure_cache=1，主机仍核对原厂缓存及分离签名；没有关闭 AMFI 或 PAC |

从用户的原厂包 uefi.img 解出 NX721J 的 RngDxe，模块引用厂商环境服务。隔离入口仿真在未模拟的安全监控调用处停止，没有得到它在精简环境下能独立注册协议的证据。R3 使用开源标准提供端，其实机可用性仍待验证。没有将其他设备的固件或不可验证的硬件状态写入本机设备树。

完整节点差异保存在检查目录的 k80-compare.json。保留 Z60U 的显示缓冲区和硬件身份。未照搬 K80 的 FT3683 供电、基带启动、GPU 时钟、电源域、屏幕保留地址和开发用的安全开关。Goodix SPI、图形加速、Wi-Fi、音频、基带以及实际桌面均没有通过本轮硬件验证。

## 仅在构建主机使用

本次使用本机已准备的依赖和恢复环境内存采样。在原工作区根目录配置工具链后运行。下列复验只读镜像，不引导或访问手机。

~~~sh
export PATH="$PWD/.local-build/venv/bin:$PWD/.local-build/mtools-4.0.49:/opt/homebrew/opt/llvm/bin:$PATH"
export CLANG_BIN="$HOME/Library/Android/sdk/ndk/android-ndk-r29/toolchains/llvm/prebuilt/darwin-x86_64/bin/"
entry=references/Z60U-26.6.2/ios26/host26.py
python3 -B "$entry" audit-trial
(cd Z60U-output/NX721J-23G90-R3 && shasum -a 256 -c SHA256SUMS)
~~~

需要重新生成时，用 `host26.py trial` 加全新的 `--firmware-work` 与 `--output` 目录。它会完整构建固件和试用包，刷新随机数据，复验镜像。已存在的输出目录会被拒绝。不要用旧版的通用打包入口制作 R3，也不要重用已执行或结果不明的镜像。

## 使用边界

boot.img 是当前设备专用的一次性文件，包含本次试运行的私有随机输入。不得分发、上传到公共仓库或跨轮复用。中间原始 FAT 和设备树只在私有临时目录中生成。主机通过本地 V3 解析器检查文件。配对的 Windows V3 桥接按完整 SHA-256 限定一次尝试；镜像离开这个流程后自身无法防止重复使用。

上机前应确认当前设备、恢复预置及电源状态。上次 TWRP 回执并不证明下一次会自动返回。未预置时，即使看门狗使设备复位，也无法保证返回目标是 Recovery。请通过临时引导测试，勿刷入 Android 分区。

若画面出现 `NX R3: 8192 MiB PAC OK`，说明本次内存分配、PAC 准备和次级跳板阶段已返回成功。若出现失败页，拍下完整阶段名称、EFI 状态、own、RNG、RNDR、PAC source 和倒计时。红色方块 10–15 的含义沿用 R2，第 16 阶段表示看门狗标记或启动条件异常。
