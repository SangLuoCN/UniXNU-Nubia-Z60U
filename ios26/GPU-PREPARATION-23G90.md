# NX721J GPU 资源与独立准备入口

最新修复见 `PHONE-LAYOUT-OWNER-REPAIR-23G90.md`：内建 root 参数导致的
误拒绝及重复 creator 争用已在新候选中修复，GPU 准备改为复用实际完成
InputsStaged 的现有根卷 owner。下文是早期独立 creator 的历史记录，
不代表当前实现。新候选完成主机验证，尚未实机引导，GPU runtime 仍未启用。

本轮接续实机boot UUID `10EB0C2E-54A9-4F73-8676-3CB34EB1322C` 的
Press Home/黑底问题。目标是去掉“资源树缺失”和“GPU creator依附K80
UFS/CDC”的前置阻塞。当前成品是准备阶段诊断，不是完整GPU渲染验收。

## 实际变更

### 设备树

`gpu_topology26.py`解析本机当前Recovery完整FDT（852828字节，SHA-256
`007cad57c8c373447b5d047686e09ea9251e49e07f3085d3f0459ca7680d369a`），
生成220个GPU相关原生节点、75条已解析provider引用。包括GPUCC/GCC、
RSC及regulator、CommandDB、GPU SMMU/QTB、kgsl上下文、ICC来源和频点。

Linux phandle保留在来源字段，原生句柄使用`0x10000+Linux handle`，避免
覆盖原UFS/GIC句柄。带参数引用按provider的`#*-cells`解析；缺失provider、
越界cell、重复句柄直接拒绝。先固定RSC子树路径，再跟随引用，避免把
regulator移到错误父节点。原生数值按LE编码，GPU bus来源表保持Linux BE。

原CPU、GIC、UFS、根卷、内存/TrustCache保留区和启动选择均逐项比较不变。
GPU/GMU已验证MMIO和IRQ字段继续保留。SCM改为实机确实包含的1.1兼容串。
两个超过ADT 31字节属性名上限的厂商parent-supply字段没有静默截断，
完整值及原路径记录在报告unrepresented_properties中。后续ARC/runtime
消费者尚需处理其语义；当前未启用这些运行阶段。

### 消费者

`gpu_sources26.py`从同一投影重新生成ICC频点/带宽、SMMU固件规格和19条
原生clock输入记录。保留原比较逻辑，重建被比较的数据，不删除失败判断。
实际Linux GCC handle为0x2e，HLOS BCM voter为0x27，分别替换原0x2c/0x25
来源比较值。运行时类名、服务、方法编号和ABI保持。

### 准备入口

`gpu_start26.py`生成GPU-only creator及平台调用点：

- 只在`nx721j-gpu-prepare=1`及`zorn26_owned_clocks=1`时接受；
  存在旧`zorn26_root`选择时拒绝混用。
- 保留NX721J compatible、签名根选择、根摘要/窗口、真实平台线程环境，
  以及7个关键节点的实机FDT摘要检查。
- 不构造旧ZornRootStartup26，不发布UFS-root输入、不等待CDC、不调用
  K80持久化checkpoint，也不触碰它原先的日志LBA。
- 只提交原生板级准备worker，保留其真实结果。打印
  `NX721J GPU preparation submitted=...` 和
  `NX721J GPU preparation result input=... prep=... phase=... clocks=... xo=...`。
  submitted仅表示线程提交，不等于GPU启动成功。
- 没有启用GMU/CP运行续接，没有把软件accelerator声明成可用Metal设备。

## 构建与独立检查

`gpu_prepare26.py`对6个原板级/XNU对象逐字节复编基线，再编译适配对象。
`build_gpu_prepare26.py`链接保留的Home/触控及Metal RAM装载修复。
普通profile拒绝带GPU prepare receipt的内核；新profile将设备树与实机
FDT精确重新投影比较，之后还对恢复出的原视图执行原CPU/UFS/GIC校验。
原校验器没有被放宽为接受任意额外节点。

通过：

