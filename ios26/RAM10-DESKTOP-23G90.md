# Z60 Ultra NX721J · iOS 26.6.2 23G90 · RAM10

[测试镜像](/Users/zyy/Documents/ChatGPT/Z60U-IOS/.local-build/nx26/r10-migration1/iphone-display1/NX721J-23G90-R10-DesktopFix-RAM10-1/boot/boot.img)已完成离线打包和回读，尚未实机引导。首次进入桌面预设简体中文和中国大陆地区。壁纸采用静态蓝紫渐变，完整 GPU 动态壁纸不在本次变更中。

## 本轮上机

1. 关闭原 RAM9 / RAM9-Resume 窗口。在之前配对的 Windows 账户，将 [RAM10 Windows 包](/Users/zyy/Documents/ChatGPT/Z60U-IOS/.local-build/nx26/r10-migration1/iphone-display1/NX721J-23G90-R10-DesktopFix-RAM10-1/NX721J-LAN-V3-RAM10.zip) 解压至新目录，双击 START.cmd。保留原有 Windows 用户配置、主机密钥及已尝试记录。无需安装第三方串口驱动。手机在测试期间保持连接 Windows。
2. Mac 打开 [查看实时日志.command](/Users/zyy/Documents/ChatGPT/Z60U-IOS/.local-build/nx26/r10-migration1/iphone-display1/NX721J-23G90-R10-DesktopFix-RAM10-1/Mac-Live/查看实时日志.command)，不要同时运行多个写入同一目录的接收器。Windows 自动接收，Mac 可重新打开补读。查看器不执行引导。
3. 明确授权本轮后，按既有 V3 通道检查 protocol=3、BOOT、cdc_version=10、空闲状态、设备身份、试验 ID 和摘要。上传后独立回读，再执行一次临时引导。回执不明先查状态，不重试。不要刷写分区、变更槽位或重置 Data。
4. 先检查桌面图标下方是否出现渐变，打开应用再回桌面，核对图标点击及锁屏控件。再确认语言和地区。记录时间后单独测试改为英文，再切回中文，观察每次能否回到可操作的界面。若界面卡住，先保留 USB 连接和接收窗口，以便比较界面进程和提交状态。
5. 采集正常时，Windows 日志位于 %LOCALAPPDATA% 下 NX721J-LAN-V3 的 logs 子目录；Mac 位于工作区 .local-build/nx26/live-captures 下的本轮目录。若没有串口，约 295 秒的保留窗口可经 Recovery 回收。新窗口为相对块 14949888、绝对块 122174720，共 512 个 4 KiB 块，使用前检查空白。未设置系统会话重启时限。

本轮试验标识为 `9ea553407db631484805cdb5ad127a05`，boot.img 的 SHA-256 为 `7b3b60feb71cbaf962861ef6585aa35404f1fca4c78cf1d09f130500c5421f88`。

## 设计与依据

### 1. 用户可见的静态壁纸

RAM9 从启动起图标文字正常、壁纸一直黑。旧版只替换固定范围的主屏 ATX，不能保证系统使用该副本。[上一轮分析](/Users/zyy/Documents/ChatGPT/Z60U-IOS/.local-build/nx26/r10-migration1/iphone-display1/device-ram9.0uvVAB/black-screen/RAM9-壁纸与语言切换分析.md)还发现旧基础卷的两个临时快照是纯黑。无法单凭这些历史文件判断本次实时画面。

