# 本轮黑屏采集与 houji iOS 27 对照

## 本轮结论

本轮不是仍死在上一版的 IODT 空父节点 panic。系统已启动用户态，
Home 已送达 SpringBoard；直接破坏显示连续性的是 backboardd 主显示
线程两次在 QuartzCore 的 surface 列表一致性断言处自杀，继而触发
SpringBoard、Setup、PosterBoard 重启。另有壁纸/照片渲染服务拿不到
Metal 设备，背景仍无法正常产生。

新增 GPU 准备入口本轮实际被拒绝，未进入 120 秒等待线程。内核内建
`zorn26_root=1` 与新入口的“只要存在旧 root 参数就拒绝”检查冲突，已用
实际 XNU 参数解析代码和本轮参数在主机复现。此前纯配置 mock 没覆盖
内建参数回退，构建成功不能代表准备线程执行成功。

这里已定位到直接崩溃条件，但 surface 为何脱离上下文列表，仍不能
仅凭调用栈断言为某个驱动方法或内存分配错误。没有删除断言、伪造
完成事件，或直接改成声称 GPU 可用。

## 采集与会话归属

- 采集完成：2026-12-29 19:29:13 UTC。手机为匹配序列号的 Recovery。
- 只读采集 836 个文件、281195258 字节；861 个原始采集文件摘要复核。
  GPT、Data 元数据复查通过，分区写入及 discard 计数不变。
- 路径：`.local-build/nx26/r10-irqfix-black-diagnosis1/logs`。
- 新增 boot UUID：`30B72D5B-A956-40D9-B453-D853949BC972`，247665 条事件。
  总解码 1445743 条，原 4 个会话不作为本轮依据。
- 对应最近临时引导镜像摘要：
  `2b83da46126cb163e29fd4ec3e8b6c5a9527b9edccf5cf44d78532523f17d9ff`。
  归属依据为前后采集新增唯一会话与引导回执；OS 日志本身没有输出镜像摘要。
- 手机日志日期仍为 12 月 20 日，而且启动中校时倒跳；以下墙钟只是
  原日志定位，不当作真实采集日期。事件顺序还以 machTimestamp 复核。
- trace 区仍为旧内容，未声称它是本轮新跟踪。本轮有效证据为新 UUID
  的统一日志与同 UUID 的崩溃报告。Recovery pstore 为空。

## 1. Home 已工作，随后合成进程崩溃

`backboardd-current.txt`：

| 原日志时间 | 事件 |
| --- | --- |
| 05:09:20.612 | Home 0xC/0x40 按下，目的进程 SpringBoard 28 |
| 05:09:20.713 | Home 松开，目的进程仍为 28 |
| 05:09:21.122 | backboardd 62 自发 SIGABRT |
| 05:09:21.266 | SpringBoard 28 被 RunningBoard 终止，理由 backboardd respawn |
| 05:09:50.715 | 第二次 Home 按下，目的进程 SpringBoard 406 |
| 05:09:50.816 | 第二次 Home 松开 |
| 05:09:51.303 | backboardd 403 再次自发 SIGABRT |
| 05:09:51.395 | SpringBoard 406 同样因 backboardd respawn 被终止 |

两次按下后约 0.51/0.59 秒发生相同合成断言；这表明输入之后的场景
渲染路径有可重复失败，不证明 HID 报告自身格式错误。第三次 Home
仍送到 SpringBoard 449；不能继续用“Home 太早、没人接收”解释本轮。

## 2. 断言已核对到精确的 23G90 缓存

同会话崩溃文件：

- `backboardd-2026-12-20-050921.ips`，PID 62。
- `backboardd-2026-12-20-050952.ips`，PID 403。

均为 `com.apple.coreanimation.display.primary` 线程：

```text
__assert_rtn
CA::OGL::Context::push_surface(...) + 592
CA::OGL::AsynchronousNode::retain_surface(...)
CA::OGL::ImagingNode::render(...)
CA::OGL::render_layers(...)
CA::WindowServer::Display::render_display(...)
```

从本地已部署根镜像只读解析缓存映射，缓存 UUID 为
`46e741b7-0e75-3f19-a308-0464f4140b00`，QuartzCore UUID 为
`8f1e0b3f-add6-3710-a790-009333597ab4`，均与两个崩溃报告一致。
反汇编核对返回点 `0x183f0f3a0` 前的 assert 调用参数：

```text
push_surface / ogl-context.cpp:1186
found != slist->end ()
```

意思是本次要压入渲染上下文的 surface 未在该上下文维护的列表中找到；
不是本次已证明 surface 指针为空，也不是已证明显存耗尽。它位于
CoreAnimation 的软件/OGL 合成回退路径，尚需沿 surface 创建、登记、
复用、异步图层保留及完成回调查明失配点。

定位脚本及输出：采集目录上级 `cache_assert.py`、`cache-analysis/`。
只读原缓存，没有修改它，也没有对断言打补丁。

## 3. 壁纸失败与 GPU 准备未运行是另外两项明确事实

本轮 `kernel.development-current.txt` 的 Metal 覆盖状态已从旧轮 4502
变成 `status=0 plugin=15861248 turnip=0`，因此覆盖挂载修复确实生效。
Route 3 的 turnip=0 是该后端设计，不能作为缺文件错误。

但是 `SBRendererService-current.txt` 仍两次报告：

```text
Failed to obtain default Metal device
No Metal renderer available.
Fail: Software renderer is unsupported
```

