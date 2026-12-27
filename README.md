# 努比亚 Z60 Ultra（NX721J）

**iOS 26.6.2（23G90）本地构建**请先阅读 [Mac 构建说明](ios26/README.md)。本分支的入口为 `python3 ios26/build.py`，可分别验证第九轮探针、编译内核对象及准备卷。当前尚缺完整的 NX721J 板级链接和原生 UFS 块读取验证。下文的旧版引导菜单与工作流属于早期基线。

Windows 从空目录构建菜单镜像，请先看[固件仓库的 Windows 指南](https://github.com/SangLuoCN/UEFI-Nubia-Z60U/blob/main/docs/NX721J-Windows.md)。将本仓库与 `UEFI-Nubia-Z60U` 同级检出，运行固件仓库的 `scripts\build-nx721j-windows.cmd`。它会按固定版本准备 UniXNU、DarwinBoot 和基础固件依赖，生成 64 和 192 MiB 两种菜单测试盘并打包。

本仓库的 `unixnu.lock` 已锁定与固件仓库一致的基础源码 `cfb93724a06ff86ff5ba971413368a7809ee42a5`。单独生成 FAT32 时，在 Python 3.12 或 3.13 虚拟环境中执行：

```powershell
python -m pip install -r requirements-fat.txt
python scripts/build-nx721j-payload.py --menu-only --size-mib 64 --output out/menu.img
```

Windows 默认使用 Python FAT32 后端，其他平台仍默认使用 mtools。设环境变量 `NX721J_FAT_BACKEND=python` 可以显式选择 Python。生成的裸 FAT 不能直接作为 Android 引导镜像。实际内核仍通过 macOS 和 Xcode 构建，参见 [NX721J 内核工作流](.github/workflows/macos-kernel.yml) 和 [被动探针打包工作流](.github/workflows/macos-nx721j-payload.yml)。设备事实和验证范围见[设备基线](docs/努比亚Z60U设备移植基线.md)。

---

下文是原始 sheng 模板的说明，只作来源参考，不能作为 NX721J 的实机进度或安装步骤。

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

## License

BSD-2-Clause-Patent. See [LICENSE](LICENSE).
