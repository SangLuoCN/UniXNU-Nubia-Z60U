# Home 后黑屏的同步合成兼容修复候选

## 修复依据

boot `30B72D5B-A956-40D9-B453-D853949BC972` 的两个 backboardd 崩溃
均发生在 Home 已送达 SpringBoard 后约 0.51/0.59 秒。主显示线程调用
`CA::OGL::AsynchronousNode::retain_surface` → `Context::push_surface`
时触发 `ogl-context.cpp:1186 / found != slist->end ()`，随后 SpringBoard
因 backboardd respawn 被终止。详见 `IRQFIX-BLACK-HOUJI-ANALYSIS-23G90.md`。

继续对原始 23G90 缓存只读核对发现：

- 缓存 UUID `46e741b70e753f19a3080464f4140b00`；QuartzCore UUID
  `8f1e0b3fadd63710a790009333597ab4`，均与本轮崩溃报告一致。
- 原生 `debug_option_env_vars` 表第 61 项为 `CA_DISABLE_ASYNCHRONOUS`。
- 原生 `init_debug` 通过 `CADefaultsGetFloat` 读取环境变量，写入
  `ca_debug_options[61]`。读取函数先查环境变量，未设置才查偏好。
- `CA::Render::LayerHost` 解码器在该项为 1 时清除渲染标志 `0x400`，
  不再将该 layer host 标为异步渲染。这是原系统内置的非异步路径，
  不是在出错位置跳过一致性检查。
- `push_surface` 的原始断言字节与字符串保持不变。

修复候选添加唯一配置：

```text
exec_env=backboardd:CA_DISABLE_ASYNCHRONOUS=1
```

已有 XNU `exec_env` 路径在 exec 复制环境时按完整进程文件名匹配，
因此只影响 backboardd，在其 QuartzCore 初始化前设置变量，重启后的
backboardd 也会再次取得该变量。预期运行日志：

```text
exec: backboardd gets CA_DISABLE_ASYNCHRONOUS=1 (exec_env)
```

## 为什么先用这个候选

此处的 surface 是 CA::OGL 的内部渲染对象，仅凭断言不能认定内核
MiniIOSurface 已提前释放像素。没有足够证据时更改 kernel retain/release
或返回成功，会掩盖问题或引入新的生命周期错误。

本候选对已进入用户态的 irqfix1 基线仅改变上述环境配置，并生成每次
打包所需的新随机输入。内核、固件、PID 1、TrustCache、已安装根卷、
Home/触控及 GPU 准备入口均保持基线。没有修改 Apple 二进制或系统
缓存、手机 Data、launchd 缓存或系统安全策略。

GPU 入口受内建 root 参数阻挡的独立问题保留在记录中；本候选仍预期
它拒绝准备。先单独验证显示合成，避免一次同时改变 GPU 准备时序而
无法归因。此策略不会提供 Metal，动态壁纸仍可能缺失。

## 代码与验证

- `surface_sync26.py`：从部署用根镜像只读挂载原缓存，重查上述 UUID、
  选项表条目、初始化指令、LayerHost 标记清除分支及原断言。
- `package26.py`、`trial26.py`、`audit_trial26.py`：显式 `surface_sync`
  profile。旧 profile 不接受这项参数；独立审计核对镜像内实际菜单。
- `build-nx721j-payload.py`：仅为这一条完整 exec_env 参数添加精确例外，
  未放宽通用参数语法；其他进程、其他变量、追加变量均不在例外中。
- `test_surface_sync26.py`：执行实际 XNU exec_env 代码块，覆盖完整进程
  名匹配、默认无规则、名称前后缀不匹配、环境空间不足、写入失败。
  ASan/UBSan 通过。还验证旧 profile 拒绝新参数，任意进程/变量规则拒绝。
- `build_surface_sync26.py`：固定从已消费且产生上述崩溃的 irqfix1 内核
  构建全新单次候选；检查所有非 ADT 的载荷成员保持摘要相同，根卷与
  信任输入一致，新参数是相对基线的唯一配置增量。

构建使用项目现有 `.local-build/venv/bin/python3`，其内有完整的
EFI/模拟器验证依赖。候选仍经过原始解析器、8 GiB 加载模拟和独立
V3 回读审计，不能用主机测试代替实机画面验收。

## 实机验收

首先确认每个新 backboardd 都记录上述 exec_env 行；等待 Home 后，
两次相同的 surface 断言应不再出现，backboardd PID 和 SpringBoard
PID 保持连续，界面可继续处理输入。若仍崩，按新调用栈继续定位，
不能直接吞掉断言。即便合成稳定，也需分别验收桌面、Setup 和壁纸。

本修复目前是构建与主机验证候选，尚未实机引导，不宣称黑屏已经消失。

成品：
`.local-build/nx26/r10-migration1/surface-sync1/NX721J-23G90-R10-surface-sync1/boot/boot.img`。
33652736 字节，SHA-256：
`c3da6803d384ad7000359e914b2bf86ff16300394c21b19406b06a4c77531123`。
