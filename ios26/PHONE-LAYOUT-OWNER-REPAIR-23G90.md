# iPhone 全面屏配置与 GPU 准备入口修复

## 本轮修复

依据 `.local-build/nx26/iphone17pro-full-capture1/分析报告.md` 的实机证据，
旧 iPhone 17 Pro 候选虽然已经使用 `iPhone18,1` 与 1206×2622，
却缺少 `/buttons`、`target-type`、素材子类型和色域。本轮从固定 K80
参考配置核对并补齐：

| 属性 | 新值 |
| --- | --- |
| 根 model | iPhone18,1 |
| 根 target-type | V53 |
| /buttons/button-names | hold、voldown、volup，不含 menu |
| /buttons/home-button-type | 2，无 Home 键 |
| /product/artwork-device-subtype | 2622 |
| /product/artwork-display-gamut | sRGB |
| 画布及缩放 | 1206×2622、3×、402×874 pt |

`ui_identity26.py` 定义完整 UI 配置；`trial26.py` 仅在明确选择该配置时
允许增加精确的 buttons 节点。独立校验会移除这些已验证的新增 UI 属性，
再逐项比较其余设备树与绑定基线。节点缺失、Home 键类型为 0、加入 menu、
素材子类型或色域错误均被拒绝。真实 NX721J compatible、面板、UFS/GIC、
根卷与 Data 布局保持原值。

## GPU 准备入口

原实现以 `zorn26_root` 是否存在拒绝 GPU 准备。但此参数由当前内核内建，
负责选择实际签名根卷；删除它会破坏既有根卷启动。即使仅取消存在性拒绝，
旧实现还会重复争用根卷 creator 已消费的 `attempted` 标记。

新实现保持根卷启动原样：

1. 记录实际 `stageFromRegistry` 返回的 InputsStaged 结果，以 release/acquire
   同步该状态，未成功暂存根卷输入时拒绝 GPU 准备。
2. 仍要求显式 GPU 准备与 owned-clocks 选择、`zorn26_root=1`，保留线程环境、
   平台实例、NX721J compatible、签名根选择、根摘要／窗口与实机来源检查。
3. 延后 120 秒后，仅复用 `retainedRootPlatform`。核对平台、根节点指针、
   creator 和上述真实暂存结果。不分配第二个根卷 owner，不重跑根卷／CDC
   初始化，不修改原 creator 的一次性标记。
4. 调用现有 `stageGpuBoard`；其独立的一次性保护、准备 worker 和真实结果
   均保留。提交失败照常返回失败，排队成功不代表 GPU 或 Metal 可用。

`gpu_start26.py`、`NX721JGpuAdmission26.h` 与构建回执同步更新。

## 验证

- 完整 UI 及正常 profile 回归；缺失／篡改配置拒绝。
- 原 XNU 中断映射代码执行，39 个中断规格及损坏图拒绝。
- 实际生成的 C++ ICC/SMMU/clock 表与实机投影比较，265 个属性一致。
- FDT 与 libfdt 独立比较及来源图负例。
- 原平台／GPU／显示对象逐字节复编基线核对，然后编译适配对象。
- 实际生成的 owner 入口在 ASan/UBSan 下执行：错误或未暂存 owner、错误
  平台／根节点、缺失来源、重复调用、worker 失败等分支均覆盖。
- 从新链接内核符号提取实际内建参数，执行真正 XNU C 参数解析器：接受
  本轮 payload 参数与内建 root=1，拒绝显式 0、异常值和缺失准备选择。
- 1590 个对象完整链接，0 个未定义符号；8 GiB 加载模拟、原根卷及信任
  输入、固件 RNG、返回策略和 V3 独立解包审计通过。
- 最终再次解包实际 boot.img，核对按键、target、素材、根兼容串及新 owner
  诊断字符串确实存在。源码快照和校验清单随成品保留。

## 成品与限制

成品：
`.local-build/nx26/r10-migration1/iphone-display1/NX721J-23G90-R10-iPhone17Pro-layout2/boot/boot.img`

大小：33,652,736 字节。

SHA-256：
`e34babd5ca0ab792bd7843dd63fde6b130f38faf3f88061d399f9954df50cf47`。

内核 SHA-256：
`8a3fd3d72978fc1acb5afb5f765337fd7cddd08d079660e7d5e7d37cdef694cc`。

关键回执在成品 `checks/actual-image-layout.json`、
`checks/gpu-owner-regression.json`、`checks/independent-audit.json`。

本轮未访问手机或执行引导，尚无上滑、状态栏或背景的实机验收结果。
这次修复的是完整 UI 配置和 GPU 准备入口；GPU 运行续接仍未启用，
不能宣称 NeutrinoCore 所需 Metal device 或黑底问题已经解决。

特别注意：本项目当前用户态是 Route 3 NativeMetal，不使用 Vulkan/Turnip。
K80 历史 r163–r245 的 Turnip 方案是已有实现的对照，不能把它直接混入
本轮 ABI。后续须依据准备阶段实际返回，继续适配其余 clock/regulator、
SMMU power 及运行资源，验证 GMU/HFI、CP、提交/fence、像素和真实 Metal
device，才能判断渲染阻塞解除。

手机由用户用于其他测试；后续临时引导须确认本轮空闲，继续使用项目约定
的配对 Windows 协议 3 通道，不自动使用 Mac fastboot 或复用已消费镜像。

## 后续等比裁切候选及一次引导

用户确认已连接后，检查到当前项目新增“按高度等比缩放、宽度居中裁切”
约定。旧 layout2 仍分别按两轴缩放，因此没有引导它；另建 layout3，
增加 `nx721jHeightFillAxes`，两个方向使用同一高度比例，横向平移居中，
再对矩形边界取整、裁剪。逻辑扫描路径保持原映射。已执行实际函数的
ASan/UBSan 测试，覆盖等长图形、相邻边界、全屏及极端输入。

layout3 继续采用用户最后明确指定的 iPhone 17 Pro / iPhone18,1，
1206×2622，统一比例 1240/1311。完整链接及独立审计再次通过。

成品：
`.local-build/nx26/r10-migration1/iphone-display1/NX721J-23G90-R10-iPhone17Pro-layout3/boot/boot.img`

大小 33,656,832 字节，SHA-256：
`e6b6bf93ce4aebe0cd7d250f0de8fa785f5678634ecfa36a1f2ba63bdd2cabdd`。

于 2026-12-29 21:28:22 UTC（UTC+08:00 为 12 月 30 日 05:28:22）通过
原配对 Windows 协议 3 通道完成一次临时引导。status 确认 BOOT 已启用、
pineapple、bootloader fastboot、unlocked=yes；桥接内部核对固定设备序列号。
上传和 Windows 独立回读与本轮同一镜像摘要一致。Sending、Booting 均为
OKAY，引导计数 14→15。未执行 flash、erase、分区、槽位或 Data 重置。

回执在 `.local-build/nx26/r10-migration1/iphone-display1/device-test3`。
引导后 status 未找到符合 fastboot 条件的设备；这不区分 iOS、Android 或
Recovery，也不证明系统桌面。尚待用户画面或新日志验证。layout3 已标记
consumed，不自动重试。完整 GPU runtime 仍未启用，保留前述验收限制。
