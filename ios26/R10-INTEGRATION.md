# NX721J · R10 主机集成

## 使用的基线

原厂组件来自已经锁定的 iPhone18,1 23G90。原厂内核的构建字符串为 `xnu-12377.162.14~4/RELEASE_ARM64_T8150`，设备项目的 XNU 源码为 `xnu-12377.121.6`。两者的 Darwin 主版本相同，不能据此假设内部接口完全一致。[最初预检](R10-23G90.md)保留了改动前的数据和测试范围。

## K80 对照

K80 主线提交 `87a1a2733979c9b20c8dbabdcabd13239a2070b4` 有两条相关路径。[试运行打包器](../../UniXNU-zorn/patches/storage/ios26-unixnu-ramblock/pack-trial.py)区分常规缓存验证和开发模式。[从源码打包的脚本](../../UniXNU-zorn/scripts/package-zorn-ios26-boot.py)默认使用开发模式。应区分固件启动参数、根卷内容验证和运行时 AMFI 策略。

[首次异常](../../UniXNU-zorn/docs/evidence/k80-ios26-resume-launchd-cache-23g90.json)和[开发模式对照结果](../../UniXNU-zorn/docs/evidence/k80-ios26-native-union-offline-2026-11-25.json)记录了两种结果。开发对照启动标识为 `00adba44386a4fa193277c7d39afd174`。试运行越过了缓存加载器，随后在 watchdogd 退出时触发 panic。K80 记录明确将原生 AMFI 通过状态与正式修复状态都标为假。

[k80_cache26.py](k80_cache26.py)在 Mac 只读挂载项目根卷，调用原版 K80 校验函数。缓存和分离签名必须同时匹配根卷清单以及 K80 固定值，随后执行严格签名校验。R9B 的历史产物仍保留正常缓存策略；NX721J 新打包参数按 K80 参考启用 launchd_unsecure_cache=1。

## 已接入的主机步骤

1. [匹配复核](abi26.py)使用同一原厂集合、带符号的 RELEASE 对照、R9B 和新链接的独立内核。四个连续函数必须具有唯一的完整字节序列和相同的函数边界。导出名须唯一，第四个函数须已有独立匹配，前三个目标不得与已有映射冲突。新证据只用于统计。函数地址不能在不同链接产物之间直接复用。
2. [启动对象构建](early_security26.py)在临时目录重建并核对原对象，按 XNU 自带的 libsa 配方处理启动段。新对象沿用 OSKext 的原生加载器，要求三个指定的安全扩展来自预链接集合且已启动。在 MAC 锁定前确认三个接口和唯一的 AMFI 策略注册状态。保留沙箱注册和静态信任缓存检查。独立链接对象没有携带可供设备使用的原厂扩展，单独运行会在初始化阶段被拒绝。
3. [集合格式支持](fileset26.py)只用于 R10 的隔离固件。根集合与嵌套内核的索引、边界、段映射、入口和指针配置由[共用读取逻辑](NX721JFileset26.h)核对。保留单内核格式 7 和硬件签名流程，增加面向该板预链接布局的 16 KiB、单层格式 8 读取。多层缓存和多起点集合不在当前支持范围内。主机没有运行密钥配置或硬件签名。
4. [固件检查](integration26.py)从固定版本重建预期驱动源码，并解包固件核对唯一的 DarwinBoot、随机数驱动顺序和看门狗。测试使用保留的 R9B 和隔离链接的本机内核，附加的测试成员只含非执行的格式头，不能据此认定原厂 kext 已加载。

## 复验

在原有的 Mac 项目根目录和编译环境中运行。要求保留此前的原厂输入、原版 R9B、对照内核及编译配方。

```sh
python3 -B references/Z60U-26.6.2/ios26/host26.py native-integration
python3 -B references/Z60U-26.6.2/ios26/test_integration26.py
python3 -B references/Z60U-26.6.2/ios26/test_security26.py
```

主机结果在 `Z60U-output/NX721J-23G90-R10-integration`。预检命令成功代表报告已产生。打包状态以 `status.json` 为准。当前没有生成可启动的内核集合，也没有调用手机或修改分区。

参考 [UniXNU 预链接](https://unixnu.com/zh/drivers/xnu-prelink)、[完整性与启动策略](https://unixnu.com/zh/concepts/security)及 [Apple 的 Mach-O 文件格式定义](https://github.com/apple-oss-distributions/xnu/blob/main/EXTERNAL_HEADERS/mach-o/loader.h)。
