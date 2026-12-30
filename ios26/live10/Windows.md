# NX721J Windows V3 + RAM10 CDC 离线采集

使用之前完成 V3 配对的同一台 Windows x64 和同一个账户。保留原 V3 文件夹和用户配置。关闭旧桥接窗口，完整解压本包到新目录，双击 START.cmd。需要现有 Python 3.12 或 3.13 x64。脚本通过随包 wheels 安装依赖，不联网。若提示未找到旧配对，请检查 Windows 用户，不要清除配置。

看到 RAM10 CDC 和 BOOT ENABLED 后可以等待 Mac 临时引导。启动本程序本身不会引导手机，也不会自动重复引导。只有本轮镜像摘要匹配、独立回读成功且收到一次有效的 boot 请求，才自动等待本轮唯一的 USB 虚拟串口。数据线一直插在 Windows，不要改插 Mac，不要同时打开其他串口软件。

日志位于 %LOCALAPPDATA%\NX721J-LAN-V3\logs\本轮标识。cdc.raw 是原始串口数据，frames.jsonl 是逐帧记录，summary.json 是结束回执。Mac 通过原有固定主机密钥的 SSH 连接按偏移只读拉取。Mac 关闭查看器不会影响 Windows 采集，重新打开可补读。关闭本程序会中止采集。停止后可重新启动程序读取已存档的数据，不能保证重新连接手机串口。

waiting 表示等待枚举，connected 表示已打开匹配的串口，receiving 表示首包标识及校验通过。closed 是正常收尾，loss 表示源端有丢弃，incomplete 或 error 需要保留现有日志并回收诊断窗口。超过 360 秒找不到端口会报 timeout。没有收到串口数据不代表系统没有启动。不会自动刷写、重启或清除已尝试记录。

RAM10 包按新镜像摘要及标识匹配。等待时，no matching VID/PID COM port 表示没看到对应串口，identity mismatch 表示轮次不符，COM open failed 表示识别到端口但无法打开。不能仅凭 COM 列表断定 USB 总线上没有任何设备。

RAM10 在清理串口缓冲区后才拉起 DTR。若首包缺失，保留残片，等待下一个本轮完整校验帧。first_frame=0 且 skipped=0 才表明从头开始接收。
