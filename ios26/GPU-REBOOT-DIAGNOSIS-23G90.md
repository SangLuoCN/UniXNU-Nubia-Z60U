# GPU 准备候选回安卓的日志分析

## 本轮结果

测试镜像 `NX721J-23G90-R10-gpu-prepare3`，SHA-256：
`34f3296312cf794862207a524255bbf0ca27b095b1466c35e67c48a16f2ef4f1`。
Windows 协议 3 桥接发送和临时引导均返回 OKAY；用户随后报告直接重启
进入安卓，没有进入 iOS。不能以 fastboot 成功作为系统启动成功。

## 只读采集证据

采集目录：`.local-build/nx26/r10-gpu-prepare-diagnosis1`。
手机在采集时处于匹配序列号的 Recovery，unixnu 未挂载、无 holder，
GPT 与固定快照一致。Data 分区写入及 discard 计数不变；没有执行设备写操作。

- 提取 811 个 iOS 日志文件，共 270258078 字节；836 个采集文件重新计算摘要。
- 811 个文件的大小和摘要全部与上一轮 `r10-home-black-diagnosis1` 相同。
- Data 元数据、首批页面、目录、8 MiB 日志事务区和 2 MiB 引导跟踪区
  均与上一轮逐字节相同。
- 解码仍为 1198078 条统一日志、原来的 4 个 boot UUID，没有新会话。
- 未检出本候选新增的 GPU preparation 日志；pstore 没有文件，last_kmsg 为空。
- Recovery 的 Linux dmesg、启动配置及恢复日志也已保存。它们属于当前
  Recovery 启动，不能当成本轮 XNU panic。安卓 bootstat 没有提供明确的
  本次 XNU 复位原因，未获得可定位到函数或寄存器的 panic 证据。

因此，本轮没有恢复到新的 iOS 持久启动记录。此前 SpringBoard、Metal、
壁纸和 Home 的报错均属于更早会话，不能拿来解释本次回安卓。
跟踪区本轮没有确认 fresh prearm，旧记录不变本身也不能证明 XNU 没有运行。
目前不能断言具体失败指令、复位原因，或 GPU 已被执行到。

机器可读结论：上述目录下 `logs/analysis.json`；逐文件比较见
`logs/previous-file-comparison.json`。

## 下一轮隔离

本候选同时增加了设备树投影和早期 GPU 准备入口，尚不能区分哪个阶段
触发回退。用户明确要求再次引导后，保留已尝试镜像和桥接记录，生成新
诊断构建：保留测得的设备树、原 GPU 准备校验和真实返回值，将准备调用
移到独立线程，等待 120 秒后执行。

新增日志明确区分线程排队、等待结束、实际提交和准备结果。线程入队
不表示准备成功；原失败检查、硬件看门狗、panic 复位策略保持。测试
执行生成的实际入口代码，覆盖准入拒绝、排队失败、引用释放、延时之前
不执行准备、准备返回 true/false；ASan/UBSan 通过。实机仍需验证。

若延时之前就重启，优先排查加载器、内核及投影节点的早期发布；若系统
能够落盘且在延时后重启，再从准备调用边界继续定位。即便未复位，也需
取得实际准备返回，不能据此认定真实 GPU/Metal 已运行。

## 再次临时引导回执

新构建 `NX721J-23G90-R10-gpu-deferred1`，33652736 字节，SHA-256：
`dffd1b00d21cdc69d5087472c42c7740a2fedc238ec399d190320e85a9e28009`。
2026-12-29 19:04:09 UTC 保存了协议 3 的完整上传、回读校验和单次引导
回执，Sending/Booting 均为 OKAY，桥接计数由 6 增至 7。未刷写分区。
引导后 status 未找到符合 Fastboot 要求的设备，系统画面仍待用户确认。
回执目录：`.local-build/nx26/r10-migration1/gpu-prepare1/device-test2`。

## 照片定位到设备树中断父节点为空