- FDT解析结果与libfdt命令独立比较；损坏头、越界、缺provider、短引用、
  重复phandle、错误SCM输入及RSC父子关系负例。
- 实际生成C++表执行后，265个属性的字节、absence及child-count与ADT一致。
- 实际配置准入函数；原profile拒绝新树；GPU、UFS、根窗口篡改均被拒绝；
  每轮随机输入仍由原校验器检查。
- 6个原对象逐字节复编对照，适配对象arm64e编译；完整1590对象链接、
  0未定义符号；8GiB加载模拟、完整V3载荷独立解包、根卷及信任输入检查。
- 原UI身份回归通过。

成品：
`.local-build/nx26/r10-migration1/gpu-prepare1/NX721J-23G90-R10-gpu-prepare3/boot/boot.img`

大小33652736字节，SHA-256：
`34f3296312cf794862207a524255bbf0ca27b095b1466c35e67c48a16f2ef4f1`。

构建：

```sh
.local-build/venv/bin/python3 -B -u references/Z60U-26.6.2/ios26/build_gpu_prepare26.py \
  --work .local-build/nx26/r10-migration1/gpu-prepare1/build3 \
  --output .local-build/nx26/r10-migration1/gpu-prepare1/NX721J-23G90-R10-gpu-prepare3
```

## 实机状态与下一步

用户确认本轮已连接后，于2026-12-29 18:53:54 UTC完成一次Windows协议3
临时引导。已保存status、upload、verify、boot及引导后status回执；Windows
回读大小与SHA-256均与上述镜像一致，Sending和Booting均返回OKAY，桥接
引导计数由5增至6。未执行flash、erase或槽位操作。

回执目录：`.local-build/nx26/r10-migration1/gpu-prepare1/device-test1`。
引导后的status报告`Multiple devices, unexpected mode or serial mismatch`；
它不能证明系统已启动到桌面。镜像已标记consumed，禁止自动重复boot。
用户反馈此版直接回到安卓。Recovery 已完成只读采集，811 个日志文件
全部与上轮一致，没有本轮新启动会话，也没有持久 panic。具体证据及
局限见 `GPU-REBOOT-DIAGNOSIS-23G90.md`；不能把旧的壁纸报错作为此次原因。

用户要求再次引导后，新诊断构建将入口改为独立线程延后 120 秒，保留
准入校验和原准备函数。排队、等待结束和实际准备结果分别记录。延时前
不执行 GPU 准备，帮助隔离设备树早期发布与准备函数两种路径。此项
诊断改动尚不等于黑屏修复，也不改变硬件看门狗和 panic 复位策略。

延时版随后捕获到设备树导入阶段的空中断父节点 panic，详见上述诊断文档。
最新 `NX721J-23G90-R10-gpu-irqfix1` 已补齐 IPCC 的原生中断 handle 以及
测得的继承中断父关系，保留准备延时；39 组真实中断用原 XNU 映射代码
执行通过。该修复候选已于 2026-12-29 19:21:27 UTC 通过 Windows 协议 3
临时引导一次，Sending/Booting OKAY；画面及系统启动结果尚待验证。

随后采集到新会话 `30B72D5B-A956-40D9-B453-D853949BC972`：内核及用户态
已运行，但 GPU 入口打印 refused，未排队延时线程。链接内核自带
`zorn26_root=1`，实际 PE 参数解析会回退到此内建串，和准入的存在性
拒绝条件冲突。原配置 mock 未覆盖这一点；实际 XNU C 解析器及完整
链接内建串已在主机复现拒绝。不能将此次启动写成准备阶段成功。
本轮 backboardd/壁纸故障、houji iOS 27 对照及证据路径见
`IRQFIX-BLACK-HOUJI-ANALYSIS-23G90.md`。

完整黑底修复仍需完成剩余clock/regulator、DDR/core/hub及SMMU power
来源适配，再接通GMU/HFI、CP、提交/fence/像素读回，最后让真实Metal
设备服务供壁纸和NeutrinoCore使用。这些运行阶段没有在本候选中冒充成功。
