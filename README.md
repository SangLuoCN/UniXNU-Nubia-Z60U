# 努比亚 Z60 Ultra（NX721J）

**当前分支请先阅读 [23G90 主机构建状态与复验入口](ios26/HOST-23G90.md)。本分支已完成 32 GiB HFSX、根卷签名、内核与 boot.img 的主机验证。尚未上机。**

以下为历史交接记录。

## iOS 26.6.2（23G90）移植进度

**2026-12-27 · 已停止 GitHub 构建，移交 Mac 本地分析。NX721J（16 GB + 512 GB）尚未进入 iOS。** 前八轮使用旧版引导链，最远到达 `kernel_bootstrap_thread`。第九轮为独立只读探针。23G90 没有实机引导记录。

**请先看 [Mac 接手说明与错误定位](ios26/README.md)。** 使用 `nx721j/23g90-diagnostics` 分支，保留 Mac 原工作区的未提交改动、命令、链接日志和原始内核。先对比已经链接成功的 Mac 工程和本分支的差异，无需从头编译或下载恢复包。此分支的 23G90 工作流已关闭 push 自动触发。

| 证据 | 当前判断 | 下一步 |
| --- | --- | --- |
| Mac 给出的 `kernel.macho`（SHA-256 前缀 `a048de48`） | arm64e、Darwin 25.6.0、`DEVELOPMENT_ARM64_NX721J`、未定义符号 0。K80 DarwinBoot26 解析通过，预检返回 `5 / DPA_CONFIG`，缺少 `__DATA,__pac_config` | 确认原构建的提交与补丁，核对 `houji_pac_config.c` 是否参与编译和最终链接，保留现有验证逻辑 |
| [K80 参考任务 52111269451](https://github.com/SangLuoCN/UniXNU-Nubia-Z60U/actions/runs/52111269451) · `7666572` | 缺 K80 GPU、音频生成头文件。UFS 探针引用的三个内存属性宏未定义 | 已在交接代码中改用 XNU 的 `vm/memory_types.h`，通过独立头文件检查，未重编完整内核 |
| [NX721J 独立任务 52112079747](https://github.com/SangLuoCN/UniXNU-Nubia-Z60U/actions/runs/52112079747) · `78462f0` | `exporthdrs` 在生成 `bsd/sys/_symbol_aliasing.h` 时失败，尚未进入内核链接。两次任务均已构建 PID 1 | 对照 K80 的 `make_symbol_aliasing.sh` 补丁和 `XNU_AVAILABILITY_PL`。完整报错上下文待 Mac 核实 |

两次 Intel 任务均以失败结束，未生成通过校验的内核。停止时没有待取消的任务。**下一项验收是可复现的 NX721J 本地链接和 DarwinBoot26 只读预检通过。** 板级驱动、引导载荷和系统卷仍有独立的验收步骤。

### 一、九轮实机测试记录

前两轮测试内嵌 FAT 菜单。第 3–8 轮沿用 **iPadOS 17.7.11（21H461）/ Darwin 23.6.0**。第 9 轮运行独立 EL1 程序。各轮编号按当次镜像解释，不能跨版本比较数字大小。

| 轮次 | 实机观察 | 能确认的执行位置与限制 |
| --- | --- | --- |
| 01 | 64 MiB 菜单显示 `NX721J FAT OK` | UEFI 能读取内嵌 FAT。倒计时后提示找不到系统，手动恢复。期间主机短暂识别到 9008，原因未确定 |
| 02 | 192 MiB 菜单同样可见 | 扩大 FAT 后退出表现相同。菜单默认执行退出，没有验证自动返回 Android |
| 03 | `Boot NX721J UFS probe` 菜单后出现顶部绿条 | 已通过退出启动服务后的 DarwinEnter 交接。绿条来自引导器，单凭它无法确认 XNU 首条指令或 UFS 探测 |
| 04 | 新增四条色带，最后为紫色 | 主核经过 XNU 入口、栈设置和初始页表构建，到达开启 MMU 前 |
| 05 | 十条色带全部出现 | MMU 开启后可继续取指，已转入高虚拟地址并进入 `_arm_init`，栈帧已建立 |
| 06 | 01、02、04–23 可见 | 03 属于该镜像跳过的分支。首次平台初始化及 CPU0 拓扑解析返回，进入 `_arm_vm_init`，最后可见点在 TTBR0 切换前 |
| 07 | 20 亮，21–24 未亮 | 更换诊断显示映射后跨过 TTBR0 切换，确认 `_pmap_bootstrap` 和 `_arm_vm_init` 已返回。最后可见点位于 `_PE_create_console` 内 panic 区映射返回后、首次读头完成前 |
| 08 | 01–24 可见 | 将旧版 BCM2837 固定 panic 地址改为内核 RAM 区后，首次控制台初始化和屏幕映射返回，进入 `kernel_bootstrap_thread`。未观察到后续 IOKit 匹配或根挂载 |
| 09 | `16K SUPPORTED`、`DEVICE PRESENT`、`NO STORAGE COMMANDS` | [独立探针](ios26/probe09/probe.c)只读取 11 次 UFSHCI 寄存器。CAP、VER、HCS、HCE 两次一致，采样时门铃为空。最后等待手动重启是预期行为。未运行 XNU 或读取磁盘块 |

以上均为临时引导，未刷写、擦除、切槽或分区。第九轮后已确认恢复到 Bootloader。`Booting OKAY` 只记录 Fastboot 接受了启动命令。表中进度结合了屏幕照片或现场反馈和对应镜像的标记位置。未显示下一格可能与分支、清屏或显示映射变化有关，不能直接判定异常指令。

### 二、23G90 已完成的工作及验证范围

| 模块 | 已完成的具体工作 | 还缺什么 |
| --- | --- | --- |
| 版本与源码 | [依赖解析](ios26/sources.py)锁定 K80 [5dcfaf8](https://github.com/kerrinz/UniXNU-zorn/tree/5dcfaf8675d7f7a7b390c3e0f3d5b91f9bf3a8ee)、Apple `xnu-12377.121.6`（`ac9718fb`）、dada、HFS、IOStorageFamily 等。供体为 `iPhone18,1 / v53ap`，ABI 为 arm64e，CPU 页为 16 KiB | [板级配置](ios26/NX721J/board.toml)用于配置预检。[defconfig](ios26/NX721J/configs/nx721j_ios26_defconfig) 中原生 UFS、Adreno 和移动显示仍关闭，不能据此宣称硬件驱动已可用 |
| 内核打点 | [生成器](ios26/mark.py)修改 5 个 XNU 源文件，加入 40 个标记、16 KiB 对齐的 RAM 日志区和 256 KiB 正文，按当前内核结构计算头部大小。已在固定源版本上验证补丁叠加和调用顺序 | Windows 侧仅对独立代码片段做过 arm64e 编译、模拟映射和清屏重绘校验。Mac 样本中已找到打点和 RAM 日志符号，未实测 panic 日志导出 |
| 引导器与 ADT | 在主机单独编译过 DarwinBoot26 的 C 与汇编对象。模拟 UEFI 环境中，解析器接受 CPU0 测试树，拒绝旧树、截断、重复属性等 8 类输入 | 尚未链接并集成 NX721J 版 DarwinBoot26。测试树的 TrustCache 只有预留槽，256 MiB 为诊断申请值，无法据此判断完整系统所需空间 |
| 只读 UFS | [第九轮探针](ios26/probe.py)从干净提交重建后，Mach-O 与实测载荷逐字节一致。已覆盖 14 个模拟场景。[内核侧入口](ios26/nx721j_ufs.h)与探针共用 [survey.h](ios26/survey.h)，已用[模拟寄存器](ios26/test_adapter.c)测试机型、映射、忙碌及设备缺失等情况 | 内核侧代码尚未实机运行。未验证控制器接管、SMMU、DMA、LUN 容量、GPT、块读取或根设备发布 |
| 恢复包 | Windows 已持久保存 `iPhone18,1_26.6.2_23G90_Restore.ipsw`，核对整包 SHA-256、BuildManifest 及[六个组件](ios26/ipsw.json)，并在本地提取 | OS 和 SystemOS 仍为 AEA 容器。Mac 制作根卷需要配套、可挂载的 DMG。Git 未包含恢复包、系统卷或实机日志 |
| Data 与系统卷 | 已在主机重建 [4 GiB HFSX Data 种子](ios26/data_seed.py)，核对 8 个片段、零填充及主备卷头。33 块 SHNGDATA 初始化数据已与 K80 原始编码器核对，并验证损坏的头部会被拒绝 | Data 只在主机上验证。未生成可用的 32 GiB 系统根卷，PID 1 仅验证了构建，未验证其执行、`launchd`、SpringBoard、图形合成或触控 |

**仓库与本地资料的区别。** 上述 Windows 测试包括本地历史镜像、独立仿真和原始照片。此分支提供 23G90 适配源码、Mac 构建入口和第九轮探针源码。Mac 上的 `test` 复核参考源码叠加、打点顺序、内存属性宏和模拟 UFS 行为。它不复现全部 Windows 实验。`probe` 产物为独立 `probe.macho`，缺少固件、FAT 和 Android 镜像头，不能直接用于 Fastboot。

### 三、Mac 端 Codex 接手顺序

#### 1. 对比已有 Mac 内核与本分支

1. 先记录原 Mac 工程的提交、未提交文件、工具链、补丁顺序、链接命令和产物摘要。Windows 收到的内核能证明该文件已链接，无法仅凭版本字符串反推所有构建输入。保留原目录，在另一个工作树里检查这个分支。
2. [Mac 接手说明](ios26/README.md)给出无需重编的检查命令、三次 Actions 记录和日志关键行。独立目标使用 [diagnostic.py](ios26/diagnostic.py) 和 [NX721J.h](ios26/NX721J.h)。先解决头文件导出，再核对六组对象、Mach-O、关键符号和 K80 原始加载器的返回码。每次只分析本轮的输出目录。
3. [build.py](ios26/build.py) 的 `kernel` 和 `all` 仍使用 `DEVELOPMENT_ARM64_ZORN` 参考骨架，涉及 K80 外设依赖。它们未接入完整的 [stage_board](https://github.com/kerrinz/UniXNU-zorn/blob/5dcfaf8675d7f7a7b390c3e0f3d5b91f9bf3a8ee/scripts/build-zorn-ios26-kernel.py#L934) 与 [stage_link](https://github.com/kerrinz/UniXNU-zorn/blob/5dcfaf8675d7f7a7b390c3e0f3d5b91f9bf3a8ee/scripts/build-zorn-ios26-kernel.py#L1554)。独立诊断目标也未包含完整的存储、显示和板级支持。两个目标的 `bootable` 均为 `false`。

#### 2. 让 23G90 在 NX721J 上给出第一组可信标记

- 以[设备基线](docs/努比亚Z60U设备移植基线.md)和 [NX721J ADT 生成器](scripts/make-nx721j-adt.py)为起点。目标配置为 16 GB RAM、512 GB UFS。DDR 分为 2、6、8 GiB 三段。`MEMORY_SIZE` 是构建参数，实际 XNU 窗口须依据 UEFI 内存图和保留区选择。512 GB 标称容量不能换算成未经验证的分区边界。
- 先沿用 CPU0，核对 GIC、定时器、PSCI 和本机帧缓冲。诊断绘制要求 1116 × 2480、32 位、每行 4464 字节，并检查 XNU 已建立的虚拟映射。不要移植 K80 的屏幕物理地址或旧版 XNU 的二进制偏移。
- 对照 [DarwinBoot26](https://github.com/kerrinz/UniXNU-zorn/tree/5dcfaf8675d7f7a7b390c3e0f3d5b91f9bf3a8ee/patches/ios26-from-scratch/uefi/darwinboot26) 核对 `dram-base`、`dram-size`、`hakios,secondary-entry` 的零值占位和加载时回填，准备实际 TrustCache，完成本机 EFI、ADT、内核与启动载荷的集成。旧版测试 ADT 不可直接复用。

[23G90 编号表](ios26/stages.json)按源文件和调用前后定义。**下表全部属于待实机验证的新版标记。**

| 编号 | 如何判读 |
| --- | --- |
| 01–08 | `arm_vm_init` 返回、panic 日志检查、控制台创建及平台初始化。01–04 只记录到 RAM，05 起映射有效才会回绘 |
| 09–20 | 控制台、IPC、启动线程创建、调度器和 SYSCTL。13、14 只写 RAM，等待后续重绘 |
| 21–25 | 进入 IOKit 初始化路径。22 在只读 UFS 检查和 `InitIOKit` 前，23 在 `InitIOKit` 返回后，24 在 `ConfigureIOKit` 返回后，25 在 `PE_init_iokit` 返回后 |
| 26–35 | 二次接管屏幕、静态信任缓存、lockdown 和匹配。35 表示 `StartIOKitMatching` 返回，仍需确认根设备出现 |
| 36–40 | 进入 BSD，37、38 包围 `setconf`，39 在 `vfs_mountroot` 成功分支，40 在调用 `load_init_program` 之前。启动 PID 1 和显示桌面需要另外取证 |

#### 3. 分开验证存储和用户态

1. **内核内只读调查。** `nx721j-ufs-survey=1` 才请求检查，默认关闭。机型、页大小、设备树地址和长度都匹配后，入口建立只读映射，读取后解除映射。当前仅把结果写入 `nx721j_ufs_result` 和 `nx721j_ufs_snapshot`，需要增加可观测输出。单看 22 或 23 不能证明探测成功。该开关只约束这一函数。
2. **只读块路径。** 先确认队列所有权、SMMU 映射、DMA 缓冲区和超时处理，再核对 LUN 容量、逻辑块大小、边界与重复读一致性，验证 GPT 主备表并在 IOKit 中确认本机根设备。旧版[被动探针](scripts/prepare-nx721j-native-ufs.py)与[菜单打包器](scripts/build-nx721j-payload.py)没有完成这条路径。
3. **主机卷制作可以并行。** 复用原 IPSW，按 [Mac 卷制作步骤](ios26/README.md)分开运行 `inputs`、`pid1`、`data` 和 `root`。保留 `pid1/pid1-receipt.json`、`data/manifest.json` 和 `root/root-manifest.json`，核对根卷 UUID、摘要、启动验证信息和本机实际布局。不要套用 K80 的 LBA、GUID 或写入脚本。
4. **系统启动验收。** 依次确认根挂载、PID 1 实际执行、Data 挂载、`launchd` 接管、SpringBoard 首帧和触控响应。当前没有任何一项的 23G90 实机通过记录。

下一次更新进度时，请记录测试提交、工具链版本、实际命令、最早错误或最后可见标记、对应日志位置及下一项验证。原始日志、恢复包、磁盘镜像和设备标识保存在本地。

### 早期 Windows 菜单测试（21H461）

Windows 从空目录构建菜单镜像，请先看[固件仓库的 Windows 指南](https://github.com/SangLuoCN/UEFI-Nubia-Z60U/blob/main/docs/NX721J-Windows.md)。将本仓库与 `UEFI-Nubia-Z60U` 同级检出，运行固件仓库的 `scripts\build-nx721j-windows.cmd`。它会按固定版本准备 UniXNU、DarwinBoot 和基础固件依赖，生成 64 和 192 MiB 两种菜单测试盘并打包。

本仓库的 `unixnu.lock` 已锁定与固件仓库一致的基础源码 `cfb93724a06ff86ff5ba971413368a7809ee42a5`。单独生成 FAT32 时，在 Python 3.12 或 3.13 虚拟环境中执行：

```powershell
python -m pip install -r requirements-fat.txt
python scripts/build-nx721j-payload.py --menu-only --size-mib 64 --output out/menu.img
```

Windows 默认使用 Python FAT32 后端，其他平台仍默认使用 mtools。设环境变量 `NX721J_FAT_BACKEND=python` 可以显式选择 Python。生成的裸 FAT 不能直接作为 Android 引导镜像。[旧版内核工作流](.github/workflows/macos-kernel.yml) 和 [被动探针打包工作流](.github/workflows/macos-nx721j-payload.yml) 仅供追溯 21H461，23G90 使用上方的 Mac 本地构建入口。

---

<details>
<summary>原始 sheng 模板（小米平板 6S Pro，功能表与安装步骤均不适用于 NX721J）</summary>

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/logo-dark.svg">
    <source media="(prefers-color-scheme: light)" srcset="assets/logo-light.svg">
    <img alt="UniXNU" src="assets/logo-light.svg" width="200">
  </picture>
</p>

<p align="center">
  <a href="https://unixnu.com"><img alt="Documentation" src="https://img.shields.io/badge/docs-unixnu.com-2A5BD7?logo=readthedocs&logoColor=white"></a>
  <a href="https://t.me/unixnu"><img alt="Telegram" src="https://img.shields.io/badge/Telegram-@unixnu-26A5E4?logo=telegram&logoColor=white"></a>
  <a href="https://qun.qq.com/universal-share/share?ac=1&authKey=Pubz23DOCY76nxjlGuSms2zesk4jRvas4zrXJRYk7omf7CprXbGQigLEI%2BCoYR8D&busi_data=eyJncm91cENvZGUiOiIxMTI2MTE2NzU5IiwidG9rZW4iOiJwSHJsUDN1UnN2Vi8yM210TjJRbzBIcERmcUpyOS9lb0hHVVpadWdvVFdScVpSYUFLT1YzTk5TWC9mN2xWYmtIIiwidWluIjoiMzE1MTEwOTc0MSJ9&data=_cJgr-jX9yJ2-GXwVjRN5FOhDyk5B-HAfIk5LSunbW_XkkmKqNXbpH33wzP93J0p9DI1fbjgBUrUfTVhwDcxjg&svctype=4&tempid=h5_group_info"><img alt="QQ Group" src="https://img.shields.io/badge/QQ%20Group-join-12B7F5?logo=qq&logoColor=white"></a>
  <a href="https://x.com/unixnu"><img alt="X" src="https://img.shields.io/badge/X-@unixnu-000000?logo=x&logoColor=white"></a>
</p>

# UniXNU-sheng

Device repository for the Xiaomi Pad 6S Pro (sheng, SM8550). It holds the board file, kernel defconfig, device scripts, drivers and package.

🎉 **News:** The native Metal GPU driver is fully working on sheng. The render server composites the system UI through the Adreno 740, and listed processes get their own Metal devices.

- [Documentation](https://unixnu.com)
- [Device page](https://unixnu.com/devices/sheng)
- [Porting guide](https://unixnu.com/porting/)
- [Build](https://unixnu.com/building)

Firmware: [uefi-sheng](https://github.com/UniXNU/uefi-sheng).

Build with the `unixnu` driver of [UniXNU](https://github.com/UniXNU/UniXNU). Clone both repositories with `--recurse-submodules`; `unixnu fetch` also updates the module submodules.

## Build

Run these commands from the UniXNU checkout. The device repository is `../UniXNU-sheng`.

```sh
./unixnu defconfig sheng_defconfig -D ../UniXNU-sheng
./unixnu fetch
./unixnu ipsw fetch
./unixnu build kernel
./unixnu build package
./unixnu build firmware --uefi ../uefi-sheng
./unixnu build payload --unique-chip-id <hex> --trust-cache <bundle> --data-ramdisk <seed>
./unixnu bootimg --uefi ../uefi-sheng --dtb <sheng.dtb>
```

The [device page](https://unixnu.com/devices/sheng#build) adds the userdata image and the Data seed growth commands. The platform seed, trust cache and Data seed are device inputs. Use `--owner-trust-cache <bundle>` for an owner-signed bundle.

Without a Mac, run the kernel and userdata steps in the [macOS runner workflow](https://github.com/UniXNU/UniXNU/actions/workflows/macos.yml). The [build guide](https://unixnu.com/building#macos-runner) lists its inputs.

## Device support

The original iPadOS userland runs from the IPSW; the home screen and Settings are reached. This table records user-facing device support.

| Feature | State | Notes |
| --- | --- | --- |
| Touch | ✅ | Novatek NT36532E |
| Display | ✅ | |
| UFS | ✅ | Native UFS root |
| Wi-Fi | ❌ | |
| Bluetooth | ❌ | |
| Camera | ❌ | |
| GPU | ✅ | Native Metal, GPU compositing, per-process devices and exported pipeline caches |
| USB | ❌ | |
| Audio | ❌ | |
| Sensors | ❌ | |
| Battery driver | ❌ | |
| MiPPS | ❌ | |
| Suspend and resume | ❌ | |

✅ available, ⚠️ partial, ❌ not available. The GPU details are in the [Adreno 740 driver](https://unixnu.com/drivers/native-adreno) page.

</details>

## License

BSD-2-Clause-Patent. See [LICENSE](LICENSE).
