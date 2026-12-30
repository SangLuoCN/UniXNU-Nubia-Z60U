# NX721J NativeMetal 装载修复与实机 GPU 补采

## 已修代码

`NX721JMetalMount26.inc` 从已构建的固定K80装载源码分离，不修改参考仓库。
原装载源码SHA-256固定为70d950942f446ff5b32d82554f11ecdc5e5ef70a76af8cdb24ce0617f594db4c。

- 本地部署根镜像只读挂载确认：/System/Library/Extensions 存在，
  NativeAdrenoMetal.bundle不存在。旧装载器直接向后者bind挂载，导致ENOENT。
- 在RAM文件系统中创建完整bundle。若原bundle目录存在则仍直接绑定；
  只有查找明确返回ENOENT才向Extensions添加只读联合视图。权限、I/O、
  符号链接循环等错误不走回退。没有向OS/SystemOS写入目录或文件。
- 父目录联合视图路径在挂载前保留原AGXMetalG18P.bundle/Info.plist的
  vnode，挂载后核对仍解析到同一原vnode，防止把其他系统扩展遮掉。
  该行为仍需设备VFS验收；主机模型不等于设备挂载成功。
- Route3的Turnip长度为0时不再查找该文件；非空的旧后端仍检查它。
- 从最终公开路径逐字节读回原签名插件、Info.plist、CodeResources、
  gpu-build.json和嵌入poster库；文件长度、短读、错误和字节不一致均失败。
  原代码签名、TrustCache、根卷摘要和UUID保持，未开放软件accelerator的
  Metal属性，也未新增GPU MMIO、时钟或电源写入。

`metal_mount26.py`/`build_metal_mount26.py`将本次修复接入显式构建模式。
trial/audit要求对应metal-mount receipt，普通候选拒绝混入新对象。
原kern_exec对象逐字节复编比对后才编译新代码，没有修改原baseline对象。

## 验证及成品

- `test_metal_mount26.c`：既有/缺失目标选择；权限、I/O、循环、类型及
  分配错误拒绝；Route3与旧Turnip文件清单选择，ASan/UBSan通过。
- `test_metal_readback26.py`执行实际生产核验函数，替换vnode边界，覆盖
  三段读取、错误字节、长度变化、缺少attr、短读、open/read/close错误。
- 1590对象arm64e完整链接、0未定义符号、原对象逐字节基线、8GiB加载
  模拟、启动载荷独立解包及原根卷/信任输入核对全部通过。

构建命令：

```sh
.local-build/venv/bin/python3 -B -u references/Z60U-26.6.2/ios26/build_metal_mount26.py \
  --work .local-build/nx26/r10-migration1/metal-mount1/build2 \
  --output .local-build/nx26/r10-migration1/metal-mount1/NX721J-23G90-R10-metal-mount2
```

boot.img SHA-256：
`0bebcbd631c0883716f588a78084e5ccc6d54dff7d8bee4ec247361e0438bb21`。
尚未实机引导。这是装载子系统修复候选，不是完整GPU/黑屏修复验收。

## 本次实机采集

用户明确授权Mac直连采集后，取得当前Recovery导出的852828字节完整FDT，
已用dtc解码，原件保存在`.local-build/nx26/gpu-live-20261230/live.dtb`。
采集前后Data分区write/discard计数一致，没有挂载手机分区、读取物理寄存器、
重启或引导。原始GPU sysfs和debugfs统计在Recovery不可用，如实保留空结果，
不以此认定iOS的GPU电源状态。目录tar导出只返回填充块，未作为有效证据；
完整原始FDT才是硬件拓扑依据。

确认Adreno750v2、chipid0x43051401，以及SCM compatible同时包含
qcom,scm-v1.1和qcom,scm。此前基础固件DT只有qcom,scm的记录不能代替这份
实际选中树。GCC实际Linux phandle为0x2e，GPUCC为0x4d；K80部分ICC
消费者固定检查Linux来源GCC phandle0x2c。后续需适配真实来源描述，
不能把原生ADT phandle和Linux来源phandle混为一谈。

## 仍需完成的GPU集成

`gpu_preflight26.py`核对当前XNU交接树，实际缺少GPUCC、GCC、RSC、
CommandDB、GPU QTB/SMMU、kgsl context bank、GPU bus source共7项路径，
SCM描述也未包含当前实机树已确认的1.1接口。已有插件源支持
ZornGen7AppIoService26直接ABI1/2查询，不是必须安装Turnip。

另外，K80 RootPlatform/GPU creator依附其原生UFS root和CDC/checkpoint
流程；当前NX721J启动使用另一条已验证rootdev=md0路径，没有创建这个GPU
owner。直接加GPU参数仍无法通过资源准备，且不能引入K80旧存储记录位置。

这些是已明确定位的后续工程缺口。当前修复没有伪造缺失provider、SCM
版本、Metal属性或GPU完成结果，也没有自动发起新手机试验。完整黑底修复
仍需要本机GPU资源树、独立启动所有者与真实提交/像素回读的集成及实测。
