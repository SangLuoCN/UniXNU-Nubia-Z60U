# NX721J 触摸总线补齐与 Recovery 日志

## 本轮采集

2026-12-29 17:12:28 UTC 完成 Mac ADB 只读采集。目录为
`.local-build/nx26/r10-touch-diagnosis1/logs`，提取 780 个文件，
259,092,246 字节。805 个文件已记录摘要并独立重验。Data 元数据
复读一致，手机分区写入及 discard 计数没有变化。HFS 日志仅在主机
内存中重放，没有挂载或修复手机文件系统。

统一日志包含三个启动会话，共 971,718 条事件。此次 ui-identity1
对应会话为 `C3A1630B-41DC-4B91-9CE7-192048100178`，有 212,226 条。
设备日志仍使用 2026-12-20 的时钟，不能把它当作采集日期。

MobileGestalt 缓存现在包含 iPhone/iPhone18,1，不再包含 iPod。
新会话没有原先的 Wallpaper Collections `order` 异常。用户仍看到
黑色界面和 Press Home，所以型号修复只解决了前一项资源选择故障。
当前黑色背景和 Home 导航要求仍未完成验证。

输入日志只看到硬件按键服务被 BackBoard 打开，没有对应触摸服务。
旧 NX721JTouch26.cpp 是等待外部调用的 SE1/FIFO 适配器，工程里没有
调用 nx721jGoodixAttach26/nx721jGoodixPoll26 的板级总线实现，默认
启动参数也未启用该等待路径。仅有协议解码器不能驱动屏幕。

Recovery 当时识别 `goodix_ts`，SPI 设备为 spi2.0，真实设备树路径为
`/soc/qcom,qupv3_1_geni_se@ac0000/spi@a90000/goodix-berlin@0`，
compatible 为 goodix,brl-d。补采芯片详细信息前 USB 断开，相关读取
没有成功，没有生成虚假的 live DT 或芯片信息证据。

R10 原始诊断区仍含旧会话标记；按本轮 trial ID 解码为 foreign。
本轮判断基于新 boot UUID 的持久统一日志与缓存，不能把旧诊断区
中的计数当成本轮触摸实测。

## 参考与板级差异

参考本地 UniXNU-nx769j/package/touch 的 GoodixBus.cpp、GoodixBus.h、
GoodixTouch.cpp，保留其 BSD 许可证声明，在 NX721J 工程内适配。
参考仓库未修改。

| 项目 | NX721J 依据与实现 |
| --- | --- |
| 控制器 | Goodix Berlin-D，9916R 版本与校验探测 |
| SPI | SE4 引脚 GPIO48/49/50/51，以 GPIO mode 0 收发，避开旧适配器依赖的 FIFO 路径 |
| Reset / IRQ | GPIO161 / GPIO162，IRQ 锁存加电平轮询，处理在可睡眠内核线程进行 |
| AVDD | GPIO28 开关 |
| IOVDD | 本机 Recovery DT 的 L12B/ldob12，固定 1.8V；不复制 NX769J 的 L14B 3.2V |
| 原始坐标 | 同一 DT 的 17856×39680，归一化到现有 iOS26 HID 接口 |
| 显示映射 | 当前 MiniIOMobileFramebuffer 缩放整幅画面，因此没有照搬 NX769J 居中裁剪的 (4,-22) 偏移 |

构建前核对归档 Recovery DT 的节点、供电 phandle、GPIO 和坐标。
运行时通过 Command DB 查找唯一 ldob12 VRM 资源，核对 RSC 版本，
选择空闲 active TCS，以有界等待执行电压、模式和使能投票，随后恢复
IRQ 使能值。不关闭共享 L12B，不上传或烧写触摸固件及配置。

## 实现

NX721JTouchBus26.inc/.h 保存适配后的总线和电源流程。
NX721JTouchGpio26.cpp 在板级启动回调中启动单个内核线程，完成握手、
版本/IC info 校验，再发布已有 ZornTouchEventService26。支持按下、
移动、抬起和多指，使用原有接触计数器；连续错误会先释放接触，再做
有界协议重初始化。启动失败记录 NX721J TOUCH state，不冒充就绪。

新对象默认启动；`zorn26_touch=0` 可禁用。保留原适配器文件用于
历史基线逐字节复编。只在显式 touch_gpio 构建模式中替换原来的
1305-NX721JTouch26.cpo 槽位，不增加或替换其他板级对象。

touch_gpio26.py、common26.py、trial26.py、audit_trial26.py 为候选
记录并核对源文件、参考源、板级证据及对象摘要。没有显式启用该模式
时拒绝带 touch-gpio.json 的内核，避免把触摸内核误认成旧候选。

## 主机验证与镜像

实际总线代码通过 AddressSanitizer/UndefinedBehaviorSanitizer
寄存器仿真，覆盖 1.8V L12B 投票、错误资源和命令库、未知 RSC
版本、超时、IRQ 恢复、GPIO 复位及 SPI 参数边界。原 Goodix 协议
测试通过 0–10 指、拆分读取、抬起、坏校验、越界和 ACK 失败检查。
同时通过旧网络身份回归及 UI 兼容树检查。

完整候选已通过原对象逐字节复编对照、1590 个对象的 arm64e 链接
（未定义符号 0）、8 GiB 加载仿真和 V3 镜像独立解包。

成品位于：
`.local-build/nx26/r10-migration1/touch-gpio1/NX721J-23G90-R10-touch-gpio1`

boot.img 大小 33,640,448 字节，SHA-256：
`c7d5ce72f0d3c8f3e8184c3b7b74c63b754447914d6197c9a00c0bd22a4bfcec`。

保留上一版的 UI 兼容型号、根卷、TrustCache、网络身份、启动参数及
不限时硬件看门狗配置。只刷新诊断 ID 并替换触摸对象。

**尚未引导该触摸候选，不能宣称触摸修复已在真机生效。**
构建期间 Windows 桥接计数由 1 变成 2，最后启动摘要为另一份
091c5b0c…；本任务没有向手机发送额外启动、重启或刷写命令。

真机验收需要看到 NX721J TOUCH 握手成功、HID 服务被 BackBoard
打开、frames 随点击增加，并验证四角、滑动、多指与抬起。Home 导航
和剩余黑色背景需要分别确认，不能用协议测试替代现场结果。