[K80 壁纸初始化](/Users/zyy/Documents/ChatGPT/Z60U-IOS/references/UniXNU-zorn/native/ios26/ZornPosterInit26.c)处理空角色，保留原有逻辑。[K90 壁纸记录](/Users/zyy/Documents/ChatGPT/Z60U-IOS/hackios-redmi-k90-annibale/docs/analysis/2026-10-31-mercury-wallpaper.md)显示，PNG 可处理一个压缩快照提交问题，之后仍需处理真实渲染输出。RAM10 参照 [K90 格式选择](/Users/zyy/Documents/ChatGPT/Z60U-IOS/hackios-redmi-k90-annibale/hackios-xnu-userland/userland/src/inject/inject_posterboard.c#L520)，对实际 23G90 类和方法做运行时检查，兼容时将两个 ATX 工厂切为 PNG。没有采用其 GPU 寄存器或多重采样配置。

[桌面组件](/Users/zyy/Documents/ChatGPT/Z60U-IOS/.local-build/nx26/r10-migration1/iphone-display1/NX721J-23G90-R10-DesktopFix-RAM10-1/source/NX721JDesktop10.m)在 CPU 上生成不透明图像，编码并解码 PNG。静态图只装到 SBHomeScreenView 的底层和 Mercury 的 WallpaperMetalView 内部。没有全局窗口，不接管点击，不对全屏黑色像素做替换。测试期间此固定背景可能遮住用户选定的其他壁纸。只对已核对路径的 SpringBoard、PosterBoard 和 MercuryPosterExtension 启用。类不存在、方法签名不符或挂载不成功时不强行应用。旧版临时快照回退仍保留。

### 2. 中文首启和切换语言

[K90 首选语言逻辑](/Users/zyy/Documents/ChatGPT/Z60U-IOS/hackios-redmi-k90-annibale/hackios-xnu-userland/userland/src/inject/inject_sb26.c#L704)在 SpringBoard 启动时优先中文。本机持久基础卷中的 mobile 全局偏好缺少 AppleLanguages 和 AppleLocale。RAM10 改为在 launchd 启动服务前一次性处理。[合并逻辑](/Users/zyy/Documents/ChatGPT/Z60U-IOS/.local-build/nx26/r10-migration1/iphone-display1/NX721J-23G90-R10-DesktopFix-RAM10-1/source/NX721JLocale10.h)针对已校验的原文件，保留已有值，添加 zh-Hans-CN、zh-Hans、en 和 zh_CN。核对 owner、组、链接数、大小、摘要、目标卷及 COW 模式，通过临时文件和原子替换发布，再读回验证。不匹配则跳过并上报。root 的全局偏好保留原三项 CA 设置，加相同语言和地区。不会在每次重启桌面时强制重设语言。Data 修改仍在本次 RAM 中，重启后不保留。

RAM9 切换语言后确实发生了桌面重建，新执行请求返回成功但画面停止提交。没有证据表明改首选语言本身能消除这个阻塞。此次将 RAM9 对 backboardd 使用的同步合成兼容策略扩展到三个桌面客户进程。每次新实例启动后重新绑定所需视图，在应用完成启动、场景激活及地区变化时合并触发布局和显示更新，初期增加有限次刷新。没有定时杀进程、模拟按键、跳过语言设置或强制返回桌面。若主线程在进入场景之前已卡住，刷新回调仍可能无法执行。

### 3. USB CDC 首包与续收

RAM9 最初收到了 1,698 字节无帧头的残片，后续通过独立接收器从帧 2 恢复。Windows 串口库可能在拉起 DTR 后清接收队列。这是与当时现象相符的竞态，尚未用硬件分析仪证实。RAM10 先保持 DTR 低电平打开端口，完成打开和 120 毫秒等待后再拉高。手机要求配置完成且 DTR 连续稳定 750 毫秒才开始批量发送，DTR 下降重新计时。串口参数仍为 115200 8N1。

两端只在首次同步前搜索帧头，搜索上限 6144 字节。帧长度、整轮标识和校验必须通过，锁定后严格校验序号与事件偏移。错误身份或损坏帧不能作为有效数据。原始文件保留残片。完整首包要求 first_frame=0、missing_events=0、skipped=0。中途恢复时明确标出缺失量，不宣称完整采集。此变更不提供物理拔线后的热重连。

## 诊断判读

| 事件 | 观察内容 |
|---|---|
| 1C0 | 移动用户首选项。rc=0 且阶段 4 为合并后回读成功，5 为已经匹配。阶段 1–3 报错依次检查读取、摘要或合并、原子替换 |
| 1C1 / 1C3 | 每次成功执行的服务、代次、PID，以及退出 PID 和原因。2 为 SpringBoard、3 为 backboardd、11 为 PosterBoard、13 为 SBRendererService |
| 1C2 | 对应代次启动后，首次采样到全局显示写入计数增加。不能单独证明画面来自该 PID 或语言界面已恢复 |
| 1C4 | 组件角色 1/2/3 分别为 SpringBoard、PosterBoard、Mercury。事件 2 为 PNG 方法已切换，3 为静态图解码，4 为背景挂载，5 为找到视图，6 为发起窗口刷新，7 为生命周期，8 的值 3 表示首选简体中文且地区为 CN，9 为组件状态 |
| 184 / 19F / 1A1 | 比较显示提交、实际写入和绘制时间。结合 1C2、1C4 与手机画面确认，静置期间的零提交不算掉帧 |
| 1A6 / 1B1 / 1A4 | RAM9 的 USB 地址映射、SCTLR 回读、配置和 DTR 检查均保留 |

## 已完成的核验

[独立回读](/Users/zyy/Documents/ChatGPT/Z60U-IOS/.local-build/nx26/r10-migration1/iphone-display1/NX721J-23G90-R10-DesktopFix-RAM10-1/checks/resume-readback.json)确认原厂静态信任模块、固件、系统根卷、Data 驱动、设备身份、触控、启动参数和 1206×2622 到 1116×2480 高度等比居中裁切保持一致，启动熵已更新。使用 K80 原组件和新增代码重新编译、签名和核验；5 个工程条目中仅 poster_init 的 CDHash 更新，其他 4 个不变。[签名记录](/Users/zyy/Documents/ChatGPT/Z60U-IOS/.local-build/nx26/r10-migration1/iphone-display1/NX721J-23G90-R10-DesktopFix-RAM10-1/checks/desktop10.json)和[独立审计](/Users/zyy/Documents/ChatGPT/Z60U-IOS/.local-build/nx26/r10-migration1/iphone-display1/NX721J-23G90-R10-DesktopFix-RAM10-1/checks/independent-audit.json)可复核。

[专项测试](/Users/zyy/Documents/ChatGPT/Z60U-IOS/.local-build/nx26/r10-migration1/iphone-display1/NX721J-23G90-R10-DesktopFix-RAM10-1/checks/ui-test.log)覆盖真实偏好合并、原有键保留、错误摘要拒绝、DTR 时序、159 种帧前缀缺失及 RAM9 的真实残片和 281 个后续完整帧。[端到端测试](/Users/zyy/Documents/ChatGPT/Z60U-IOS/.local-build/nx26/r10-migration1/iphone-display1/NX721J-23G90-R10-DesktopFix-RAM10-1/checks/end.log)使用真实 RAM10 包和本机回环 SSH，模拟 Windows 串口与 Fastboot，共 6,832 条事件。主机验证没有连接手机，也不能替代 iOS 运行时界面或 Windows 硬件验收。
