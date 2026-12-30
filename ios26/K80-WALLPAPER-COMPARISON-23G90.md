# K80 原生壁纸链路与 Z60U 逐项核对

参考版本固定为 UniXNU-zorn 87a1a2733979c9b20c8dbabdcabd13239a2070b4。本次读取了实际初始化源码、挂载实现、驱动构建器和历史实机记录。

## K80 到底怎样显示壁纸

1. native/ios26/ZornPosterInit26.c 只在 PosterBoard 进程中执行。它截获 PBFPosterExtensionDataStore 的角色协调器初始化，调用原实现后保留实际 datastore。
2. 启动 35 秒后查询 knownExtensions、supportedRoles、posterConfigurationsForRole:error:。当锁屏角色没有配置、扩展已识别且没有错误时，才通过 PBFInitialPosterHelper 调用系统默认配置生成接口，再用 processIncomingPosterConfiguration:completion: 交给系统。
3. 它不会绘制替代背景，不把所有已有配置删除重建，不强制 PNG，不扫描或修复已存在的全白快照。只在扩展列表为空时额外重试一次。启动 60 秒还会输出 Metal 问题日志。
4. native/gpu-owned/ZornMetalMount26.inc 负责在运行时挂载真实驱动和初始化库，并关闭 CAEnableDeepFramebuffer、CAEnableFramebufferCompression、CAEnableIOSurfaceCompression。这些是压缩兼容配置，不能代替 GPU 实现。
5. native/ios26/metal/NativeAdrenoMetalPlugin.mm 允许 backboardd、SBRendererService、PosterBoard、SpringBoard，以及名称包含 Poster 或 Wallpaper 的客户端使用真实设备。后续 native-metal-r3 构建路径使用 NativeMetal bb5a94e9，与 Z60U 的构建输入一致。不是缺少 wallpaper 白名单。
6. 系统壁纸扩展完成渲染后，由 backboardd/Core Animation 合成，再通过 framebuffer 呈现。K80 后期对读取权限、实际完成值、可写导入对象、显示缓冲锁存和 CPU 回退分别检查。GPU 任务执行成功本身不证明壁纸、玻璃效果和全屏画面正确。

## 历史记录不能混用

ios26-mainline.md 的 r245 壁纸成功记录属于当时的 AdrenoMetal/Turnip 后端，同时引入非对齐缓冲复制暂存修复。当前 NativeMetal R3 是另一条构建路径。不能用 r245 的结果证明本机当前路径全部支持 Mercury。

K80 v383/v390 的采样坐标和临时行缓冲修复已在本机实际生成的 drawRows 上核验。五组完整图像的所有可见像素与独立标量参考一致。K80 r335 记录了 IOSurface A/B 轮换，但表面完成编号并不证明每笔作业实际写入它。K80 v569 的缓存探针只有离线证据，不能当成本机的实测结论。

K90 的 PNG 与单采样方案是另一项目的方案。它们有参考价值，但当前没有把它们冒称为 K80 默认实现，RAM26 也没有加入这两项改动。

## 本机真正存在的两个差异

### 源图复制访问

RAM24 的 98 组同帧记录中，5 帧在原图与私有副本之间产生共 46 个差异点。优化缩放与参考值、前缓冲两个别名读回没有采样差异。RAM25 将实际 issuer 持有范围覆盖源图暂存，暂存完成后释放，避免把 CPU 缩放整个串行化。现有 RAM25 记录中复制差异归零，但用户确认仍闪烁、错色、卡顿，故不能认定全部修复。

### 已有配置的无效快照

本机使用已持久化的 Mercury 配置，所以 K80 的空角色补建条件不成立。从双读校验的 RAM19 本地 Data 副本，按原文件区间重建出四个快照：

| 文件 | 逻辑起始页 | 内容 | SHA-256 |
|---|---:|---|---|
| RuntimeSnapshot-home.atx | 661214 | 198112 个相同 ASTC 全白块 | b658adaf616057a1592e77b2647cbf8675bc6447c6201e7eaf4e20a62cc16ffc |
| RuntimeSnapshot-lock.atx | 580858 | 与主屏逐字节相同 | 同上 |
| RuntimeSnapshot-home.atx.-new | 485744 | 198112 个相同全黑块 | ac0f9518215b68d61bb303cc0d2059c633b2f4fe9b62a6adb1bd60c6c393de8e |
| RuntimeSnapshot-lock.atx.-new | 758324 | 与主屏待提交快照逐字节相同 | 同上 |

读取源是本地副本，不占用手机。其元数据和覆盖区已通过双读。RAM21 起没有给这些页着色，实际系统继续打开 ATX 文件。全白快照是已确认的坏缓存，但它是否解释全部照片异常仍需实机对照。

## RAM26 按本机状态适配 K80

继续使用原版 K80 初始化组件和系统自带扩展。仅在 PosterBoard 初始化时核对四个已知快照，要求普通文件、单链接、uid/gid 501、精确长度与精确 SHA-256，且内容和路径仍对应同一文件，才删除失效缓存。正常图片和其他配置不处理。快照缺失后由系统自行生成，壁纸内容和 ATX 格式仍由系统决定。

修改只进入本轮 RAM COW，数据基础层只读，没有重置 Data、删除壁纸配置或更改用户选项。记录移除与失败位图。原有源图复制修复、同帧核对、温控、硬件和等比缩放继续保留。下一轮还要核对实际移除、系统生成的快照及用户可见的锁屏、桌面和滑动。

## RAM26 本轮验收失败

用户逐轮授权后，通过原 Windows V3 通道临时引导一次，摘要 b033f98df6b03d9113ce4bd42aed16471b34b318fef636f2eaef034dc86d70fd。Fastboot 返回成功，用户随后确认自动重启。没有 CDC 首包，Recovery 中本轮 512 页窗口全为零，pstore 为空。没有证据确认执行到了 PosterBoard 的缓存处理。

Recovery 已完成 514 段双读、种子和元数据核验。Data 基础层没有改动，写入与 discard 计数稳定，设备已释放。RAM25 与 RAM26 固件、根卷、Data 驱动、启动参数相同，签名组件只变化 poster_init。内核启动段布局一致，可执行段只有 11 字节不同，分别属于壁纸库写出长度以及新日志 LBA。其余显示和 GPU 代码逐字节一致。没有异常栈能够解释本次重启，不能把它归因于缓存删除，也不能声称缓存修复已验证。

RAM26 不作为可用版本发布。本轮结果是重启回归。原生壁纸、错色、静止闪烁和滑动验收均未通过，P0 保持未完成。
