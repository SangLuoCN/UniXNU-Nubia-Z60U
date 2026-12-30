# 同为 SM8650，NX721J 为何仍黑底

## 判断

后续新会话已发现 backboardd 的 QuartzCore surface 列表断言，并确认
GPU 准备入口被内建 root 参数挡住。houji iOS 27 有不依赖完整 GPU 的
CPU 桌面成功记录，因此本文件的 Metal 缺口只能解释依赖 Metal 的
渲染失败，不能当作所有黑屏的唯一原因。详细更新见
`IRQFIX-BLACK-HOUJI-ANALYSIS-23G90.md`。

K80参考README标识SM8650-AB，本机归档DT标识Adreno750v2、chipid
0x43051401。共享CPU/GPU驱动具有直接参考价值。现在的黑底不能用
“硬件型号不同”概括，主要缺口是当前NX721J候选没有接通实际Metal链路。

## 构建事实

1. package26.py 的实际ARGS选择 zorn26_cpu_presenter=1 和
   zorn26_software_accelerator=2，没有选中完整GPU启动所需的路径。
2. MiniIOMobileFramebuffer.cpp的CPU工厂调用
   publishAccelerator(&provider,false)，显式不开放Metal属性。
   IOAcceleratorES实例存在不等于GPU初始化，也不等于MTLDevice可用。
3. board26.py已保留大量K80 GPU板级对象；target_assets26.py已将NX721J
   GMU/SQE/AQE/ZAP输入及摘要接入对应对象，并保留PAS认证接口。
   这些是编译与输入集成，没有本轮GMU/HFI、提交/fence、像素验收。
4. native-metal-r3/trust.json明确architecture为
   Route 3 NativeMetal (Zero m2v, Zero Vulkan/Turnip)，plugin_bytes=15861248，
   turnip_bytes=0。因此本轮turnip=0是正常架构选择。此前将其与Metal缺失
   并列而未解释会误导，这里纠正；不能为消除这个0而混入另一后端。
5. 同轮kernel日志metal overlay status=4502，是ZornMetalMount26.inc中
   mount返回ENOENT的4500+errno，说明运行时插件覆盖挂载失败。
   尚未逐级取证是哪个路径缺失；不能直接认定某个目录不存在，更不能
   只修目录就宣称GPU已正常。

## 固件异同

HOST-23G90.md记录：GMU和AQE与锁定K80输入摘要相同；SQE本机85364字节，
K80为85300；ZAP整包及认证元数据不同，代码段CRC相同。说明可以复用
大量实现，但必须继续使用本机固件、摘要和真实认证，不能改成K80文件
或关闭校验。SCM compatible归档只声明qcom,scm，部分K80消费者检查
qcom,scm-v1.1；这是要核对原生接口的差异，不是直接添加兼容串的依据。

## 本轮运行证据

boot UUID 10EB0C2E-54A9-4F73-8676-3CB34EB1322C：

- MercuryPosterExtension: WallpaperCoordinatorError.unavailable。
- SBRendererService: Failed to obtain default Metal device；
  No Metal renderer available；Fail: Software renderer is unsupported。
- SIGABRT报告定位到NeutrinoCore NUDevice_iOS创建renderer，调用链包括
  PhotoImaging的parallax color analysis。
- Home在Setup注册前发送，BackBoard destinations为none，属于另一个输入
  故障。Home修复不提供壁纸所需的Metal能力。

## 修复顺序及验收

A. 保留当前可启动CPU基线、Data、根卷验证和存储范围，另设NX721J GPU
   集成候选。首先审计现有Route3用户态插件与内核user-client接口是否
   匹配，不能混用K80历史Metal2Vulkan/Turnip与当前NativeMetal路由。
B. 对照本机资源接通K80已验证GPU启动链：资源/电源/时钟、SMMU、真实
   ZAP认证、GMU/HFI、CP初始化。保留各步骤真实失败返回，不直接批量
   添加K80整条boot-args。必须从本机日志识别第一个失败步骤。
C. 同一内核候选用已知图像任务验证提交、fence及像素读回。固件编入、
   GPU上电、构造对象均不等于完成此项。
D. 核对只读根上插件目标路径、覆盖挂载及文件回读；仍保留系统签名与
   TrustCache核对。修复ENOENT并使MTLCreateSystemDefaultDevice取得真实
   可用设备。属性发布必须与后端就绪绑定，不能先伪造Metal支持。
E. 先单进程验证纹理/简单绘制/完成回调/IOSurface导入，再让BackBoard、
   SpringBoard、PosterBoard、Mercury和SBRendererService使用同一ABI后端。
   参考K80 r245的poster客户端接入，以及K90的PNG/压缩快照、MSAA、SDF
   修复，只有出现对应报错才移植相应兼容处理。
F. 验收Home确实有路由、进入桌面、壁纸有实际像素、渲染服务不再因
   缺Metal崩溃；最后验证触控四角、上滑和抬起。

GPU未就绪时也可以另做静态图CPU兼容路径，但需实际覆盖当前Neutrino/
动态poster需求；单纯把背景清成颜色或忽略assert不算图形修复。

## 当前状态

home-touch2只修输入时机和触控坏帧恢复；未包含上述完整GPU集成，未引导。
本次为源码/构建/日志审计，没有声称完成黑底修复，也没有操作手机GPU。
