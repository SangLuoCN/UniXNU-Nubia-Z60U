# NX721J · iOS 26.6.2（23G90）Mac 本地构建

当前可独立重编第九轮 EL1 只读探针，验证 23G90 源码叠加，尝试编译 XNU 和 IOStorageFamily，并在本机准备 PID 1、Data 与根卷。**此分支尚未产出可引导的 23G90 NX721J 内核。** 构建命令不会操作手机，不会提交文件或触发云构建。

## 先验证源码

使用完整 Xcode 和 iPhoneOS 26 或更高版本 SDK。需要 Git、Python 3.11 以上和 GNU bison 3。下列命令假定系统已选中完整 Xcode，且已安装 Homebrew。建议使用无空格的本地路径，并为源码、编译目录和卷预留约 100 GiB 可用空间。

```sh
git clone --single-branch --branch nx721j/23g90-diagnostics https://github.com/SangLuoCN/UniXNU-Nubia-Z60U.git Z60U-23G90
cd Z60U-23G90
brew install python@3.12 bison
PY="$(brew --prefix python@3.12)/bin/python3.12"
"$PY" ios26/build.py doctor
"$PY" ios26/build.py test
"$PY" -u ios26/build.py kernel --jobs 4
```

已有仓库可用 `git fetch origin nx721j/23g90-diagnostics` 和 `git worktree add --detach ../Z60U-23G90 FETCH_HEAD`，再进入新目录。无需先运行旧版工作流、下载 IPSW 或连接手机。

- `doctor` 检查工具，`test` 只获取 K80、XNU 和 dada，在临时目录内核对叠加顺序、40 个阶段和 UFS 调用位置。Apple Silicon 还会运行模拟寄存器测试。
- `fetch` 可单独缓存全部源码。首次联网获取公开仓库，后续复用提交相同且干净的目录。版本见 [sources.py](sources.py) 和 [K80 的依赖锁](https://github.com/kerrinz/UniXNU-zorn/blob/5dcfaf8675d7f7a7b390c3e0f3d5b91f9bf3a8ee/profiles/os/ios-26.6.2-23G90/from-scratch-upstreams.json)。
- `prepare` 仅生成补丁后的完整源码。直接运行 `kernel` 已包含这一步。每次使用新的 `out/nx721j-23g90/build-*/`，失败也保留日志。自定义输出时，所有命令使用相同的 `--out /path/to/work`。
- 内核沿用参考工程的 `DEVELOPMENT_ARM64_ZORN` 构建骨架，向 Apple `xnu-12377.121.6` 依次应用 dada、HFS、K80 源码层及 [NX721J 进度和 RAM 日志](mark.py)。[NX721J 配置](NX721J/board.toml)供版本及 ABI 对照。目标为 arm64e 和 16 KiB 页。构建参数中的 16 GiB 不代表引导器能分配等大的连续内存。
- `kernel` 调用参考工具导出头文件、编译内核支持库、IOStorageFamily 和 NativeRamBlock，并运行 XNU 的 `make all`。完整板级驱动链接、硬件固件和可启动载荷尚未接入。若编译或链接失败，脚本返回非零。请保留本次 `build-*/kernel-report.json`、`logs/xnu.log` 和最早报错的 `logs/*.log`。早期失败可能尚未生成报告。不要直接引导参考工程的产物。

## 恢复包与卷

把已保存的 `iPhone18,1_26.6.2_23G90_Restore.ipsw` 复制到 Mac 的下载目录。也可以通过 `--ipsw` 或 `UNIXNU_IPSW` 指定已有文件。脚本不会下载 IPSW。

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

输入都就绪后，`"$PY" -u ios26/build.py all --os-dmg /path/to/OS.dmg --systemos-dmg /path/to/SystemOS.dmg` 可在全新输出目录依次运行恢复包、PID 1、Data、根卷和内核阶段。缺少 DMG 时仍尝试内核阶段，最终会报告失败项。

## 第九轮独立探针

```sh
brew install llvm lld
PATH="$(brew --prefix llvm)/bin:$(brew --prefix lld)/bin:$PATH" "$PY" ios26/build.py probe
```

输出为 `out/nx721j-23g90/probe09/probe.macho`。它是供引导器加载的 EL1 诊断程序，只有固件退出后的寄存器读取和显存绘制，不含 XNU、固件、FAT 或 Android 镜像头。不能直接交给 fastboot。此目标无需恢复包。

[内核入口](nx721j_ufs.h)与[探针](probe09/probe.c)共用 [survey.h](survey.h)。内核入口位于第 22 阶段和 InitIOKit 之间，默认关闭。仅当 `nx721j-ufs-survey=1`、页大小及 ADT 的机型、兼容性、地址窗口均匹配时才建立只读映射，读取后解除映射。这个开关只控制该函数。参考工程其他板级代码仍需替换。队列接管、SMMU 和 DMA、LUN 容量、GPT 主备表与块读取均待验证。不要用 K80 的启动镜像、物理偏移或写入脚本操作 NX721J。