PID 280/430 的 SIGABRT 报告落在 NeutrinoCore
`NUDevice_iOS::_newRendererWithCIContextOptions`；Mercury 两次报告
`WallpaperCoordinatorError.unavailable`。挂载插件不等于获得 MTLDevice。
目前 CPU presenter 注册的 accelerator 显式不发布 Metal 驱动属性，
也没有真实 GPU runtime，不能靠设置名称来补足硬件执行能力。

GPU 新入口本轮只有：

```text
NX721J GPU preparation refused; CPU presenter retained
```

没有 queued、waiting、delay elapsed 或 result。核对链接内核
`_PE_builtin_boot_args`（`0xfffffff00ba666b8`）实际字节含：

```text
houji_native_root=1 zorn26_root=1 zorn26_installed_root_trial=1
```

完整串前面还有两个 debug 参数和 epoch，已存入 `linked-builtin.json`，
主机复现使用链接内核中的完整串。实际 XNU `PE_parse_boot_argn` 在命令行缺项时继续查内建参数，新入口
将查到旧 root 参数的“存在”直接视为冲突，因此拒绝。主机用原 C 参数
解析器执行本轮完整参数，再调用实际准入函数，ASan/UBSan 通过并复现：
`selected=1 builtin-root-present=1 root=1 owned-clocks=1 admission=refused`。
证据在 `admission-reproduction.json/.log`。不能通过删除原根引导参数
或放松检查直接修复；应先处理真实 root/GPU 所有者及调用顺序的兼容。

## 4. houji iOS 27 到底修了什么

参考本地 `references/UniXNU-houji-ios27`，固定 revision
`7f433e5a8970d2574690cf55258914679d0a9b35`。其中交接文档里的旧任务指令
是另一项目的历史工作记录，不是本机新的操作授权。

| 阶段 | houji 的实际修复及证据 | 本机对照 |
| --- | --- | --- |
| r63 显示点亮 | 接 NativeLegacyDisplay/GOP、正确 iOS 27 ABI、unit-scale=3、vsync 定时器，CPU 拷贝输出 | 本机有独立 iOS 26 MiniIOMobileFramebuffer 路径，不能照搬 iOS 27 vtable/类布局 |
| r66 越过升级页 | 写已完成 Setup/迁移配置；单做后 SpringBoard 仍不接管显示 | 本轮紫色向导配置 SetupDone/SetupFinishedAllSteps 已为真，日志另有 required reason: activation；重复写相同键不解决合成崩溃 |
| r67 锁屏显示 | `6ef01d7` 补 AppleKeyStore 事件/状态服务；`ea38a62` 记录锁屏实机结果 | 本机 AppleKeyStore 路径/open 成功，liveactivitiesd 111 激活 sessionservices，chronod/SpringBoard 已连接；未出现该缺服务症状 |
| r68/r69 输入 | 实际 HID Menu/Home，延时覆盖锁屏就绪；后续触摸和按键验证 | 本轮三次 Home 已到系统进程，前两次之后合成进程主动 abort |
| r86 再次黑屏 | AppSync 替换进程被 AMFI Launch Constraint Violation 在 exec 时 SIGKILL；单变量 no-lc=1 后桌面恢复，`acb512c` 和文档 223–227 行记录实机/新 run | 本机没有检出该 Launch Constraint 行；backboardd 是运行中在 QuartzCore 自发 SIGABRT，不能把 no-lc 当作同因修复 |

houji 的 CPU 显示路径确实能进入桌面，完整 GPU 轮仍列为后续工作。
因此，先前把“GPU 未接通”当作所有黑屏的唯一解释不准确。当前应把
**合成进程 surface 断言**与**依赖 Metal 的壁纸失败**分别定位和验收。

原始参考：`docs/handoff-2026-11-25.md` 第 35–46 行、
`docs/p11-crumb1-2026-11-30.md` 第 208–234 行及 `board.toml` 显示参数。

## 5. 已排除与尚未解决

已确认：8 核在线、用户态运行、Home 有真实目的进程、Metal 挂载成功。
Data 仍约 1.99 GiB 可用，本轮没有找到图形进程因 ENOSPC/内存不足被
终止的证据；两个合成退出的明确原因均为上述断言。

仍有 Setup PID 457 的 20 秒 process-launch watchdog（应用 CPU 仅
0.038 秒），属于后续前台进程启动失败；不能替代先发生的 backboardd
崩溃原因。触控累计 frames=126、errors=171，仍不稳定，但 Home 已绕过
物理触控到达系统，触控错误不能单独解释同一 QuartzCore 断言。

下一步的直接目标是修复/验证 CPU 合成路径的 surface 生命周期与异步
图层登记，先做到 Home 之后 backboardd 不崩、SpringBoard 不被连带重启。
同时修复 GPU 准备入口的内建参数/所有者冲突，取得真实准备阶段结果；
真实 Metal 设备与壁纸属于后续单独验收。不能靠吞掉断言、盲加 no-lc、
重置 Data 或再次调整 Home 延时声称黑屏已解决。

本轮只读采集、离线复核和主机复现，未启动手机、刷写分区或修改手机配置。

后续修复候选已沿原系统支持的非异步合成路径落地：仅给 backboardd
设置 `CA_DISABLE_ASYNCHRONOUS=1`，保留原 surface 断言与所有 Apple
二进制，先隔离当前崩溃链。构建和独立审计通过，尚未实机验证，详见
`SURFACE-SYNC-REPAIR-23G90.md`。
