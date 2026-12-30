# NX721J 23G90：MobileGestalt 逐应用匹配超时修复

本轮 Recovery 只读日志确认，取消 300 秒到期复位后，launchd 持续运行约 20 分 27 秒。
SpringBoard、backboardd 均已启动，但等待 LaunchServices 的首次应用库迁移。
lsd 累计 231 次输出 `giving up waiting for match - runloop result is 3`，
发送方是 libMobileGestalt，每次典型约 5 秒。注册仍在推进，不能据此宣称死锁。

K80 固定参考提交 `87a1a2733979c9b20c8dbabdcabd13239a2070b4` 的
`docs/handoff-2026-11-12-k80-ios26-cpu.md` 记录了同类等待与网络身份 ADT 实测。
其 `scripts/build-zorn-ios26-adt.py` 已在 `/chosen` 提供以下六字节数据属性：

- `mac-address-wifi0`
- `mac-address-bluetooth0`
- `mac-address-ethernet0`

NX721J 通过自己的 ADT 构建入口启动，未继承这三项。
修复使用同一参考函数生成本地管理单播地址，以 NX721J 开发命名空间和
当前安装根卷 UUID 为种子，三种角色相互独立、跨启动保持稳定。
这些地址不表示出厂 MAC，也不声明 Wi-Fi、蓝牙或以太网驱动已经工作。

`network_identity26.py` 同时用参考项目完整 ADT 生成器交叉核对结果。
`trial26.verified_properties(..., network_identity=True)` 只增加明确列出的三项，
原有严格设备树比较仍逐项核对内存、CPU、中断、根卷和所有其他字段。
默认不开启新选项，历史归档仍可按原模式检查。

构建（工作区根目录，输出必须是新目录；可选择有空间的构建卷）：

```sh
.local-build/venv/bin/python3 -B references/Z60U-26.6.2/ios26/build_no_timeout26.py \
  --work .local-build/nx26/r10-no-timeout/build2 \
  --network-identity --output Z60U-output/NX721J-23G90-R10-network-next
```

主机验证已通过：

- 地址属性与固定 K80 生成器一致，缺失、截短或修改地址会被拒绝。
- 原有单次随机交接、根绑定、8 GiB 内存及引导器输入检查通过。
- 打包镜像经独立解包核对，与上一不限时镜像的内核、FD、TrustCache、
  启动参数及根绑定相同；设备树仅新增这三项并更新本次随机交接材料。

本次输出 `NX721J-23G90-R10-network1`，boot.img SHA-256：
`e6520c13156fef7fb7e99f734584dc78b9a94948ca6d038b4e8e1193a383b607`。

目前仅完成主机验证。下一次真机测试须比较 MobileGestalt 超时次数、
LaunchServices 迁移是否完成以及实际锁屏画面；消除这项耗时不等于桌面已验证。
K80 历史记录后续还曾遇到独立的 sessionservices/AppleKeyStore 问题，
不可把本次三项属性修复宣称为全部用户空间问题的解决。
