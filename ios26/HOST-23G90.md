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
| 设备树 | 使用本机 GICv3、UFS、PHY、Apps SMMU 和 SID 0x60。由 DarwinBoot26 的实际解析器核对 23 节点硬件树和原版 TrustCache。8 CPU 与请求分配的 8 GiB 连续窗口尚未上机验证。 |
| 身份交接 | K80 的 ZornRootPlatform26::stage 对 compatible、根卷 SHA-256 和窗口执行精确比较。生成端和消费端统一使用 NX721J 字节串。正反例仅在临时目录构造，真实构建只接受根卷和回读清单一致的输入。根卷 SHA-256 和 Image4 启动清单摘要是不同字段。 |
| 介质 | 按本机历史主副 GPT 解析 32 个分区表项，校验 CRC、互指、边界、分区唯一性及 64 GiB unixnu 布局。无实际根卷时不输出 K80 默认摘要和 UUID。 |
| 写入风险 | K80 的可选日志块相对位置 2,291,712 落在原有 24A446 镜像内。新 UFS 编译单元对出站写入额外要求通过原持久 Data 命令检查，拒绝该日志、misc 和旧 Data 写入。主机测试只处理内存中的命令和历史快照。没有启用手机写入。 |
| 其他编译 | 16 个存储对象、15 个验证库对象、18 个音频及关联对象、19 个视频对象、126 个无线相关对象。Mesa IR3 488 步完成，NativeMetal 使用 nightly-2026-11-03 构建，插件签名复验通过。 |
| 链接 | 从 167 个参考板级单元选取 156 个，排除依赖真实根卷身份、K80 专用触控和记录启动的 11 个单元。155 个编译通过。实际链接 1,578 个输入，仍有 57 个未解析符号。没有用空实现填补缺失服务。 |

## 阻断与下一次构建

1. 还需要同一构建的可挂载 `094-95416-090.dmg` 和 `094-97238-092.dmg`。对两份 IPSW 原始归档执行主机格式识别均失败。合成前检查 OS 的 SystemVersion.plist，按 K80 布局组装 32 GiB HFSX，再校验保存的原版 launchd、文件系统、卷 UUID、卷摘要和窗口。认证策略及最终 ADT 必须绑定这一份实际根卷。
2. 公开 [linux-firmware 的 SM8650 版本](https://kernel.googlesource.com/pub/scm/linux/kernel/git/iwlwifi/linux-firmware/+/1304566db9cc447ec4192f50e7d4053426b0c295) 中 GMU、AQE 与 K80 匹配。SQE 为 85,364 字节，K80 要求 85,300 字节。ZAP 摘要也不同。Iris 的公开 vpu33_p4_s7.mbn 未通过 vpu33_4v.mbn 校验。仍缺匹配的无线 regdb.bin。参考设备上的校验结果不能证明 Z60U 的硬件兼容性。
3. K80 触控是 FT3683，NX721J 为 Goodix Berlin 9916R，屏幕为 BF068_RM692H0，1116 × 2480。板级适配仍需完成触控、显示、真实固件和服务注册。参考图形对象仅供主机验证。不要启用 K80 的恢复或记录开关。
4. 补齐依赖后要重新编译板级单元和根卷验证策略，完成严格链接、配套信任缓存、ADT 和载荷检查，核对 NX721J 的嵌入容量。当前无完整打包结果，实机能否进入系统尚未验证。

## 在现有 Mac 工作区复验

工作目录包含 `references`、`inputs`、`.local-build` 和 `Z60U-output`。从该目录运行以下命令。依赖保存在本机，独立克隆设备分支不会包含 Apple 输入、历史 GPT、预备的 EDK 工程或本地工具链。

```sh
export PATH="$PWD/.local-build/venv/bin:$PWD/.local-build/mtools-4.0.49:/opt/homebrew/opt/bison/bin:/opt/homebrew/opt/llvm/bin:$PATH"
export HOST_BISON=/opt/homebrew/opt/bison/bin/bison
export CLANG_BIN="$HOME/Library/Android/sdk/ndk/android-ndk-r29/toolchains/llvm/prebuilt/darwin-x86_64/bin/"
entry=references/Z60U-26.6.2/ios26/host26.py
python3 -B "$entry" test
python3 -B "$entry" link-audit
```

`test` 复验已构建的主机组件。`link-audit` 调用原版链接器并保留错误状态，当前预期非零。它在临时目录中链接，不生成发布包。各构建子命令见 `--help`。`firmware`、`common` 要求相应构建目录为空，重建时使用独立的 `--lab` 和 `--output`。在现有缓存上，`audio` 使用与锁定的 UniXNU 相邻的 K80 克隆，`metal` 使用已编译的 Mesa 和本地 nightly，`board` 会保留原始 SQE 检查。只有具备授权的同版本可挂载输入后才使用 `root --volumes 目录`。这一步仅在主机生成根卷和绑定资料。

K80 衍生源码许可见 [LICENSE.k80](LICENSE.k80)。主机产物只保存在本地。
