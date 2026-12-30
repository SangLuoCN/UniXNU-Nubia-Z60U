# 本轮 Press Home 与黑底采集及定位

采集 811 个文件，270,258,078 字节；836 个原始文件已记录 SHA-256 并
独立复验。手机 Data 元数据复读一致，分区 write/discard 计数未变。
只有读取，没有挂载手机Data或修改分区；HFS journal仅在主机内存重放。
完整原始采集为 logs/，后续 *-current.txt 是从统一日志派生的本轮文本。

本轮镜像摘要 c1a3b7b664c73cf82af260b58e4a97b7ba43f9e9a46e1a063dcc6a7f71300be4。
本轮 boot UUID 为 10EB0C2E-54A9-4F73-8676-3CB34EB1322C。
共解码1,198,078条日志，本轮226,360条，其余属于保留的早期会话。
设备时间中途回调，不能按墙钟先后混合所有会话；以下事件均限定该UUID。

## 已确认

- kernel.development-current.txt：HOME registered delay60/count1，pulse down/up=0。
- backboardd-current.txt 第1207–1211行：识别0x0c/0x40 Home down/up，
  但两次destinations:<none>，不能声称已送到SpringBoard/Setup。
- Setup-current.txt 第150行：05:08:22.666才设置Home event mask；
  SpringBoard-current.txt 第17172行：05:08:23.675注册Setup Home消费者。
  唯一Home在05:08:20.615–20.716，早约2–3秒。
- 触控9916R握手、动态event地址0x10308、L12B电源及HID注册成功，
  BackBoard将其识别为authenticated/builtIn digitizer。
  最后270 frames/320 errors，不能声称触控稳定。
- MercuryPosterExtension-current.txt 第128行：couldn’t set up coordinator:
  MercuryPosterExtension.WallpaperCoordinatorError.unavailable。
- 本轮SBRendererService统一日志：Failed to obtain default Metal device；
  No Metal renderer available；Fail: Software renderer is unsupported。
  同会话崩溃报告 SBRendererService-2026-12-20-0508282.ips 确认SIGABRT，
  栈位于NeutrinoCore的NUDevice_iOS _newRendererWithCIContextOptions:error:，
  上层为PhotoImaging parallax color analysis。
- 同进程出现decodeRGBXFromTwiddled tempLinearBufferSize(0)不足，
  提示压缩图像路径也有问题，不能以此替代完整Metal缺失的证据。
- kernel记录metal overlay status4502/plugin15861248/turnip0；
  对应挂载阶段ENOENT。源码CPU presenter发布无Metal属性的软件accelerator。
  挂载修复本身也不能提供不存在的真实GPU后端。

## 参考方案与本轮修正

NX729J独立延时/有次数上限的Home，NX769J正常Consumer Home按下及抬起。
本轮将默认改为120秒开始，间隔30秒，共3次，保持100ms抬起及失败抬起。
这是针对实测丢失的单次输入，不调用内部解锁API、不伪造锁状态。
延时仍非“Setup就绪”的证明，需要下一轮确认实际destinations及页面响应。

NX769J GoodixTouch.cpp会对丢弃报文清零ACK；本地旧worker只ACK有效帧，
坏报文可能保持IRQ并被重复读取，8次后reset。新worker对非传输失败的
无效/不支持报文清零ACK，传输失败不ACK；保留校验、坐标范围和错误恢复。
新增discard日志；不能先认定所有320错误均由该缺口引起。

## 黑底的实际阻塞

K90 Mercury壁纸修复包括真实Metal设备、shader/纹理支持、PNG快照和
MSAA兼容。K80 r245也是在已验证AdrenoMetal/Turnip后端上接入poster客户。
本机CPU呈现只解决“把已完成surface复制上屏”，不能执行Mercury或
NeutrinoCore要求的Metal绘制。NX769J iOS16的CPU锁屏成功不能推广为
本机iOS26所有动态壁纸可用。

当前黑底没有修复完成。继续需要合格的NX721J Metal/GPU后端或经验证的
静态壁纸/无该特效的兼容路径；不能把取消assert、隐藏错误或只改背景色
当成系统图形修复。不自动套用K80供电、时钟、SMMU或GPU MMIO参数。

新候选位于 ../r10-migration1/home-touch2/，仅用于修正输入时机和
触控坏帧恢复；其构建结果见对应build.log和checks/independent-audit.json。
未执行新候选引导，不宣称已越过Press Home或解决黑底。
