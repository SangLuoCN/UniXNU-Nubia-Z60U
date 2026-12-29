# Z60 Ultra NX721J 的 23G90 主机构建

本分支 `nx721j/ios26.6.2-k80` 基于原设备仓库 `679eb42`，使用 [K80 main 87a1a27 的 23G90 指南](https://github.com/kerrinz/UniXNU-zorn/blob/87a1a2733979c9b20c8dbabdcabd13239a2070b4/docs/ios26-from-scratch-guide.md) 和同一提交的构建脚本。原有 `build.py`、`diagnostic.py`、旧交接文档属于历史实验。当前入口为 [host26.py](host26.py)。该入口只在主机生成和核查产物。

## R10 以 K80 的实机结果为对照

NX721J 最近一次实测为 R9B。launchd 接管 PID 1，缓存加载器报告找不到 AMFI，设备自动返回 TWRP。R10 的首个验收点是观察到缓存加载器之后的启动任务，随后各自核验 backboardd 运行、300 秒试运行和自动返回 TWRP。R10 单次镜像已生成并通过主机回读，待实机测试。新包沿用 K80 的缓存开发模式（launchd_unsecure_cache=1），同时在主机继续核对原厂缓存及分离签名；运行时结果仍需实机确认。

成品为 `Z60U-output/NX721J-23G90-R10/boot/boot.img`。核验时使用 `host26.py audit-trial --trial-revision R10`。读取本轮日志时使用 `read_trace26.py --revision R10`。R10 使用 [K80 单内核构建和日志规则](capture10.py)。原厂预链接固件仅在独立的主机实验入口使用。

| K80 实机记录 | 已观察到的结果 |
|---|---|
| `7c03a9bc569d` | 缓存开发模式下越过缓存加载器，拉起 backboardd，随后 watchdogd 退出引发 panic |
| `0d8f8c148a43` | 后续对照保留独立的硬件恢复看门狗，运行满 300 秒，记录在 336.49 秒时自动返回 TWRP |

两轮结果来自 K80 主线 87a1a27 的 `docs/ios26-mainline.md` 第 753–754 行。它们不能证明 NX721J 已达到相同阶段。K80 的开发模式与原厂缓存认证有不同的运行条件。NX721J 的缓存文件和分离签名已通过 K80 主机验证。

### 单列的原厂 AMFI 预链接实验

[主机实验记录](R10-INTEGRATION.md)里的 38 个未匹配目标属于在 NX721J 上接入原厂扩展的工作。K80 上述两次实机对照均没有要求先完成这项匹配。该实验停在主机阶段，保留产物和核验结果供查阅。

## R9B 实机与原厂 AMFI 接入

R9 和 R9B 两次试运行均自动回到 TWRP。R9B 的画面确认已有单服务查询返回空，随后缓存加载器以找不到 AMFI 退出。主机已验证原厂服务的匹配条件、本机段布局和静态信任缓存加载路径，尚无可引导的 R10 镜像。请参阅 [R10 的验证边界和复验入口](R10-23G90.md)。

## R8 实机及 R9 诊断

R8 已通过全部 13 项会话检查，launchd 接管 PID 1 后，缓存加载器报告找不到 AMFI。panic 后设备自行进入 Memory Dump，随后手动进入 TWRP。[R9 的时序改动与读数](R9-23G90.md)列出主机已验证和仍待实测的部分。

## R7 实机及 R8 修复

R7 已暂存 5961 个文件。原版会话检查在 /private/var 返回 EINVAL。参见 [R8 修复范围和读数](R8-23G90.md)。R8 已在重启后确认属主变更保留。

## R6 实机及 R7 复验

R6 实机确认原始应用来源可用，复制成功计数 1062，应用准备返回 EIO。R7 补入只读根卷的 decmpfs 类型 4、9 和 14。见 [R7 复验和现场判读](R7-23G90.md)以及 [R6 采集说明](R6-23G90.md)。

## R4 实机结果和 R5 诊断

R4 在 A3 之后已完成 Data 模板写入。R5 通过三个内核对象的屏幕记录区分系统应用准备、会话目录检查和原生 launchd 激活。参考 [R5 验证与屏幕读数](R5-23G90.md)。R5 尚未上机。

## 第三版更新

R2 的实机录像确认高地址注册已经通过，启动项返回 Not Ready。R3 对照 K80 补入 EFI 随机源、独立单次输入、早期看门狗与失败复位。见 [R3 对照、主机复验及单次使用说明](TRIAL-23G90.md)。当前入口为 host26.py 的 trial 和 audit-trial。本次 R3 镜像已临时引导一次，不再复用。

实机照片确认进入 Darwin 25.6.0，8 个 CPU 均在运行。底部标记从 bA 变为 A3，表明 UFS 根设备 md0 注册成功。用户确认随后自动回到 TWRP。尚无证据确认根卷挂载、PID 1 激活、桌面显示或精确复位时长。

### 独立 Data 的种子标识

首版主机构建曾把 DBRDISK1 文件的 SHA-256 填入头部；R3 中的 NativeRamBlock 实际按 K80 的 SeedDisk.h 计算 4 GiB 稀疏盘标识，因此首版头部虽然 CRC 正确，K80 的 `checkHeader` 返回 3。该问题已修正：头部现在使用存储标识 `dda74ada6ce4d0e94371081f5ca7cc5eda761bd3118d655d729932659a48f304`，主机消费者返回 `checkHeader=0`、`generation=1`。

[data_seed.py](data_seed.py) 现在将种子文件摘要与存储标识分开记录，用 K80 原始编码器复核首块，再由 [check_data_seed26.cpp](check_data_seed26.cpp) 从内嵌种子重新计算标识并只读打开初始化元数据。修正件的 33 块初始化摘要为 `b898465fa0cab274bf42b6b83cd77b9d36e2f3e32a67686d58db704b100395ff`。设备端 R3 单块修正后的回读也返回 `checkHeader=0`，位图保持全零。旧部署目录仍保留；复现时使用 `host26.py data --output <fresh-directory>`，并在 `test` 或 `root` 阶段通过 `--data-dir <fresh-directory>/data` 选择修正件，避免覆盖历史产物。

## 第二版构建时的记录

第一版实机返回 Out of Resources。已按 Z60U 实机内存布局补入高地址内存注册，详见[第二版启动固件及复验说明](HIGH-RAM-23G90.md)。新启动镜像保存在 Z60U-output/NX721J-23G90-R2，沿用已部署根卷和独立 Data。第二版已完成主机验证，尚未上机。

## 首版构建时的结果

NX721J 的 23G90 已生成 32 GiB HFSX 根卷、项目签名清单、读取表、绑定的设备树、内核和 Android v4 `boot.img`。输出目录为工作区中的 `Z60U-output/NX721J-iOS26.6.2`。请先看 `checks/status.json`、`checks/root-audit.json` 和 `boot/verified.json`。本次只在 Mac 上验证，没有连接手机、修改分区或预置恢复。主机结果无法证明 Image4 初始化、真实根卷挂载或进入桌面。

### 与 K80 源码和实机记录的对应关系

- [prepare-zorn-ios26-install.py](https://github.com/kerrinz/UniXNU-zorn/blob/87a1a2733979c9b20c8dbabdcabd13239a2070b4/scripts/prepare-zorn-ios26-install.py#L419-L484) 提供卷布局、PID 1 和 Data 模板逻辑。[mac_root.py](mac_root.py) 以 `OS` 为根，通过原有符号链接将 `SystemOS` 和 `AppOS` 合入 `/private/preboot/Cryptexes/{OS,App}`。原版 launchd 保存在 `/sbin/launchd.ios`。`/sbin/launchd` 与 `/redwood/sbin/init` 使用同一份本地签名的 PID 1，`/redwood/etc/rc` 转交给原版 launchd。
- K80 [首次启动记录](https://github.com/kerrinz/UniXNU-zorn/blob/87a1a2733979c9b20c8dbabdcabd13239a2070b4/docs/evidence/k80-ios26-pid1-first-boot-23g90.json) 证实了那次试验的根卷挂载和 PID 1 激活，其桌面验证字段为 false。[后续 Data 目录修复记录](https://github.com/kerrinz/UniXNU-zorn/blob/87a1a2733979c9b20c8dbabdcabd13239a2070b4/docs/evidence/k80-ios26-resume-launchd-cache-23g90.json) 指出缺少 containers 及其 Data 父目录。本次 [audit26.py](audit26.py) 按实际读取顺序核对全部 12,870 个目标，检查父目录、重名、两份模板资源及原版签名。
- [pid26.py](pid26.py) 处理本机两个差异。以 `/sbin/launchd` 进入时依然必须定位到 `/redwood/etc`。实际模板 1,280,354 字节超过 1 MiB，固定缓冲区扩到 2 MiB，继续要求读到完整 EOF。保留持久 Data 准备失败时停止启动的行为。
- [rootcopy26.py](rootcopy26.py) 逐文件回读三个源卷。OS 顶层 `.file` 为模式 000 的零字节文件，已严格复核并还原。[hfsmeta26.py](hfsmeta26.py) 用开启属主支持的只读源卷校准属主。HFSX 硬链接只在实际 inode 上恢复属主。最初的暂存卷曾出现硬链接链表损坏，在本地工作副本上用 macOS 文件系统工具修复后，重新做了只读文件系统检查、目录比对、三卷完整内容回读，再执行签名。29 个受限目录在开启属主时无法枚举，仅两项使用父目录属主，路径见 `checks/root-audit.json`。内容检查另用只读挂载完成。
- [owner26.py](owner26.py) 使用锁定的 VerifiedRoot 生成器和本地工程专用 RSA-3072 密钥，最低代次为 1。对 32 GiB 根卷逐个计算 64 KiB 组的 SHA-256，生成 16 MiB 读取表。签名清单绑定表、UUID 和代次。OpenSSL 和 K80 使用的 Mbed TLS 验证通过。只导出公钥。此认证覆盖项目根卷，Apple Image4 运行状态需另行验证。
- [build-zorn-ios26-kernel.py](https://github.com/kerrinz/UniXNU-zorn/blob/87a1a2733979c9b20c8dbabdcabd13239a2070b4/scripts/build-zorn-ios26-kernel.py#L1554-L1741) 负责最终链接。重编 162 个板级单元，根卷验证组从 15 个库对象增加到 17 个对象。共 1,497 个文件列表输入和 93 个直接输入。显式保留 `__DATA,__bss` 的 16 KiB 对齐并调整空的 `__PRELINK_TEXT` 顺序，检查内核基址、入口和启动栈地址。原先 10 项缺失的逐项验证见 `checks/status.json` 中的 `resolved_root_inputs`。
- [package26.py](package26.py) 使用 K80 校验器、NX721J 固件内嵌的 UniXNU 和 DarwinBoot26，以及 192 MiB FAT32。保留原始 3,584 条静态模块记录，另列 5 个本机构建组件的签名标识。保留启动缓存签名验证。已用实际加载器的解析代码检查从 boot.img 解包得到的 Mach-O、ADT 与 TrustCache，以及损坏输入。
- 已沿用 NX721J 的 UFS 驱动、存储窗口和写入边界。`native-ufs-probe=2` 是嵌入载荷检查项。内核另有持久 Data 写入配置，受原有边界及恢复条件约束。该候选包要求预置恢复，试运行配置为 300 秒。历史 GPT 快照只用于主机布局验证。手机端当前布局、恢复机制、根卷及 Data 准备、8 GiB 连续内存、PAS、显示及 Goodix SPI 均未做实机确认。请勿单独试引导或刷写。

### 主机复验

以下命令在已有缓存的 Mac 工作区根目录运行。`audit-root` 以只读方式重新挂载镜像，`audit-release` 以单独保存的公钥核对整卷、生成物和从最终包回读的字节。不要将同一交付目录里的公钥当作独立信任来源。

```sh
export PATH="$PWD/.local-build/venv/bin:$PWD/.local-build/mtools-4.0.49:/opt/homebrew/opt/openssl@3/bin:/opt/homebrew/opt/bison/bin:/opt/homebrew/opt/llvm/bin:$PATH"
export HOST_BISON=/opt/homebrew/opt/bison/bin/bison
export CLANG_BIN="$HOME/Library/Android/sdk/ndk/android-ndk-r29/toolchains/llvm/prebuilt/darwin-x86_64/bin/"
entry=references/Z60U-26.6.2/ios26/host26.py
anchor="$PWD/.local-build/nx26/owner-nx721j-23g90/owner-public.bin"
(cd Z60U-output/NX721J-iOS26.6.2 && shasum -a 256 -c SHA256SUMS)
python3 -B "$entry" audit-root
python3 -B "$entry" audit-release --trusted-key "$anchor"
```

复验会刷新检查报告。新构建须使用独立的工作副本。已有锁定的编译环境和三卷时，本次顺序为 `install`、`root`、`audit-root`、`sign-root`、`verify-root`、`board`、`test`、`link`、`package`、`audit-release`。签名阶段要求明确指定本地所有者密钥对和代次，验证阶段要求签名回执和独立可信公钥。发布后只读保管根卷。更改根卷内容会改变身份，须重新生成配套认证材料及启动包。

## 前四轮历史记录

下文保留之前各阶段的依赖、失败记录和固件对照。其中的未完成状态仅对应当时的构建，本轮结果见上文。

#### 第一轮主机验证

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

### 第二轮已落地的改动

- **平台启动**。链接器明确排除了 XNU 自带的同名试验对象，使用 K80 板级第 1302 号对象。该单元曾要求根节点包含 xiaomi,zorn，且 /chosen 中提供 psci-method。原 NX721J 只在 /psci 写了 method。现按 zte,nx721j 与 qcom,sm8650 核对，两个节点的 PSCI 方法须一致。用真实的元数据判断代码复现旧版拒绝和新版通过。看门狗、恢复准备和签名根卷等后续条件没有在手机上执行。
- **显示与存储**。移除旧平台记录工作线程的调度。进入根卷挂接前，检查是否准备好恢复以及固件交接的 1116 × 2480、32 位、4464 字节行距，避免向 K80 专用 DSI 面板发送亮度设置。当前未验证运行时显存、刷新或手机上的看门狗是否可用。
- **触控**。新增 Goodix Berlin-D SPI 读取和事件解码，接入 K80 HID 事件、工作线程和接触计数器接口。主机用带地址及未定义行为检查的测试程序验证 0 到 10 指、拆分读取、抬起、重复编号、坏校验、越界和确认失败。实际 SPI 总线尚未接入。早期资料记录为 SE1，本次固件中包含 9916R 文件名的 overlay 片段指向 SE4。尚不能确定运行时选择。板级电源、时钟、引脚、坐标范围、IRQ 和休眠恢复均未验证。适配器只接收已配置、独占的 FIFO 总线。测试数据不构成手机实测。协议对照 [Linux Berlin 核心](https://github.com/torvalds/linux/blob/master/drivers/input/touchscreen/goodix_berlin_core.c) 和 [SPI 接口](https://github.com/torvalds/linux/blob/master/drivers/input/touchscreen/goodix_berlin_spi.c)。
- **无线**。按 [Ath12k 的 WCN7850 监管数据查找规则](https://lists.ubuntu.com/archives/kernel-team/2025-February/157032.html)，校验整包和 24,310 字节的 bus=pci 记录。K80 的 stage_wifi 构建了 128 个对象，包含其原版未启用的无线诊断标记。无线硬件型号、校准和射频功能尚未验证。
- **根卷**。HFS 和根设备驱动使用真实消费代码，绑定前的卷标识、摘要和认证数据仅有外部声明，真实链接缺少它们会失败。已有 VerifiedRoot 组件的 9 组主机回归测试通过，未认证任何 23G90 实际根卷。

### 第三轮核查根卷认证链

本轮只验证本机工程自建 HFSX 卷的 VerifiedRoot 接口，未改变 Apple Image4 签名、原始信任缓存或卷认证要求。实验在独立临时目录内完成，测试材料与凭据在结束时移除。没有使用其他版本的根卷。

1. 对照 [K80 的主机构建脚本](https://github.com/kerrinz/UniXNU-zorn/blob/87a1a2733979c9b20c8dbabdcabd13239a2070b4/scripts/build-zorn-ios26-kernel.py#L1149-L1204) 和 [VerifiedRoot 的成套生成器](https://github.com/UniXNU/VerifiedRoot/blob/974f043d0c71ba2e60331483a41c6c6d35274ee3/tools/manifest.py)。对同一份 16 MiB 非启动测试数据的 64 KiB 分组读取表，开发脚本生成的 544 字节清单及 398 字节公钥材料被原始 C 消费者拒绝。成套生成器输出的清单为 608 字节，公钥为 395 字节，实际通过验证。清单大小随读取表大小而变。这是主机接口差异，不能据此认定 K80 曾使用该开发路径成功开机，也不能将其归因为此前 iOS 27 的 Image4 panic。
2. 新增本地卷签名入口，使用项目所有者本地密钥对和明确的版本代数，仅接受完成主机复挂载、PID 1 和卷摘要核验的真实 23G90 根卷。认证时要求独立可信公钥。没有生成正式密钥或替用户设置信任来源。不要把私钥提供给聊天或提交到仓库。
3. 主机同时运行 OpenSSL 版 VerifiedRoot 及 K80 原版 Mbed TLS 消费者。截断清单、过低代数、错误 UUID、错误表长度、改变表内容和错误公钥都被拒绝。在隔离目录中成功编译 17 个测试对象并回读了清单、公钥及读取表，结果仅用于接口验证。正式版的 10 个根卷关联符号仍需绑定实际卷。
4. 真实生成的板级 C++ 头文件现以 K80 的解析器可读取的形式声明 ImageSha256。测试额外检查设备树与最终头文件一致，并编译执行 HFSX 主头、卷标、窗口边界正反例。正式链接保留四个已签名组件的身份记录，并检查内核架构、未定义符号和加载器元数据。未生成内核时不会发布 linked 目录。

### 第四轮使用 NX721J 固件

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

### 当时的设备固件构建命令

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

K80 衍生源码许可见 [LICENSE.k80](LICENSE.k80)。主机产物只保存在本地。
