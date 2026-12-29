# NX721J · iOS 26.6.2（23G90）Mac 交接

**当前分支请先阅读 [23G90 主机构建状态与复验入口](HOST-23G90.md)。R9B 复现缓存加载器找不到 AMFI，随后自动回到 TWRP。R10 单内核镜像已通过主机验证，待实机测试。当前 R10 以 [K80 两轮实机结果](HOST-23G90.md#r10-以-k80-的实机结果为对照)为验收依据，新包启动参数启用 K80 缓存开发模式。[原厂 AMFI 预链接实验](R10-INTEGRATION.md)单独归档。**

以下为历史交接记录。

**2026-12-27，已停止云构建。** 当前以 Mac 已有的链接产物和原构建记录为起点。分支为 `nx721j/23g90-diagnostics`，目标为努比亚 Z60 Ultra 16 GB + 512 GB。Windows 端未把内核、恢复包、系统卷、原始设备日志或照片提交到仓库。[实机九轮记录与后续板级任务](../README.md)和 [40 个新标记](stages.json)分别对应不同阶段。23G90 尚未上机。

## 先检查 Mac 已有产物，无需编译

请保留生成原内核的工程及构建目录。记录原仓库的 `git rev-parse HEAD`、`git status --short`、本地补丁与未跟踪源码、最终链接命令、链接映射、Xcode 和 SDK 版本。若旧目录有改动，另建工作树查看交接分支。以下命令中的 `K` 改成 Mac 上现有内核的路径。

```sh
K="$HOME/Downloads/kernel.macho"
shasum -a 256 "$K"
file "$K"
xcrun otool -l "$K" | grep -E 'LC_UNIXTHREAD|LC_BUILD_VERSION|sectname __pac_(keys|config)|minos|sdk '
xcrun nm -u "$K"
xcrun nm "$K" | grep -E ' (__start|_arm_init|_nx721j_boot_mark|_nx721j_boot_seen|_nx721j_ufs_handoff)$'
```

| Windows 收到的原始文件 | 只读检查结果 |
| --- | --- |
| 身份 | 22,373,392 字节，SHA-256 `a048de4898ddf6a7174b4bf6ab6215e1345f0986d2d46875204c78694dedbf57`。摘要不同时另记为不同样本 |
| 版本 | arm64e `MH_EXECUTE`，Darwin 25.6.0，`DEVELOPMENT_ARM64_NX721J`，最低 iOS 26.0，SDK 27.2。版本字段不能单独证明源码与 23G90 的依赖锁一致 |
| 链接 | 89,631 个符号，未定义数 0。10 个非空段，`LC_UNIXTHREAD` 入口等于 `__start`，地址 `0xfffffff0075844a8`。对齐基址 `0xfffffff004000000`，跨度 77,266,944 字节 |
| 板级代码 | 有打点、只读 UFS 入口和 RAM 日志符号。dada 的 redwood 参考实现也含 `_ufshc_*`，需核对实际入链对象及硬件地址 |
| 旧 DarwinBoot | 第九轮的加载器 `85332b3` 对 arm64e 返回 `EFI_UNSUPPORTED` |
| K80 DarwinBoot26 | 只读模拟调用原始解析器通过。原始 `DpaProcess` 预检返回 `5 / DPA_CONFIG`。文件有 `__DATA,__pac_keys`，缺 `__DATA,__pac_config`。输入前后摘要一致，未运行内核 |
| 引导附件 | 诊断 ADT 在模拟的 256 MiB 窗口内解析通过。TrustCache 只有预留槽，IPSW 原始 IM4P 不满足加载器组合文件格式。尚未验证真机分配、EFI 链接或系统启动 |

第一步请在 Mac 原工程查找 [K80 的配置源](https://github.com/kerrinz/UniXNU-zorn/blob/5dcfaf8675d7f7a7b390c3e0f3d5b91f9bf3a8ee/patches/ios26-from-scratch/k80-xnu-overlay/osfmk/arm64/houji_pac_config.c)，核对 `osfmk/conf/files.arm64`、实际编译对象、链接映射和最终段表。该单元需按目标内核的真实页表几何参数生成元数据。保留原加载器检查。分支的 [setup_machine](diagnostic.py) 已登记这个源文件，但云端还没编译到它。原始 Mac 构建所用提交、补丁和命令仍待比对。

## GitHub 三次任务的证据

| 任务 | 已通过 | 停止位置 |
| --- | --- | --- |
| [52104675409](https://github.com/SangLuoCN/UniXNU-Nubia-Z60U/actions/runs/52104675409) | 未分配到 macOS ARM64 运行器 | 没有执行编译步骤 |
| [52111269451](https://github.com/SangLuoCN/UniXNU-Nubia-Z60U/actions/runs/52111269451) · `7666572` | 工具、源码叠加、PID 1、进入 ZORN XNU 编译 | `make_exit=2`，K80 专属生成文件及 NX721J 内存宏缺失。未链接 |
| [52112079747](https://github.com/SangLuoCN/UniXNU-Nubia-Z60U/actions/runs/52112079747) · `78462f0` | 工具、参考源测试、PID 1、独立目标写入 40 个标记 | `exporthdrs` 生成 `_symbol_aliasing.h` 失败。未进入 XNU 主编译，未产生 `kernel-report.json` 或内核 |

后两次使用 macOS Intel、Python 3.12.10、Xcode 26.6（17F113）、iPhoneOS SDK 26.5、GNU bison 3.8.2。两次 PID 1 均为 70,336 字节，SHA-256 `e5883eb8fdf80663863870ccce0e58810a7b0fcf3051ff8f48855277a1611965`。只验证了构建，尚未执行 PID 1。两次 `No unstripped linked kernel` 均为前序失败引出的校验提示。停止请求到达时三次任务均已结束，未重跑。23G90 工作流已去掉 push 触发器，未改 main。

### 优先排查独立 NX721J 的头文件导出

`52112079747` 的 `diagnostics.txt` 保留了如下错误链，原始完整 `exporthdrs.log` 未随制品归档。

```text
make[5]: *** [_symbol_aliasing.h] Error 1
make[4]: *** [build_setup] Error 2
make[3]: *** [build_setup_recurse_into_sys] Error 2
make[2]: *** [build_setup_recurse_into_bsd] Error 2
make[1]: *** [build_setup_bootstrap_DEVELOPMENT^ARM64^NX721J] Error 2
make: *** [exporthdrs] Error 2
```

1. [XNU 的 bsd/sys/Makefile](https://github.com/apple-oss-distributions/xnu/blob/ac9718fb1af618d5ce8678d0dc6e8a58f252216f/bsd/sys/Makefile#L350-L353) 运行 `bsd/sys/make_symbol_aliasing.sh`。原脚本只查 SDK 内的 `usr/local/libexec/availability.pl`。
2. [K80 的 make_common_env](https://github.com/kerrinz/UniXNU-zorn/blob/5dcfaf8675d7f7a7b390c3e0f3d5b91f9bf3a8ee/scripts/build-zorn-ios26-kernel.py#L673-L680) 设置 `XNU_AVAILABILITY_PL` 指向锁定的 AvailabilityVersions。[K80 补丁](https://github.com/kerrinz/UniXNU-zorn/blob/5dcfaf8675d7f7a7b390c3e0f3d5b91f9bf3a8ee/patches/ios26-from-scratch/k80-xnu-delta.patch#L3347-L3359) 让生成脚本优先读取这个变量。
3. [diagnostic.py](diagnostic.py) 的 `prepare()` 只选了 K80 增量补丁中的 `--include=config/Makefile`，遗漏上述脚本。这是已确认的源码差异。**实际报错是否由此引起仍待验证。** 先从 Mac 原日志查 `Unable to locate`、`not executable` 及其前后文，再核对可执行权限和传入路径。若吻合，给同一次 `git apply` 加入 `--include=bsd/sys/make_symbol_aliasing.sh`，先验证导出头文件。避免整套引入 K80 外设依赖。
4. 通过后依次检查 `logs/exporthdrs.log`、支持库日志、`logs/xnu.log`、`kernel-report.json`、链接映射及最终 Mach-O。独立目标尚未验证支持库和最终链接。若已有成功的 Mac 工程，优先对比它解决这些依赖的方式。

### K80 参考目标的另一组错误

`52111269451` 的 `kernel-report.json` 记录 BSD 300、osfmk 385、IOKit 12、security 23、pexpert 8、libkern 0 个对象。检测到 `_nx721j_boot_mark`，未检测到 `_nx721j_ufs_handoff`。并行编译出现三组错误。

- `HoujiGpuFirmwareMemoryProbe.inc:11` 缺 `HoujiGmuFirmwareImage.h`。
- `ZornAudioMount26.inc:4` 缺 `ZornAudioBundle26.h`。
- `nx721j_ufs.h:64` 的 `VM_WIMG_IO` 展开后缺 `VM_MEM_COHERENT`、`VM_MEM_NOT_CACHEABLE`、`VM_MEM_GUARDED`。

前两项只在参考目标观察到。独立目标没有导入这两组 K80 外设。第三项在本次交接前已将 [mark.py](mark.py) 注入的头文件从 `arm/memory_types.h` 改为 `vm/memory_types.h`。Windows 上通过了固定源码的 40 点顺序、独立目标 11 个文件的补丁检查，以及 Clang arm64e 对实际 XNU 头文件 `VM_WIMG_IO == 7` 的语法检查。[test_sources.py](test_sources.py) 还将模拟 UFS 测试扩展到 Intel Mac。这些改动尚未在完整 macOS 构建中复核。

## Mac 本地复现入口

已有仓库时在原仓库中执行以下命令，选用不存在的新目录。原目录保留供对照。

```sh
git fetch origin nx721j/23g90-diagnostics
git worktree add --detach ../Z60U-23G90-review FETCH_HEAD
cd ../Z60U-23G90-review
git rev-parse HEAD
```

没有原仓库时可直接克隆。

```sh
git clone --single-branch --branch nx721j/23g90-diagnostics https://github.com/SangLuoCN/UniXNU-Nubia-Z60U.git Z60U-23G90
cd Z60U-23G90
```

使用完整 Xcode、iPhoneOS 26 或更高版本 SDK、Git、Python 3.11+ 和 GNU bison 3。若缺工具，可用 `brew install python@3.12 bison`。路径不要含空格。下列检查不操作手机，无需 IPSW。

```sh
PY="$(brew --prefix python@3.12)/bin/python3.12"
export HOST_BISON="$(brew --prefix bison)/bin/bison"
WORK="$PWD/out/nx721j-23g90"
"$PY" ios26/build.py doctor
"$PY" ios26/build.py test --out "$WORK"
```

- `test` 获取锁定的 K80、XNU 和 dada，核对参考源码叠加、40 个标记与 UFS 调用顺序，在 Mac 上另做内存头文件与模拟寄存器测试。它不覆盖独立目标的 `exporthdrs`。
- `fetch` 可单独缓存全部源码。后续复用同一提交且干净的目录。版本见 [sources.py](sources.py) 和 [K80 依赖锁](https://github.com/kerrinz/UniXNU-zorn/blob/5dcfaf8675d7f7a7b390c3e0f3d5b91f9bf3a8ee/profiles/os/ios-26.6.2-23G90/from-scratch-upstreams.json)。
- **独立目标** 使用 [diagnostic.py](diagnostic.py)，配置为 `DEVELOPMENT_ARM64_NX721J`、arm64e、16 KiB 页。基于 XNU、dada、K80 的部分构建规则、元数据和 [NX721J 头文件](NX721J.h)。16 GiB 为编译参数，真机可用区间仍由 UEFI 内存图决定。该目标没有完整的板级外设和系统根卷支持。
- **参考目标** `build.py prepare`、`kernel`、`all` 沿用 `DEVELOPMENT_ARM64_ZORN`、HFS、IOStorageFamily、NativeRamBlock 和 K80 源码层。仅在分析参考工程的依赖时使用。它们不会调用独立目标。

### 需要复编时

先完成原工程差异对照。每轮给 `diagnostic.py` 和 [ci_report.py](ci_report.py) 使用同一个、只含本轮 `build-*` 的工作目录。后者会搜索该目录下的候选内核，避免混入上次产物。以下命令复用上方 `test` 的依赖缓存，若该路径已有旧构建则另选全新目录。

```sh
if find "$WORK" -maxdepth 1 -name 'build-*' -print | grep -q .; then
  WORK="$(mktemp -d "$PWD/out/nx721j-review.XXXXXX")"
fi
echo "$WORK"
"$PY" -u ios26/diagnostic.py --out "$WORK" --jobs 4
```

若失败，保留终端打印的 `Fresh build directory`。先从对应的 `logs/exporthdrs.log` 读取原始报错。若已进入主编译，再看 `logs/xnu.log`。如需回传，只摘录去除本机路径和标识的首错及上下文，附提交、SDK、命令和对象统计。若成功，运行下列只读校验。

```sh
"$PY" -u ios26/ci_report.py "$WORK" "$WORK/report"
cat "$WORK/report/ci.json"
```

应确认六组对象非空、`make_exit=0`、架构与版本一致、入口在可执行范围、未定义符号为 0、四个关键符号均在、`pac_config` 和 `pac_keys_section` 为真、[原始 DarwinBoot26 预检](verify_loader.c) 的 `loader_status=0`。通过后脚本才复制 `report/kernel.macho`。若链接已完成但候选列表为空，先对照实际输出名与脚本的 `mach.*.unstripped`、`mach.*.unstripped.noctf`、`kernel/kernel.macho` 匹配规则。校验并不证明可启动。后续需独立完成本机 EFI、ADT、TrustCache、只读块路径和系统卷验证。

## 恢复包与卷

仅在制作卷时需要这一步。建议为源码、构建和镜像预留约 100 GiB。把已保存的 `iPhone18,1_26.6.2_23G90_Restore.ipsw` 复制到 Mac 的下载目录。也可以通过 `--ipsw` 或 `UNIXNU_IPSW` 指定已有文件。脚本不会下载 IPSW。

```sh
export UNIXNU_IPSW="$HOME/Downloads/iPhone18,1_26.6.2_23G90_Restore.ipsw"
"$PY" ios26/build.py inputs
"$PY" ios26/build.py pid1
"$PY" ios26/build.py data
```

`inputs` 按 [ipsw.json](ipsw.json) 验证整包 SHA-256、BuildManifest 的 v53ap 身份和六个成员，输出至 `out/nx721j-23g90/ipsw-volumes`。同名文件仅在摘要一致时复用。OS 和 SystemOS 是 AEA 容器。制作根卷需要配套的、已获授权且可挂载的 DMG。请勿把 AEA 文件直接改名。AppOS 使用刚才提取的 DMG。

```sh
"$PY" ios26/build.py root \
  --os-dmg "$HOME/Volumes/094-95416-090.dmg" \
  --systemos-dmg "$HOME/Volumes/094-97238-092.dmg"
```

`root` 会重新生成 PID 1，调用固定版本的 K80 安装工具。该阶段在本机创建 32 GiB HFSX 镜像，通过 hdiutil 挂载镜像、复制文件并校验，可能需要本机挂载权限。输入 DMG 以只读方式挂载。输出为 `root/ios26-root.hfsx` 与 `root/root-manifest.json`。已有根镜像时拒绝覆盖。根卷仍需和本机存储布局、启动验证及内核绑定。

`data` 生成 `data/NX721J-23G90-Data-seed.hfsx`，核对 4 GiB 逻辑空间及主备卷头，并用原始 PersistOverlay 编码器验证 33 块的 SHNGDATA 初始化数据。保留在 Mac 上，不能套用 K80 的分区偏移。

仅当需要复现 ZORN 参考路径且输入都就绪时，`"$PY" -u ios26/build.py all --os-dmg /path/to/OS.dmg --systemos-dmg /path/to/SystemOS.dmg` 可在全新输出目录依次运行恢复包、PID 1、Data、根卷和内核阶段。缺少 DMG 时仍尝试内核阶段，最终会报告失败项。

## 第九轮独立探针

```sh
brew install llvm lld
PATH="$(brew --prefix llvm)/bin:$(brew --prefix lld)/bin:$PATH" "$PY" ios26/build.py probe
```

输出为 `out/nx721j-23g90/probe09/probe.macho`。它是供引导器加载的 EL1 诊断程序，只有固件退出后的寄存器读取和显存绘制，不含 XNU、固件、FAT 或 Android 镜像头。不能直接交给 fastboot。此目标无需恢复包。

[内核入口](nx721j_ufs.h)与[探针](probe09/probe.c)共用 [survey.h](survey.h)。内核入口位于第 22 阶段和 InitIOKit 之间，默认关闭。仅当 `nx721j-ufs-survey=1`、页大小及 ADT 的机型、兼容性、地址窗口均匹配时才建立只读映射，读取后解除映射。这个开关只控制该函数。参考工程其他板级代码仍需替换。队列接管、SMMU 和 DMA、LUN 容量、GPT 主备表与块读取均待验证。不要用 K80 的启动镜像、物理偏移或写入脚本操作 NX721J。
