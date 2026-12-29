# NX721J 23G90 第二版启动固件

首版实机回到了 UniXNU 菜单并显示 Out of Resources。DarwinBoot 要求一段连续的 8 GiB 常规内存。这个 Stage 1 版本只发布了 442 MiB 的低地址 DXE 堆，也没有包含厂商 RAM 管理器。首版静态内存表无法满足请求。屏幕没有显示具体失败调用。

## 改动

[构建入口](firmware26.py) 在独立工作副本中给 Nx721jEmbeddedDxe 接入 [NxHighRam26.c](NxHighRam26.c)。保持上游 UEFI 与 K80 的锁定版本，以及低地址内存表、FAT、内核、设备树、UFS、认证策略和启动参数。

参考 K80 的 ZornBootMemoryDxe，复用 ABL 经 x0、SEC 和 HOB 交接的设备树。在原有邮箱、载荷边界、FAT 头及 CRC 验证通过后，检查设备树位置、完整性、SoC、内存单元格式和实际内存区间。每次启动都需要两份信息一致，一份来自启动器传入的物理内存表，另一份来自 UEFI 全局内存空间描述符。

实机 Recovery 的高地址内存记录包含先出现的 0xA00000000 至 0xC00000000，以及后出现的 0x8C0000000 至 0xA00000000。此处以及下文均不包含右端点。板级范围限于 0x8C0000000 至 0xAE0000000，共 8.5 GiB。其上方还有 Recovery 保留区域，不能按总内存大小直接登记。任何缺口、已有分配、固定保留区、设备树保留表、initrd 或异常范围都将阻止登记。Linux 的动态预留按低地址约束或两项已核实的板级请求识别，主机再与实机 iomem 中的实际保留位置核对。

先建立写回缓存的恒等映射，再向 DXE 发布系统内存并检查属性，最后进入原有磁盘发布流程。达不到条件时驱动停止，不扫描 DDR，不缩减启动窗口，不更改原有验证要求。

## 主机复验

在 Mac 工作区根目录运行下列命令，使用已有的交叉编译工具、锁定的源代码和本次只读采集的脱敏设备树。复验不访问手机。构建副本和设备树留在本机，未纳入源码库。重新制作镜像时需要独立的空白输出目录，防止覆盖第一版及原始验证文件。

~~~sh
src="$PWD/references/Z60U-26.6.2/ios26"
fw="$PWD/references/UEFI-Nubia-Z60U"
work="$PWD/.local-build/nx26/hi-ram"
out="$PWD/Z60U-output/NX721J-23G90-R2"
arch="$work/build/uefi/Build/nx721jPkg/DEBUG_CLANGPDB/AARCH64"
emap="$arch/nx721jPkg/Drivers/Nx721jBootMemoryDxe/Nx721jEmbeddedDxe/OUTPUT/Nx721jEmbeddedDxe.map"
dmap="$arch/DarwinBootPkg/Driver/DarwinBoot/OUTPUT/DarwinBoot.map"
export PATH="$PWD/.local-build/venv/bin:$PWD/.local-build/mtools-4.0.49:$PATH"
xcrun --sdk macosx clang -std=c11 -O2 -Wall -Werror -fsanitize=address,undefined \
  -I/opt/homebrew/opt/dtc/include -I"$fw/Platforms/ZTE/nx721jPkg/Drivers/Nx721jBootMemoryDxe" \
  "$src/test_high_ram26.c" /opt/homebrew/opt/dtc/lib/libfdt.a -o "$work/test-high"
"$work/test-high" "$work/recovery-layout.dtb"
python3 -B "$src/test_high_efi26.py" "$out/firmware/Nx721jEmbeddedDxe.efi" "$emap" \
  "$work/recovery-layout.dtb" "$out/boot/payload.img" "$work/retest.json" \
  --darwin-map "$dmap" --iomem "$work/iomem.txt" --uefi "$fw"
(cd "$out" && shasum -a 256 -c SHA256SUMS)
~~~

[复用已部署根卷的打包器](repack26.py) 以原始部署回执、原始镜像和新固件为输入。新固件目录由 host26.py firmware 在独立的 lab 和 output 下生成。使用同一新 output 作为 repack26.py 的位置参数，在 boot 子目录生成候选镜像。保留首次构建目录，避免重建根卷或重新生成代次。

ARM64 测试运行实际 BootShim、嵌入式驱动中的 FDT 校验和页表生成代码及 DarwinBoot 的 AllocateWindow。系统寄存器、缓存与 TLB 操作、GCD、设备路径安装入口和 UEFI 分配服务使用模拟环境。测试覆盖 8 GiB 成功、顶部已用 320 MiB、旧布局不足和中间缺页。模拟采用 0xB500C000 作为测试设备树地址，真实启动地址由 x0 决定。实际启动时设备树须在 Kernel 保留区内，与 BootShim、FD 来源和 FAT 不重叠。正式的硬件测试仍然需要确认 x0、内存映射、内核进入与看门狗。

## 失败时如何识别

沿用驱动已有的红色方块提示。10 块对应 HOB 或设备树地址范围，11 块对应设备树内容或保留区，12 块对应全局内存空间，13 块对应页表映射，14 块对应内存登记，15 块对应属性确认。原有 1 至 9 块的含义不变。若又回到菜单，记录菜单出现前的屏幕和返回错误。

固件构建沿用首版的 ArmPsciResetSystemLib 与 HwResetSystemLib 类别警告，暂未在本机实测复位。重新进入 TWRP 后必须重新读取恢复命令，旧预置回执只对应上次切换。300 秒计时依赖内核已进入试运行路径。
