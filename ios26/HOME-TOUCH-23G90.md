# NX721J iOS 26 Home 与 Berlin-D 触控候选

## 范围及依据

接续 `TOUCH-GPIO-23G90.md` 的采集和触控候选。用户指定参考
NX729J/NX769J 处理 Press Home，并确认 NX769J 与 Z60U 使用同款触控。
此前同一新启动会话已经使用 iPhone18,1，壁纸 order 异常消失，但
BackBoard 仍未发现触控服务。K80 按键描述符声明 Consumer Menu，
实际物理按键读取只产生 Power/Volume，所以这版将 Home 与触控分开。

参考源码：

- `UniXNU-nx769j/package/hid/SweetHID.cpp`：Consumer Menu（0x0c/0x40），
  100ms 按下/抬起；其 sweethidtest 注释明确用于 Setup Hello。
- `Celebrative-NX729J/package/HidInputProbe.cpp`：显式启用、延时及有限次数。
- `UniXNU-nx769j/package/touch/GoodixBus.cpp`、`GoodixTouch.cpp`：
  Berlin-D/GT9916R、GPIO SPI、0x10000 握手、版本和 IC info、IRQ 轮询。

## 实现

`NX721JHome26.inc` 通过独立的 Consumer Control IOHIDEventService
发送普通 Home 输入，使用现有 iOS26 IOHIDEvent/IOHIDEventService ABI。
由本候选的板级启动回调启动，独立于触控探测是否成功。
默认服务注册后等待 60 秒，按下一次，100ms 后抬起，不循环重复。
即使按下返回错误也尝试抬起；任一派发错误即停止后续尝试。

可用参数：`nx721j-home-count=0` 禁用；count 上限 3；delay 为
10–600 秒；interval 为 5–120 秒。默认 count=1、delay=60、interval=30。
这是编入显式 Home/touch 候选的测试策略，原始基线对象不变。
延时只提供启动缓冲，不证明锁屏或 Setup 已就绪。
日志 `NX721J HOME registered/pulse` 只证明注册或派发调用返回，
不能代替 BackBoard/SpringBoard 收到事件、界面推进的证据。

触控沿用已有 NX769J 总线适配，补齐真实启动、上电、握手、协议读取和
HID 服务发布。协议解析检查版本、IC info、校验和、坐标及 0–10 指；
支持按下、移动、抬起，沿用 iOS26 已有边缘手势标志。
同款触控不代表整板参数可照搬：本机 Recovery DT 确认 L12B 1.8V，
AVDD GPIO28、reset161、IRQ162、SPI48–51，原始范围17856×39680。
当前显示缩放整幅逻辑画面，故归一化整屏，不复制 NX769J 居中裁剪偏移。
不上传触控固件，不烧写配置，不关闭共享 L12B。

## 构建

内置盘执行：

```sh
.local-build/venv/bin/python3 -B -u references/Z60U-26.6.2/ios26/build_touch_gpio26.py \
  --work .local-build/nx26/r10-migration1/home-touch1/build4 \
  --output .local-build/nx26/r10-migration1/home-touch1/NX721J-23G90-R10-home-touch1
```

Home 与触控合并编入同一板级对象槽位，保持原有链接分组数量校验；
未放宽链接契约。首次编译发现缺少 IOHIDEvent 完整类型头，已补充 include。
具体成品摘要和验证结果见该目录 checks 与 SHA256SUMS；测试结果仅在
完成之后记录。旧 touch-gpio1 目录为历史候选，其摘要不适用于这版。

## 实机验收

尚未授权或执行本轮手机引导。需要确认本轮可使用手机且无其他任务占用，
再按 AGENTS.md 的 Windows 协议3通道进行一次临时引导并保存完整回执。

分别验收：Home 服务被 BackBoard 打开、Home down/up 到达 SpringBoard、
Press Home 页面响应；触控握手、HID 服务、frames 随点击增长；四角、
底部上滑、多指和抬起。若 Home 已收到但界面不动，继续查该启动会话
的 Setup/锁屏及合成状态，不能将输入派发成功等同于进入桌面。

## 本轮主机结果

Home 策略边界、按下/等待/抬起顺序、按下失败仍抬起的策略测试通过
ASan/UBSan；Goodix 0–10 指、拆帧、抬起、校验失败、越界和 ACK 失败
测试通过。GPIO-SPI/RPMh 寄存器仿真和 UI 身份回归通过。
合并对象 arm64e 编译通过，1590 对象完整链接，未定义符号为0。
8 GiB 加载模拟、根卷/TrustCache 和链接契约、V3 完整载荷独立解包
均通过。

成品 boot.img 为 33,644,544 字节，SHA-256：
`c1a3b7b664c73cf82af260b58e4a97b7ba43f9e9a46e1a063dcc6a7f71300be4`。
尚未执行实机引导，不宣称已进入桌面或触控可用。
