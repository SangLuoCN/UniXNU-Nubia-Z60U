# Z60 Ultra NX721J 的 23G90 主机构建

本分支 `nx721j/ios26.6.2-k80` 基于原设备仓库 `679eb42`，使用 [K80 main 87a1a27 的 23G90 指南](https://github.com/kerrinz/UniXNU-zorn/blob/87a1a2733979c9b20c8dbabdcabd13239a2070b4/docs/ios26-from-scratch-guide.md) 和同一提交的构建脚本。原有 `build.py`、`diagnostic.py`、旧交接文档属于历史实验。当前入口为 [host26.py](host26.py)。本分支仅做主机构建，没有连接手机。

**当前不具备实机测试条件。** 未生成完整的启动镜像、已链接的 NX721J 内核、已绑定的设备树、HFSX 根卷或配套的根卷认证文件。旧版 24A446 不能替代本版的根卷。请勿将任何单件写入分区。

## 主机已验证的范围

| 部分 | 结果 |
| --- | --- |
| 输入 | iPhone18,1 的 26.6.2 23G90，全包及六项 SHA-256、恢复身份、原版静态模块校验通过。OS、SystemOS 仍为 AEA 归档。AppOS 能被 macOS 识别。 |
| UEFI | NX721J 固件基线 b01dd4f，UniXNU 39364ec，K80 的 DarwinBoot26 包。重新构建 3 MiB FD，从解压后的固件卷逐字节核对三个 EFI。 |
| PID 1 与 Data | K80 持久化 PID 1 已完成 arm64e 编译、签名和未定义符号检查。4 GiB 稀疏种子、主副 HFSX 头和 33 块 SHNGDATA 初始化区通过校验。种子不含系统。 |
| XNU | XNU 12377.121.6 和 HFS 715 经 K80 补丁和覆盖层编译。按已有 CONFIG_PROTECT 条件处理 HFS 可选头声明，未更改配置。六个子系统合计 1,230 个对象。此处仍是 ZORN 参考配置。 |
| 设备树 | 使用本机 GICv3、UFS、PHY、Apps SMMU 和 SID 0x60。由 DarwinBoot26 的实际解析器核对 27 节点硬件树和原版 TrustCache。8 CPU 与请求分配的 8 GiB 连续窗口尚未上机验证。 |
| 身份交接 | K80 的 ZornRootPlatform26::stage 对 compatible、根卷 SHA-256 和窗口执行精确比较。生成端和消费端统一使用 NX721J 字节串。正反例仅在临时目录构造，真实构建只接受根卷和回读清单一致的输入。根卷 SHA-256 和 Image4 启动清单摘要是不同字段。 |
| 介质 | 按本机历史主副 GPT 解析 32 个分区表项，校验 CRC、互指、边界、分区唯一性及 64 GiB unixnu 布局。无实际根卷时不输出 K80 默认摘要和 UUID。 |
| 写入风险 | K80 的可选日志块相对位置 2,291,712 落在原有 24A446 镜像内。新 UFS 编译单元对出站写入额外要求通过原持久 Data 命令检查，拒绝该日志、misc 和旧 Data 写入。主机测试只处理内存中的命令和历史快照。没有启用手机写入。 |
| 其他编译 | 16 个存储对象、15 个验证库对象、18 个音频及关联对象、20 个视频对象、128 个无线相关对象。Mesa IR3 488 步完成，NativeMetal 使用 nightly-2026-11-03 构建，插件签名复验通过。 |
| 链接 | 对照 167 个参考单元，排除 4 个 FT3683 专用单元和 1 个红米日志启动单元，选入的 162 个板级单元全部通过。1,588 个输入参与链接，仍有 10 个根卷关联符号未解析。六个嵌入数据对象按内核 ABI 重新汇编，逐字节核对除 CPU 子类型外的内容，原来的 ABI 警告全部消失。 |

## 第二轮已落地的改动

- **平台启动**。链接器明确排除了 XNU 自带的同名试验对象，使用 K80 板级第 1302 号对象。该单元曾要求根节点包含 xiaomi,zorn，且 /chosen 中提供 psci-method。原 NX721J 只在 /psci 写了 method。现按 zte,nx721j 与 qcom,sm8650 核对，两个节点的 PSCI 方法须一致。用真实的元数据判断代码复现旧版拒绝和新版通过。看门狗、恢复准备和签名根卷等后续条件没有在手机上执行。
- **显示与存储**。移除旧平台记录工作线程的调度。进入根卷挂接前，检查是否准备好恢复以及固件交接的 1116 × 2480、32 位、4464 字节行距，避免向 K80 专用 DSI 面板发送亮度设置。当前未验证运行时显存、刷新或手机上的看门狗是否可用。
- **触控**。新增 Goodix Berlin-D SPI 读取和事件解码，接入 K80 HID 事件、工作线程和接触计数器接口。主机用带地址及未定义行为检查的测试程序验证 0 到 10 指、拆分读取、抬起、重复编号、坏校验、越界和确认失败。实际 SPI 总线尚未接入。早期资料记录为 SE1，本次固件中包含 9916R 文件名的 overlay 片段指向 SE4。尚不能确定运行时选择。板级电源、时钟、引脚、坐标范围、IRQ 和休眠恢复均未验证。适配器只接收已配置、独占的 FIFO 总线。测试数据不构成手机实测。协议对照 [Linux Berlin 核心](https://github.com/torvalds/linux/blob/master/drivers/input/touchscreen/goodix_berlin_core.c) 和 [SPI 接口](https://github.com/torvalds/linux/blob/master/drivers/input/touchscreen/goodix_berlin_spi.c)。
- **无线**。按 [Ath12k 的 WCN7850 监管数据查找规则](https://lists.ubuntu.com/archives/kernel-team/2025-February/157032.html)，校验整包和 24,310 字节的 bus=pci 记录。K80 的 stage_wifi 构建了 128 个对象，包含其原版未启用的无线诊断标记。无线硬件型号、校准和射频功能尚未验证。
- **根卷**。HFS 和根设备驱动使用真实消费代码，绑定前的卷标识、摘要和认证数据仅有外部声明，真实链接缺少它们会失败。已有 VerifiedRoot 组件的 9 组主机回归测试通过，未认证任何 23G90 实际根卷。

## 第三轮核查根卷认证链

本轮只验证本机工程自建 HFSX 卷的 VerifiedRoot 接口，未改变 Apple Image4 签名、原始信任缓存或卷认证要求。实验在独立临时目录内完成，测试材料与凭据在结束时移除。没有使用其他版本的根卷。

1. 对照 [K80 的主机构建脚本](https://github.com/kerrinz/UniXNU-zorn/blob/87a1a2733979c9b20c8dbabdcabd13239a2070b4/scripts/build-zorn-ios26-kernel.py#L1149-L1204) 和 [VerifiedRoot 的成套生成器](https://github.com/UniXNU/VerifiedRoot/blob/974f043d0c71ba2e60331483a41c6c6d35274ee3/tools/manifest.py)。对同一份 16 MiB 非启动测试数据的 64 KiB 分组读取表，开发脚本生成的 544 字节清单及 398 字节公钥材料被原始 C 消费者拒绝。成套生成器输出的清单为 608 字节，公钥为 395 字节，实际通过验证。清单大小随读取表大小而变。这是主机接口差异，不能据此认定 K80 曾使用该开发路径成功开机，也不能将其归因为此前 iOS 27 的 Image4 panic。
2. 新增本地卷签名入口，使用项目所有者本地密钥对和明确的版本代数，仅接受完成主机复挂载、PID 1 和卷摘要核验的真实 23G90 根卷。认证时要求独立可信公钥。没有生成正式密钥或替用户设置信任来源。不要把私钥提供给聊天或提交到仓库。
3. 主机同时运行 OpenSSL 版 VerifiedRoot 及 K80 原版 Mbed TLS 消费者。截断清单、过低代数、错误 UUID、错误表长度、改变表内容和错误公钥都被拒绝。在隔离目录中成功编译 17 个测试对象并回读了清单、公钥及读取表，结果仅用于接口验证。正式版的 10 个根卷关联符号仍需绑定实际卷。
4. 真实生成的板级 C++ 头文件现以 K80 的解析器可读取的形式声明 ImageSha256。测试额外检查设备树与最终头文件一致，并编译执行 HFSX 主头、卷标、窗口边界正反例。正式链接保留四个已签名组件的身份记录，并检查内核架构、未定义符号和加载器元数据。未生成内核时不会发布 linked 目录。

## 第四轮使用 NX721J 固件

本轮新增 [线刷包提取器](oem26.py)、[固件输入清单](nx721j-firmware.json)、[设备树硬件检查](media_dt26.py) 和 [设备固件构建适配](target_assets26.py)。二进制文件只保存在本地工作区。对照依据为 K80 的 [GPU 指纹](https://github.com/kerrinz/UniXNU-zorn/blob/87a1a2733979c9b20c8dbabdcabd13239a2070b4/native/gpu-owned/firmware-pins.json)、[GPU 取证记录](https://github.com/kerrinz/UniXNU-zorn/blob/87a1a2733979c9b20c8dbabdcabd13239a2070b4/docs/evidence/gpu-stock-provenance-2026-10-30.json) 与 [Iris 编译脚本](https://github.com/kerrinz/UniXNU-zorn/blob/87a1a2733979c9b20c8dbabdcabd13239a2070b4/scripts/build-qcom-iris.py)。K80 参考包为 OS3.0.308.0.WOKCNXM。对照依据是源仓库锁定的字节数、SHA-256 及加载逻辑，没有取得 K80 的全部原始二进制。

| 固件 | NX721J 字节 | K80 字节 | 主机结论 |
| --- | ---: | ---: | --- |
| gmu_gen70900.bin | 78,588 | 78,588 | SHA-256 一致 |
| gen70900_aqe.fw | 33,176 | 33,176 | SHA-256 一致 |
| gen70900_sqe.fw | 85,364 | 85,300 | SHA-256 不同，净载荷多 64 字节，仍在 21 个 4 KiB 页内 |
| gen70900_zap.mbn | 12,088 | 12,088 | 整包和认证元数据不同，1,072 字节代码段的 CRC32 一致 |
| vpu33_4v.mbn | 2,331,336 | 2,339,528 | SHA-256 不同，NX721J 少 8,192 字节，加载跨度同为 8 MiB |

- 三套 LP 元数据的各自主副本均相符。本包 vendor_b 有完整 AVB 尾部，用 9 段重建。用 [AOSP avbtool](https://android.googlesource.com/platform/external/avb/+/refs/tags/android-14.0.0_r1/avbtool.py) 验证包内 vbmeta 签名、vendor_boot 与 dtbo 的摘要，以及 vendor、odm、vendor_dlkm 的哈希树。此项只能证明与包内签名链一致，未独立确认公钥与手机烧录的信任根一致。没有执行救砖包内程序或写入手机。
- 五个主文件都来自 vendor_b 的 /firmware。K80 的 ZAP 和视频固件则在 odm_a。NX721J 的两个 .back 备份与各自主文件的差异都在元数据区，构建只使用已校验的主文件。没有使用未签名版本，未修改签名内容。
- NX721J 独立配置固定了文件长度、SHA-256、命令处理器校验值和 ZAP 元数据校验值。输入锁与 K80 原工程分离。原来的完整性判断、硬件 PAS 调用以及 UFS 和存储写入限制保留。对 7 项固件逐项做损坏测试，全部被拒绝。回读检查了 XNU 中的运行时摘要、板级固件对象、ZAP 元数据和代码段、Iris 内嵌字节。
- 基础 DTB 序号 2 给出 Adreno750v2，芯片号 0x43051401，ZAP 区 0x9b09a000 长 8 KiB，视频区 0x9bb00000 长 8 MiB。新增 GPU、GMU 和 SCM 节点。基础树只声明 qcom,scm，K80 部分消费代码还检查 qcom,scm-v1.1，未放宽版本检查。标准 fdtoverlay 合并基础树 2 与覆盖树 16 返回 FDT_ERR_BADVALUE，以上核对采用分别读取，两者不代表实机最终设备树。
- 固件入口已通过编译和主机结构检查，设备端 PAS 认证、时钟和资源占用、视频解码、GPU 渲染及触控均未实机验证。Iris 的 20 个对象和板级 162 个对象通过不代表系统已经启动。

## 剩余 10 个链接符号

根卷的整卷摘要与 HFS 卷标识缺两项。签名读取清单、公钥、卷 UUID、代数、表及相关尺寸和摘要缺八项。链接器没有再报告 GPU 和 Iris 缺失符号。当前无法生成可用内核或 boot.img。

## 阻断与下一次构建

1. 还需要同一构建的可挂载 `094-95416-090.dmg` 和 `094-97238-092.dmg`。对两份 IPSW 原始归档执行主机格式识别均失败。合成前检查 OS 的 SystemVersion.plist，按 K80 布局组装 32 GiB HFSX，再校验保存的原版 launchd、文件系统、卷 UUID、卷摘要和窗口。认证策略及最终 ADT 必须绑定这一份实际根卷。
2. 早期试用的公开 [linux-firmware 的 SM8650 版本](https://kernel.googlesource.com/pub/scm/linux/kernel/git/iwlwifi/linux-firmware/+/1304566db9cc447ec4192f50e7d4053426b0c295) 中 GMU、AQE 与 K80 匹配。SQE 为 85,364 字节，K80 要求 85,300 字节。ZAP 摘要也不同。Iris 的公开 vpu33_p4_s7.mbn 未通过 vpu33_4v.mbn 校验。无线监管数据库已从原始 WCN7850 board-2.bin 的唯一 PCI 记录读取，未更改监管内容。参考设备上的校验结果不能证明 Z60U 的硬件兼容性。
3. K80 触控是 FT3683，NX721J 为 Goodix Berlin 9916R，屏幕为 BF068_RM692H0，1116 × 2480。板级适配仍需完成触控、显示和服务注册。参考图形对象仅供主机验证。不要启用 K80 的恢复或记录开关。
4. 补齐依赖后要重新编译板级单元和根卷验证策略，完成严格链接、配套信任缓存、ADT 和载荷检查，核对 NX721J 的嵌入容量。当前无完整打包结果，实机能否进入系统尚未验证。

## 复现本次设备固件构建

从工作区根目录运行。下方命令使用当前 Mac 已准备的工具与缓存，提取路径是用户提供的本地文件夹。源文件保持只读。提取脚本拒绝与所锁定包版本不匹配的输入。AVB 检验和 EROFS 解包不需要连接设备。

```sh
lab="$PWD/.local-build/nx26"
ref="$PWD/references/UniXNU-zorn"
code="$PWD/references/Z60U-26.6.2/ios26"
pkg="$HOME/Downloads/努比亚Z60Ultra_9008线刷救砖包_NebulaAIOS2.0.13"
export PATH="$PWD/.local-build/venv/bin:/opt/homebrew/opt/bison/bin:/opt/homebrew/opt/llvm/bin:$PATH"
export HOST_BISON=/opt/homebrew/opt/bison/bin/bison
DYLD_LIBRARY_PATH="/opt/homebrew/opt/lz4/lib:/opt/homebrew/opt/xz/lib" PATH="$lab/oem/erofs/bin:/opt/homebrew/opt/openssl@3/bin:$PATH" python3 -B "$code/oem26.py" "$pkg" "$lab" "$ref"
python3 -B "$code/host26.py" oem-xnu
python3 -B "$code/host26.py" iris
python3 -B "$code/host26.py" board
```

## 在现有 Mac 工作区复验

工作目录包含 `references`、`inputs`、`.local-build` 和 `Z60U-output`。从该目录运行以下命令。依赖保存在本机，独立克隆设备分支不会包含 Apple 输入、历史 GPT、预备的 EDK 工程或本地工具链。

```sh
export PATH="$PWD/.local-build/venv/bin:$PWD/.local-build/mtools-4.0.49:/opt/homebrew/opt/bison/bin:/opt/homebrew/opt/llvm/bin:$PATH"
export HOST_BISON=/opt/homebrew/opt/bison/bin/bison
export CLANG_BIN="$HOME/Library/Android/sdk/ndk/android-ndk-r29/toolchains/llvm/prebuilt/darwin-x86_64/bin/"
entry=references/Z60U-26.6.2/ios26/host26.py
python3 -B "$entry" test
python3 -B "$entry" test-policy
python3 -B "$entry" link-audit
```

`test` 复验已构建的主机组件。`link-audit` 调用原版链接器并保留错误状态，当前预期非零。它在临时目录中链接，不生成发布包。各构建子命令见 `--help`。`firmware`、`common` 要求相应构建目录为空，重建时使用独立的 `--lab` 和 `--output`。在现有缓存上，`audio` 使用与锁定的 UniXNU 相邻的 K80 克隆，`metal` 使用已编译的 Mesa 和本地 nightly，`board` 会保留原始 SQE 检查。只有具备授权的同版本可挂载输入后才使用 `root --volumes 目录`。这一步仅在主机生成根卷和绑定资料。

主机组件通过检查后仍需可挂载输入。停在 `root` 时不会尝试生成测试卷用于启动。`test-policy` 仅在临时目录运行接口回归。正式构建需要使用本机所有者的签名流程或已有签名回执。

有真实根卷后，`verify-root --receipt <签名回执> --trusted-key <独立可信公钥>` 使用已有签名资料检查整卷 64 KiB 分组及原有 VerifiedRoot 验证器，再生成内核用的对应数据。此分支不会为没有真实卷的构建填入临时公钥、空表或借用 K80 根卷摘要。该生产步骤尚未以真实卷执行。通过后必须重编 board 并使用 link 正式链接。link-audit 只做隔离检查，不会保留可发布内核。GPU 原始固件输入目录为实验目录下的 firmware/gpu，Iris 为 firmware/iris/vpu33_4v.mbn，均保留原校验。

K80 衍生源码许可见 [LICENSE.k80](LICENSE.k80)。主机产物只保存在本地。