用户反馈延时版仍重启到安卓，并提供 panic 照片。原图、放大图及符号化
回执保存在 `.local-build/nx26/r10-gpu-panic-diagnosis2`。
本轮内核 SHA-256：
`7761ebf779722924c6f32edce6140fa92abb91e595f93fef9429a44fe59d12f0`。

照片 PC `0xfffffff00b39d5ac` 精确对应
`IODTGetICellCounts + 0x34` 的 `ldr x16, [x0]`，照片 x0 为零。
LR 的地址低位与 `IODTMapInterruptsSharing` 中内联
`IODTMapOneInterrupt` 调用后的 `0xfffffff00b39ae84` 匹配；高位 PAC
不作为可靠抄录。故障是在导入设备树时对空中断父节点取属性，早于
GenericARMPE 启动，120 秒延时入口尚未执行。屏幕上的 `AMFI N/A`
只是该时点没有相应状态，不能用来认定 AMFI 导致这次崩溃。

原 XNU 的 `AddPHandle` 仅将同时包含 `#interrupt-cells` 和
`AAPL,phandle` 的节点加入中断父表，`FindPHandle` 不查 Linux
`phandle`。新增的 AOSS 节点引用 IPCC `0x10041`，但旧投影只为 IPCC
生成 `phandle`，没有 `AAPL,phandle`，所以返回空。此前只检查两种
handle 的并集是否存在，漏掉了消费者使用的具体键，这是本次适配错误。

另外，GPU SMMU、IPCC 和 RSC 的 `interrupt-parent` 在 Linux FDT 中
从 `/soc` 继承；投影改变了父子路径，却没有固化继承关系。这三个节点
必须显式引用已有原生 GIC 1，不能靠新的父节点推断。

修复：

- 中断 provider 从真实 Linux handle 生成同值的 `AAPL,phandle` 别名，
  不改变已有 GIC/UFS handle，不把 AOSS 的 IPCC 中断冒充直接 GIC。
- 从实机 FDT 逐层解析有效中断父节点，投影时显式物化引用。
- 整棵投影树按 XNU 的 `AAPL,phandle`、`#interrupt-cells`、
  `interrupt-controller` 查找及 specifier 长度验证，不再用 Linux
  handle 存在代替实际原生消费者验证。拒绝不支持的地址/翻译形式。
- 测试直接提取原 XNU 的 AddPHandle、FindPHandle、
  IODTFindInterruptParent、IODTGetICellCounts、IODTMapOneInterrupt
  控制流，用主机容器包装对象执行。39 组真实中断描述全部通过；旧树
  复现父节点为空；缺别名、缺父引用、重复别名、错误长度等负例拒绝，
  ASan/UBSan 通过。没有通过忽略 null 或伪造成功掩盖问题。

这定位并修复的是新增设备树造成的早期 panic，尚未证明原始 iOS 黑底
和 Press Home 问题已经解决；实际 GPU 准备返回及显示仍需实机验证。

修复候选：
`.local-build/nx26/r10-migration1/gpu-prepare1/NX721J-23G90-R10-gpu-irqfix1/boot/boot.img`，
33652736 字节，SHA-256：
`2b83da46126cb163e29fd4ec3e8b6c5a9527b9edccf5cf44d78532523f17d9ff`。
保留 120 秒准备延时。完整 1590 对象链接、零未定义符号、
6 个原对象逐字节复编基线、8 GiB 加载模拟及独立镜像审计通过。

用户本轮确认已连接后，于 2026-12-29 19:21:27 UTC 完成一次 Windows
协议 3 临时引导。51 个成品文件重新计算摘要，上传和 Windows 回读
大小/摘要一致，Sending 与 Booting 均为 OKAY。桥接计数本轮由 8 增至
9；初始 last_boot 为另一摘要，未将其归为本会话操作。未执行分区刷写。
引导后 status 没有找到符合 Fastboot 要求的设备；这不证明 iOS 已启动。
本候选已标记 consumed，不自动重试。等待画面反馈和本轮启动日志。
回执目录：`.local-build/nx26/r10-migration1/gpu-prepare1/device-test3`。
