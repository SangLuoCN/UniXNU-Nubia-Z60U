# NX721J 黑底只剩文字：参考项目对照

后续已按用户指定核对 houji iOS 27，并取得中断修复候选的新会话日志。
本机本轮直接故障为 backboardd surface 断言，并非已证实的缺 KeyStore
或 Launch Constraint 拦杀。新结论及 houji r67/r86 的具体差异见
`IRQFIX-BLACK-HOUJI-ANALYSIS-23G90.md`；下文保留为前轮取证历史。

本分析基于本地参考源码、移植记录和既有 ui-identity1 采集，不是刚刚
Home/touch 候选的日志。新候选只确认 Windows fastboot boot 成功，
尚无新的屏幕及运行日志验收。设备日志时钟为12月20日，采集日期为
12月29日；用启动UUID C3A1630B-41DC-4B91-9CE7-192048100178 区分会话。

## 1. 最接近的 NX769J 实测

`references/UniXNU-nx769j/docs/DEVICE-EVIDENCE.md:147–166`：

- 先接 SweetSurface/AppleCLCD，BackBoard 可以打开显示设备，但
  SpringBoard 每约15秒 SIGTRAP；报错 FBSDisplayMode scale=0。
- 改成1125×2436逻辑画布仍无效。查明 scale 来源为 ADT
  /chosen/display-scale；设置3和rotation=0后，BackBoard 创建 BGRA
  surface、Apple 标志真正上屏。不是单改面板分辨率修好。
- 512MiB内存导致大量jetsam；调整内存映射后此问题消失。
- 随后仍出现“黑屏，只剩状态栏和Home指示条”。读回 Setup 因20秒
  scene-create watchdog被终止，当时单核100%忙。wifimac那轮没有
  隔离MAC地址的作用，不能声称改MAC修复黑屏。
- 使用已完成Setup的测试Data种子后，显示日期、时钟、相机和Home条，
  壁纸又经过一分钟才从黑/白变成蓝色渐变。该记录属于iOS16。
- gpu2轮启用GMU/GX后出现缺壁纸、黑色停顿，但当时仍为CPU渲染，
  记录明确没有隔离因果；不能将“GPU上电”当成黑屏修复。

源码 `package/display/DisplayBoard.cpp` 的GPU hooks返回0，每帧CPU
拷贝；`SweetFramebuffer.cpp` 按swap图层取surface、校验格式/stride/
范围、复制并按逻辑画布映射面板。记录中的锁屏成功不依赖完整Metal。

本机已确认scale3及1125×2436显示，原未知机型也已修正；Data已有
SetupDone/SetupFinishedAllSteps，Setup日志也有真实window/scene创建。
不能照搬改scale或重建Data为修复。仍需查当前scene后续是否成功提交。

## 2. K90 iOS26：壁纸黑、文字可见的直接案例

`hackios-redmi-k90-annibale/docs/analysis/2026-10-31-mercury-wallpaper.md`
记录了逐层修复和bo37/bo45实测：

| 原因 | 如何辨认 | 修复 |
| --- | --- | --- |
| MercuryPosterExtension未取得Metal设备 | 扩展不绘制，背景黑 | 为该进程接入真实Metal设备登记 |
| AIR/ASTC/纹理绑定/blit功能缺失 | coordinator或pipeline创建失败 | 补齐实际调用的着色器与驱动接口 |
| ATX快照提交被拒 | CompressedImage port is MACH_PORT_NULL，整个commit序列化失败 | 将海报快照格式改成PNG；bo35起该错误消失 |
| 4×MSAA的resolve目标全零 | 读取完成输出，颜色和alpha均0 | 该移植采用单采样兼容路径；bo37壁纸上屏 |
| iOS26玻璃时钟缺失 | 日期可见，时钟SDF输入为空 | 修复mip级附件、不同尺寸附件及AIR局部指针槽；bo45时钟显示 |

其关键方法是沿“扩展输出→快照提交→BackBoard导入→最终绘制”逐级取证，
不因状态栏可见就判定整个图形栈正常。PNG、单采样是该项目的兼容修复，
不能在没有对应故障证据时批量套用；本机尚未证实ATX或MSAA同因。

## 3. NX729J：surface和呈现时序

`references/Celebrative-NX729J/porting.toml` display/gpu区与
`package/LegacyDisplayProbe.cpp`：

- 使用原IOSurfaceRoot工厂创建默认BGRA surface，校验分配和几何，
  交给对应版本IOMobileFramebuffer family。接口、类布局与系统版本绑定。
- 已记录的direct scanout修复是等GPU真正写完该帧的fence再flip，
  内容变化计数从808降至2；这是闪烁/未完成帧的证据，不是本机根因。
- 8位BGRA与half-float路径必须区分。ca-fb-8bit相关macOS27.3配置
  当时明确未上机，不能作为本机iOS26的已验证处方。
- 旧legacy builder明确拒绝arm64e/iOS26，不能照搬iOS17/27对象ABI。

## 4. 本机当前证据和缺口

现有启动参数明确选择zorn26_cpu_presenter=1和
zorn26_software_accelerator=2。GenericARMPE先注册MiniIOSurface及相关
基础服务；MiniIOMobileFramebuffer选择无Metal属性的软件accelerator。
因此CPU显示服务正常注册不代表iOS26所有特效和壁纸具备渲染能力。

既有新会话BackBoard日志第14124行明确报告：
`Failed to initialize Metal or OpenGLES contexts!`
后续仍有render server和界面活动。此错误与CPU策略相容，说明需要
调查依赖Metal的图层，不能单凭它断言唯一根因或内核已挂起。

PosterBoard第14052行存在Kaleidoscope预览snapshot的scene activation
failed/XPC错误；它是图库预览失败，尚未证明就是屏幕上活跃壁纸失败。
现有日志未找到K90案例的CompressedImage空端口/commit序列化报错。
日志缺失或解码不完整仍可能漏掉错误，未检出不等于已证明正常。

com.apple.SpringBoard.SBRendererService偏好已关闭deep framebuffer及
framebuffer/IOSurface压缩；不能说“压缩开关未关”已确定为原因。

MiniIOMobileFramebuffer的show源码中，如果layer0明确被撤掉，会清黑
背景；其余上层文字仍可继续绘制。这与现象相容，但没有本轮图层记录，
不能把该分支存在当作已在手机执行的证据。

## 5. 下一步应如何判别

1. 取得Home/touch候选的新boot UUID和运行日志，确认Home事件及Setup
   页面响应，区分等待输入与黑底内容缺失；旧日志不冒充本轮结果。
2. 关联屏幕活跃的poster/scene/context，不以图库预览失败代替活跃壁纸。
   核对其输出是静态图、快照，还是Metal图层。
3. 比较已完成的源surface与最终framebuffer：记录layer mask、surface ID、
   像素格式、stride、源/目标矩形和有限颜色计数。源已黑→追渲染和资源；
   源有内容但目标黑→追导入、图层替换、格式、CPU拷贝及cache。
4. 与现有CPU路径对照普通静态不透明图片：静态可见而动态poster/玻璃
   不可见，才缩小到特效/Metal；静态也丢失则优先处理基础surface链路。
5. 只有出现对应证据，才选择PNG快照、单采样、格式适配或场景生命周期
   修复。继续保留真实失败返回和当前Data，不伪造显示/渲染能力。

本轮仅完成离线分析并写入此报告，没有再启动手机、改Data或启用GPU。
