# NX721J · 23G90 · RAM5 实时日志

本轮保留 RAM4 的桌面路径，新加独立 USB CDC 串口和电脑端收取工具。主机检查已通过，尚未上机。手机在测试期间始终连接 Windows，Mac 从 Windows 取回数据。

## 上机准备

1. 将 [Windows 离线包](/Users/zyy/Documents/ChatGPT/Z60U-IOS/.local-build/nx26/r10-migration1/iphone-display1/NX721J-23G90-R10-Live-RAM5-1/NX721J-LAN-V3-RAM5.zip) 放到原来已配对的 Windows 电脑。使用原账户，关闭旧桥接窗口，完整解压到新目录，双击 START.cmd。Python 3.12 或 3.13 x64 的依赖已随包提供。保留旧目录、原配对、已尝试记录和同一主机密钥。新程序需要原 Windows 用户的 DPAPI 配置。
2. 确认窗口包含 NX721J LAN V3 + RAM5 CDC 和 BOOT ENABLED。电脑通过原配对方式连接。Mac 双击 [查看实时日志.command](/Users/zyy/Documents/ChatGPT/Z60U-IOS/.local-build/nx26/r10-migration1/iphone-display1/NX721J-23G90-R10-Live-RAM5-1/Mac-Live/查看实时日志.command) 即可等待。查看器可在 USB 启动前打开，也可稍后补读。打开任一程序都不会自动启动手机。
3. 本轮收到明确临时引导指令后，按项目规定走现有 Mac V3 connect.py。先核对 status 中 protocol=3、armed=true、cdc_version=5、cdc_state=idle，cdc_boot 和 cdc_trial 必须匹配本包。确认设备序列号检查通过、pineapple、is-userspace=no、unlocked=yes、无人占用。上传 → 独立回读 → 核验同一摘要 → 一次 fastboot boot → 查询状态并留回执。旧版桥接缺少 cdc_version，不能代替本轮采集器。超时或回执不明仅查询，不重复引导。
4. Windows 在引导命令前启动监听，最多等待 360 秒。第一次连接可能需要系统识别虚拟 COM 口。不要改插 Mac，不要用其他串口程序抢占。接收期间 Mac 可断开并重新双击查看，Windows 端继续保留本轮记录。

| 窗口状态 | 含义 |
|---|---|
| idle | 采集器可用，尚未发起本轮引导 |
| waiting | 已等待匹配的 COM 口 |
| connected | 唯一匹配端口已打开，已要求 DTR |
| receiving | 首包完整试验 ID、长度和 CRC 均有效 |
| closed | 收到 CDC 结束标记，串口事件无源端丢弃 |
| archived | 桥接重开后读取留存文件，完整性由查看器核验 |
| loss、incomplete、timeout、error | 保留已到达的前缀，查看丢弃数或故障信息，必要时回 Recovery |

## 文件和范围

- Windows 目录为 `%LOCALAPPDATA%\NX721J-LAN-V3\logs\a6ed78f0e6314c68d3f21716f332b724`。Mac 默认使用工作区内 `.local-build/nx26/live-captures/a6ed78f0e6314c68d3f21716f332b724`。两端分别保存 cdc.raw、frames.jsonl 和 summary.json。Mac 终端显示重点事件。用 view5.py --all 显示全部事件，--once 单次追到当前尾部，--replay 后接本轮 cdc.raw 路径可离线回放。
- 观察启动阶段、SpringBoard 和 PosterBoard 生命周期、GPU 准备、Metal 挂载、主屏快照使用与重写、帧间隔分布、慢帧、内存覆盖与读写。显示写入速率包含静止时间，不能等同于手势 FPS。没有导出完整 iOS 统一日志、应用内容或 IPS 文件。
- 只读端点仅允许按本轮 SHA-256 和字节偏移接收一个固定文件，每次上限 32 KiB。不提供文件路径、shell、SFTP、端口转发或远程安装。Mac 独立验证原始文件 SHA-256、轮次、帧号、事件顺序和 CRC。Ctrl+C 只退出 Mac 查看器。Windows 必须持续运行，重启桥接可回放已有数据，不能重新引导已尝试镜像。

## 内核与故障回收

- 参考 K80 的 ZornUsbCdc26、ZornUsbCdcProbe26、Stream201 与 Late270。签名根卷检查后另起线程，先读取控制器身份、供电、时钟、设备模式、停机和现有 SMMU 路由，不满足条件则退出。保留原有 K80 DMA 资格检查及完成门控，不走旧 GPU 触控启动链。Windows 按 VID 1209、PID 0001、本轮 NX5 加大写试验 ID 确认唯一端口，115200 8N1。主机不会发送串口数据命令。
- NXLIVE05 帧由 64 字节头和最多 94 条 32 字节事件组成。独立 4096 条环形缓存，拥塞和溢出可见。按秒发送，空闲约 5 秒心跳，桌面每约 5 秒采样。控制器启动后约 1790 秒开始收尾，1800 秒截止。不会因采集截止自动重启。若拔线、总线复位、串口异常或系统提前退出，无法保证完整尾包和同次 USB 热重连。
- 原 RAM4 数据卷视图和 1280 MiB 临时覆盖限制不变，硬件 Data 写入及同步回调仍拒绝。只为本轮故障追踪使用新的 512 个 4 KiB 块，相对 LBA 14947328，绝对 LBA 122172160。先检查空白，约 295 秒封尾。桌面样本、启动关键事件、普通事件与文件事件独立限额，原始窗口封尾后 CDC 仍可采集。保留区 1A2 记录硬件预检，1A4 记录配置与 DTR，1A3 记录退出。主机收到数据才算成功。USB 不工作时仍可使用 collect_ram_trace26.py 和 read_trace26.py --revision RAM5 回收。
- 实机验收先看桌面能否进入，串口是否收到本轮首包。再看翻页、设置滚动、控制中心和静置期间的统计变化，检查超过 5 分钟后是否仍有新样本。首次建议将现有保留区同时间段与 CDC 记录交叉检查。USB 未枚举或 5 分钟内提前退出时，保留 Windows 文件，避免重试同一份镜像。

## 检查结果

[镜像回读](/Users/zyy/Documents/ChatGPT/Z60U-IOS/.local-build/nx26/r10-migration1/iphone-display1/NX721J-23G90-R10-Live-RAM5-1/checks/resume-readback.json)确认与 RAM4 启动参数和已安装 Data 驱动一致，设备树仅更换启动随机熵，根卷、固件和信任缓存不变。[传输测试](/Users/zyy/Documents/ChatGPT/Z60U-IOS/.local-build/nx26/r10-migration1/iphone-display1/NX721J-23G90-R10-Live-RAM5-1/checks/end.log)在主机用内核同源 C++ 编码器与 K80 流控代码回放 6814 条模拟事件，测试分片、忙状态、溢出、截断、坏 CRC、错误轮次、缺帧及恢复读取。真实 SSH 仅连接本机回环，Fastboot 和 COM 用模拟设备。Windows 驱动识别、DWC3 枚举、传输稳定性与性能影响仍待实机验证。

镜像 SHA-256 为 `cc012be44b65356bc4c61d7ea24c14b298f967e0c7bcaf87aa0f044026e78cbb`。
