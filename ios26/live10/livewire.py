"""NXLIVE05. Parse only typed diagnostics. No shell or remote control."""
import json, struct, zlib
HEADER=struct.Struct('<8s16sIIIIQIIII')
EVENT=struct.Struct('<QIiQQ')
MAX=1850*3072
HELLO, END=2,1
PROBES=['映射不可用','电源关闭','时钟关闭','核心不符','非设备模式','控制器忙',
        '未知 SMMU','无路由','多条路由','非直通或故障','预检通过']
ASSETS=['主屏快照','锁屏快照','Mercury','Collections','壁纸初始化库','主屏新快照','主屏 PNG','锁屏 PNG']
SERVICES=['','usermanagerd','SpringBoard','backboardd','launchd_cache_loader','watchdogd','installd','lsd',
          'Setup','mobileactivationd','datamigrator','PosterBoard','runningboardd','SBRendererService']
def check(ok,message):
    if not ok:raise ValueError(message)

class Decoder:
    def __init__(self,trial):
        self.trial=bytes.fromhex(trial)
        check(len(self.trial)==16,'trial')
        self.buf=bytearray()
        self.frames=self.events=self.lost=self.retained=self.us=0
        self.closed=False
        self.seeking=True
        self.skipped=0
        self.start_frame=self.start_event=None

    def feed(self,data):
        self.buf.extend(data)
        while self.buf:
            if self.seeking:
                # Do not consume partial prefix as events. Validate a whole
                # matching frame before adopting its absolute position.
                mark=b'NXLIVE05'
                i=self.buf.find(mark)
                if i<0:
                    keep=min(7,len(self.buf))
                    self.skipped+=len(self.buf)-keep
                    del self.buf[:len(self.buf)-keep]
                    check(self.skipped<=6144,'prefix search exhausted')
                    return
                self.skipped+=i
                check(self.skipped<=6144,'prefix search exhausted')
                del self.buf[:i]
                if len(self.buf)<64:return
                magic,tid,index,first,count,lost,us,flags,drops,pending,crc=HEADER.unpack_from(self.buf)
                check(tid==self.trial,'foreign trial')
                check(index<1850 and count<=94 and first<=max(0,index-1)*94 and (index or first==0),'initial offsets')
                n=64+count*32
                if len(self.buf)<n:return
                check(zlib.crc32(self.buf[:60]+bytes(4)+self.buf[64:n])==crc,'initial CRC failed')
                self.frames=self.start_frame=index
                self.events=self.start_event=first
                self.seeking=False
            check(not self.closed,'data after END')
            if len(self.buf)<64:return
            magic,tid,index,first,count,lost,us,flags,drops,pending,crc=HEADER.unpack_from(self.buf)
            check(magic==b'NXLIVE05' and tid==self.trial,'foreign CDC identity')
            check(index==self.frames and index<1850 and first==self.events,'sequence gap')
            check(count<=94 and pending+count<=4096 and lost>=self.lost and drops>=self.retained and us>=self.us,'counters')
            check((flags==HELLO and not count and not pending) if not index else
                  (flags==0 or (flags==END and not pending)),'flags')
            n=64+count*32
            if len(self.buf)<n:return
            block=bytes(self.buf[:n]);del self.buf[:n]
            check(zlib.crc32(block[:60]+bytes(4)+block[64:])==crc,'CRC mismatch')
            items=[]
            for j,(stamp,op,err,a,b) in enumerate(EVENT.iter_unpack(block[64:])):
                items.append(dict(seq=first+j,us=stamp,code=f'{op:X}',result=err,a=a,b=b))
            self.frames+=1;self.events+=count;self.lost=lost;self.retained=drops;self.us=us
            self.closed=flags==END
            yield dict(segment_start=self.start_frame,missing_events=self.start_event,skipped_prefix=self.skipped,frame=index,us=us,flags=flags,lost=lost,ufs_lost=drops,pending=pending,events=items)
    def finish(self):
        check(self.closed and not self.buf,'incomplete CDC recording')
        check(not self.lost,'source events dropped')
        check(not self.start_frame and not self.skipped,'late join: initial frames missing')

class Display:
    def __init__(self):
        self.old={}
    def render(self,f,all_events=False):
        if not f['frame']:yield '已核对本轮标识和首包 CRC，USB CDC 流已连接'
        elif f['frame']==f['segment_start']:yield f"已从完整帧 {f['frame']} 恢复，早期缺失事件 {f['missing_events']}，跳过字节 {f['skipped_prefix']}"
        for e in f['events']:
            code=int(e['code'],16);a=e['a'];b=e['b'];err=e['result'];us=e['us']
            old=self.old.get(code); self.old[code]=(us,a,b,err)
            changed=not old or old[1:]!=(a,b,err)
            def change(i):return (a,b)[i]-old[i+1] if old else 0
            msg=None
            if code==0x100:msg='启动追踪已开启'
            elif code in (0x120,0x121) and a<len(SERVICES):msg=SERVICES[a]+(' 执行请求' if code==0x120 else ' 执行返回')
            elif code==0x1a2:msg='USB 预检 '+(PROBES[a] if a<len(PROBES) else str(a))+f' 匹配 {b}'
            elif code==0x1a5:msg=f'APPs SMMU ID0 {a>>32:08x} ID1 {a&0xffffffff:08x} ID2 {b>>32:08x} SCR0 {b&0xffffffff:08x}'
            elif code==0x1ab:
                vals=[(x>>n)&65535 for x in (a,b) for n in (48,32,16,0)]
                msg=f'槽位 有效/无效/空/复位/残留/其他/选择级别/上下文级别 {vals}'
            elif code==0x1ac:
                vals=[(x>>n)&65535 for x in (a,b) for n in (48,32,16,0)]
                msg=f'上下文 占用/启用/ASID/控制/页表/故障/ACTLR/可选 {vals}'
            elif code==0x1ad:msg=f'未选类型 {err}，无效项 S2CR {a>>32:x}，空闲 SCTLR {a&0xffffffff:x}，ACTLR {b>>32:x}，所选 S2CR {b&0xffffffff:x}'
            elif code==0x1ae:msg=f'ACTLR 零/3/其他 {a>>48}/{(a>>32)&65535}/{(a>>16)&65535} 可选 {a&65535} 选择/回读 {b>>32:x}/{b&0xffffffff:x}'
            elif code==0x1af:msg=f'上下文编程阶段 {a>>32} 标志 {a&0xffffffff:x} FSR {b:x}'
            elif code==0x1b0:msg=f'可选上下文 SCTLR 零/非零 {a>>48}/{(a>>32)&65535}，TYPE1/0 {(a>>16)&65535}/{a&65535}，AND/OR {b>>32:x}/{b&0xffffffff:x}'
            elif code==0x1b1:
                vals=['未读' if v==0xffffffff else hex(v) for v in (a>>32,a&0xffffffff,b>>32,b&0xffffffff)]
                msg='SCTLR 初始/停用/目标/实读 '+' / '.join(vals)
            elif code==0x1b2:msg=f'控制步骤 {(a>>16)&65535} 绑定阶段 {a&65535} 原始差异位图 {a>>32:x} 流路由 {b>>32:x}/{b&0xffffffff:x}'
            elif code==0x1c0:msg=f'首启中文与中国大陆地区：阶段 {a}，长度 {b}'
            elif code in (0x1c1,0x1c2):msg=f'{SERVICES[a] if a<len(SERVICES) else a} 第 {b>>32} 代 pid={b&0xffffffff} '+('执行成功' if code==0x1c1 else '启动后观察到画面写入')
            elif code==0x1c3:msg=f'进程退出 服务 {a>>32} pid={a&0xffffffff} namespace={b>>32} code={b&0xffffffff:#x}'
            elif code==0x1c4:
                labels=['','组件启动','PNG 格式','静态 PNG 解码','背景挂载','视图就绪','可见窗口刷新','生命周期','语言地区位图','组件状态']
                typ=(a>>32)&65535
                msg=f'UI 角色 {a>>48} pid={a&0xffffffff} {labels[typ] if typ<len(labels) else typ} {b}'
                if typ==9 and b==0x27010000:msg='系统坏快照检查已排队，60 秒后执行'
                if typ==9 and b==0x27020000:msg='系统坏快照检查开始'
                if typ==9 and b>>24==0x26:msg=f'系统无效快照移除位图={b&15:x} 失败位图={(b>>4)&15:x}'
            elif code==0x1a6:msg=f'USB 专用映射 阶段 {a} 槽位 {b>>32} 上下文 {b&0xffffffff}'
            elif code==0x1a7:msg=f'USB DMA 已停止，故障 {b:x}'
            elif code==0x1a8:msg=f'DWC3 启动 DSTS={a:x} DCTL={b:x}'
            elif code==0x1a9:msg=f'USB 事件 {a>>32} SETUP {a&0xffffffff} 帧 {b>>32} 字节 {b&0xffffffff}'
            elif code==0x1aa:msg=f'USB 退出 DCTL={a:x} 参考时钟 {b>>32:x}/{b&0xffffffff:x}'
            elif code==0x1a4:msg=f'USB configured={a&1} DTR={(a>>1)&1} failed={(a>>2)&1}'
            elif code==0x1a3:msg=f'USB 退出，运行 {a/1e6:.1f}s'
            elif code==0x184 and old and us>old[0]:
                msg=f'显示写入 {change(1)*1e6/(us-old[0]):.1f} 次/秒，提交 +{change(0)}，写入 +{change(1)}'
            elif code==0x19f and old:
                vals=lambda x,y:(x>>32,x&0xffffffff,y>>32,y&0xffffffff)
                ds=[v-u for u,v in zip(vals(*old[1:3]),vals(a,b))]
                msg='帧间隔 ≤20 / 20–34 / 34–80 / >80 ms（含静置） '+str(ds)
            elif code==0x1a1 and old:msg=f'累计绘制增加 {change(0)/1000:.1f} ms，绘制超 16ms +{change(1)}'
            elif code==0x19c:msg='主屏静态快照 '+('已装入内存' if not err else '未装入')
            elif code==0x19e and changed:msg=f'主屏快照页读取 {a}，写入 {b}'
            elif code==0x1a0 and (not old or old[2:]!=(b,err)):
                msg=f'Metal 挂载状态 {err}，观察到 '+('、'.join(n for j,n in enumerate(ASSETS) if b&(1<<j)) or '无壁纸资源')
            elif code in (0x194,0x196) and changed:
                msg=('SpringBoard' if code==0x194 else 'PosterBoard')+f' 首次 PID {a&0xffffffff} 尝试 {a>>32} 退出状态 {b&255}'
            elif code in (0x195,0x197) and not changed:continue
            elif code in (0x195,0x197):msg=('SpringBoard' if code==0x195 else 'PosterBoard')+f' 首个进程退出 {a}/{b}'
            elif 0x1d0<=code<=0x1e1:
                hi,lo=a>>32,a&0xffffffff
                top,bot=b>>32,b&0xffffffff
                if code==0x1d0:msg=f'GPU 内存准备 创建={hi:x} 阶段={lo} 固件={top:x} 标志={bot:x}'
                if code==0x1d1:msg=f'CommandDB 已返回调度结果，轮询次数 {a}'
                if code==0x1d2:msg=f'CommandDB 意图={hi:x} 构造={lo:x} 读取={top:x} 解码={bot:x}'
                if code==0x1d3:msg=f'CommandDB 读取器={hi:x} 记录={lo} 字节={top} 标志={bot:x}'
                if code==0x1d4:msg=f'RSC 操作={hi:x} 版本={lo:x} 活动={top:x} 忙={bot:x}'
                if code==0x1d5:msg=f'RSC 电源={hi:x} 探测={lo:x} 运行={top:x} 通道={bot}'
                if code==0x1d6:msg=f'时钟 节点={hi:x} 电源轨={lo:x} 返回={top:x} 完成={bot:x}'
                if code==0x1d7:msg=f'GPU 状态等待超时，已观测阶段 {a}'
                if code==0x1d8:msg=f'DPU 交接 状态={err} 前缓冲={hi:x} 行距={lo} 控制器={top:x} 取数={bot:x}'
                if code==0x1d9:msg=f'DPU 时钟 GCC={hi:x} 电源域={lo:x} AHB={top:x} MDP={bot:x}'
                if code==0x1da:msg=f'DPU 管线 {err} 源={hi:x} 尺寸={lo&65535}×{lo>>16} 行距={top&65535} 格式={bot:x}'
                if code==0x1db:msg=f'DPU 管线 {err} 模式={a:x} 偏移={b:x}'
                if code==0x1dc:msg=f'DPU 计数 状态={err} 接口={hi} MDP={lo} TE={top:x} 读指针={bot:x}'
                if code==0x1dd:msg=f'DPU 流核验 状态={err} 槽={hi} 上下文={lo} SMR={top:x} S2CR={bot:x}'
                if code==0x1de:msg=f'GPU 域 返回位图={hi:x} Hub={lo:x} DDR={top:x} 核心={bot:x}'
                if code==0x1df:msg=f'GPU 映射 CX={hi:x} SMMU 供电={lo:x} 返回位图={b:x}'
                if code==0x1e0:msg=f'VIG {err} 目标={hi&65535}×{hi>>16} 起点={lo:x} 缩放器={top:x} 模式={bot:x}'
                if code==0x1e1:msg=f'QSEED 仅几何预检 步长={hi} 起点={lo} 假定行距={b}'
                if code in (0x1d8,0x1da,0x1db,0x1dc,0x1dd,0x1e0):err=0
            elif 0x1e2<=code<=0x1ec:
                hi,lo=a>>32,a&0xffffffff
                top,bot=b>>32,b&0xffffffff
                if code==0x1e2:msg=f'SoC 编码 {hi:x} 档位组 {lo} 初频 {top/1e6:g} MHz 总线 {bot}'
                if code==0x1e3:msg=f'TSENS CPU {(lo&2047)-400} / GPU {((lo>>11)&2047)-400} (0.1°C) 通道 {(lo>>22)&31}/{lo>>27} 保护 {b}'
                if code==0x1e4:msg=f'运行入口 {a}'
                if code==0x1e5:msg=f'原生运行结果 {a} 发布阶段 {bot} GMU 流 {top:x}'
                if code==0x1e6:msg=f'RSC 资源 drv={hi} tcs={lo:x} 标志={b:x}'
                if code==0x1e7:
                    names=['','SMMU 电源','域能力','上下文','GMU 冷时钟','GMU AHB','CX 计时','根页','稀疏区','GMU 映像','固件装入','固件保留','全局 IRQ']
                    msg='硬件阶段 '+(names[a] if a<len(names) else str(a))
                if code==0x1e8:msg=f'GPU 提交 客户端 {hi} 计数 {lo} fence={b}'
                if code==0x1e9:msg=f'真实加速器发布检查点 {a}'
                if code==0x1ea:msg=f'显示租约状态 GCC={hi:x} AXI={lo:x} GDSC={top:x}/{bot:x}'
                if code==0x1eb:msg=f'硬件已知图案或显示资源 阶段 {a}'
                if code==0x1ec:msg=f'呈现序号 {hi} producer={lo} tail={top} done={bot}'
            elif code==0x1ed:msg=f'系统卷就绪后调度 平台={a} 线程={b}'
            elif code==0x1ee:msg=f'已挂载卷 核对阶段={a} 标志={b:x}'
            elif code==0x1ef:msg=f'主 GPU 图 构造={a>>32:x} 阶段={a&0xffffffff} 持有={b:x}'
            elif code==0x1f0:msg=f'GPU 映射 阶段 {a>>32} 持有={a&255:x} CX={(a>>8)&255:x} 区间={b:012x}'
            elif code==0x1f1:
                msg=f'CPU 限频 状态 {err} EPSS 读回={a:016x}'
                if err==1:err=0
            elif code==0x1f2:msg=f'主机 MMU 同步 步骤={a:x}'
            elif code==0x1f3:msg=f'命令处理器初始化 阶段={a}'
            elif code==0x1f4:msg=f'QTB 步骤={a:x} 持有={b}'
            elif code==0x1f5:msg=f'MMU 预检={a} 前置={b}'
            elif code==0x1f6:
                names=['状态','已申请','GPU 代码','OOB','MMU','代码描述符','SCACHE0','SCACHE1','模式','HFI','HFI 健康','GMU 中断','SMMU 故障','RSC','资源持有']
                failed=(a>>32)&~a
                key=next((n for i,n in enumerate(names) if failed>>i&1),'通过' if not err else '未知')
                msg=f'GX 检查 {key} 已查={a>>32:x} 通过={a&0xffffffff:x} SCACHE={b>>32:x}/{b&0xffffffff:x}'
            elif code==0x1f7:msg=f'GX 配置 已完成 {a>>32} 最后地址={a&0xffffffff:x} IO={b>>32:x} 代码={(b&0xffffffff)>>1} 就绪={b&1}'
            elif code==0x1f8:
                names=['状态','CP 已申请','IRQ 就绪','GX 就绪','MMU','OOB','池描述符','代码描述符','模式','HFI','HFI 健康','GMU 中断','GPU IRQ','GPU IRQ 运行','SMMU 故障','RSC','资源持有']
                key=next((n for i,n in enumerate(names) if (a&~b)>>i&1),'通过' if not err else '未知')
                msg=f'CP 检查 {key} 已查={a:x} 通过={b:x}'
            elif code==0x1f9:msg=f'CP 初始化 阶段={a>>32:x} 配置={a&0xffffffff} 启用={b>>32} 读指针={b&0xffffffff}'
            elif code==0x1fa:msg=f'CP 队列 写指针={a} 最后操作={b:x}'
            elif code==0x1fb:msg=f'GMU 停止来源={a>>56} 分支={(a>>32)&0xffffff} 状态={a&0xffffffff:x} 上下文={b:x}'
            elif code==0x1fc:msg=f'ZAP 阶段={a>>32} 租约={a&0xffffffff:x} 窗口={b>>32:x} 标志={b&0xffffffff:x}'
            elif code==0x1fd:msg=f'加载状态={a>>32} 步骤={a&0xffffffff} SCM 阶段={b>>32} 资格={b&0xffffffff:x}'
            elif code==0x1fe:msg=f'SCM 条件={a>>32:x} PAS 查询={a&0xffffffff:x} 可用掩码={b>>32:x} 支持={b&0xffffffff}'
            elif code==0x1ff:msg=f'查询传输={a>>32:x} 上下文={a&0xffffffff:x} 认证状态={b>>32:x}/{b&0xffffffff:x}'
            elif code==0x200:msg=f'引导阶段={a>>32} 返回={a&0xffffffff:x} 标志={b>>32:x} 写回={b&0xffffffff}'
            elif code==0x201:msg=f'引导读写指针={a>>32}/{a&0xffffffff} 围栏={b>>32}/{b&0xffffffff}'
            elif code==0x202:msg=f'运行时标志={a>>32:x} 授权={a&0xffffffff:x} 总线={b>>32} 路由={b&0xffffffff:x}'
            elif code==0x203:msg=f'图案阶段={a>>32} 标志={a&0xffffffff:x} 围栏={b>>32}/{b&0xffffffff}'
            elif code==0x204:msg=f'图案 CRC={a>>32:x} 首个差异={a&0xffffffff} 队列={b>>32}/{b&0xffffffff}'
            elif code==0x205:msg=f'USB 独立采样 提交={a} 写入={b}'
            elif code==0x206:msg=f'保留区 阶段={a>>32} 已校验帧={(a&0xffffffff)+int(a>>32==10)} 已停止={b}'
            elif code==0x207:
                phase=a>>32
                bad=[n for i,n in enumerate(('SMMU','GMU IRQ','HFI','RSC','GPU IRQ','CPU 就绪','启动锁','HFI 运行条件')) if (i!=4 or phase>=73) and not (a>>i)&1]
                msg=f'GPU 阶段={phase} 缺失={",".join(bad) or "无"} 就绪位图={b:x}'
            elif code==0x208:msg=f'SQE/AQE 最后位置={a>>32:x} IO={a&0xffffffff:x} 基址核验={b:x}'
            elif code==0x209:msg=f'RSC 首次故障 来源={a>>32} 状态={a&0xffffffff:x} 采样序号={b}'
            elif code==0x20a:msg=f'Wi-Fi 硬件隔离={a==0xffffffe6} Iris 启动状态={b}'
            elif code==0x20b:msg=f'交替次数={a>>32} 未核对完成={a&0xffffffff} 表面围栏={b>>32} 层数={(b&0xffffffff)>>2} 交替={bool(b&2)} 重复围栏={bool(b&1)}'
            elif code==0x20c:msg=f'系统壁纸，替换页={a} 启动覆盖字节={b}'
            elif code==0x20d:msg=f'显示映射 内核状态={err} 固件状态={a>>32} 页长={a&0xffffffff} 已核页={b>>32} 缓存选项={b&0xffffffff:x}'
            elif code==0x20e:msg=f'后缓冲={a>>32:x} 容量={a&0xffffffff} 前缓冲={b>>32:x} 行距={b&0xffffffff}'
            elif code==0x20f:msg=f'触摸呈现间隔 样本={a>>32} P50={a&0xffffffff} P95={b>>32} P99={b&0xffffffff} 微秒 丢样={err}'
            elif code==0x210:msg=f'触摸呈现 样本={a} 最长间隔={b} 微秒'
            elif code==0x211:msg=f'静止采样={a>>32} 交替变化={a&0xffffffff} 私有快照={b>>32} 采样重复={b&0xffffffff}'
            elif code==0x220:msg=f'原生缩放状态={a>>32} DPU SMMU={a&0xffffffff} 直扫请求/复制回退={b>>32}/{b&0xffffffff}'
            elif code==0x221:msg=f'SwapWait 调用/成功={a>>32}/{a&0xffffffff} 忙/超时={b>>32}/{b&0xffffffff}'
            elif code==0x222:msg=f'扫描采样区间={a>>32}..{a&0xffffffff}us DSI/MDP帧={b>>32}/{b&0xffffffff}'
            elif code==0x223:msg=f'扫描配置={a>>32:08X} TE帧={a&0xffffffff} 复制前后={b>>32}/{b&0xffffffff}'
            elif code==0x228:msg=f'刷新交接记录={a>>32} 类型={a&0xffffffff} 阶段={b>>32} 保留资源={b&0xffffffff}'
            elif 0x229<=code<=0x22f:msg=f'刷新交接字段组{code-0x229}={a>>32:08X}/{a&0xffffffff:08X}/{b>>32:08X}/{b&0xffffffff:08X}'
            elif code==0x240:msg=f'直扫进入检查点 swap={a>>32} producer={a&0xffffffff} tail/done={b>>32}/{b&0xffffffff}'
            elif code==0x241:msg=f'直扫返回 swap={a>>32} sid={a&0xffffffff} SMMU={b>>32:08X} 原因={b&0xffffffff}'
            elif code in (0x242,0x243):msg=f'DPU MMIO 前检查点 {code:03X} 参数={a:08X}/{b:08X}'
            elif code==0x244:msg=f'日志检查点未确认 原步骤={a>>32:03X} 票据={a&0xffffffff} 已持久化={b}'
            elif code==0x246:msg=f'检查点读回确认 步骤={a>>32:03X} 票据={a&0xffffffff} 专用刷新={b>>32} 已确认={b&0xffffffff}'
            elif code==0x245:msg=f'DPU 初始化逐项记录 阶段={a>>32} 字段={a&0xffffffff} 值={b:08X}'
            elif code==0x238:msg=f'直扫准入记录={a>>32} 层数={a&0xffffffff} 请求一致性={b>>32} IO模式={b&0xffffffff}'
            elif 0x239<=code<=0x23f:msg=f'直扫准入字段组{code-0x239}={a>>32:08X}/{a&0xffffffff:08X}/{b>>32:08X}/{b&0xffffffff:08X}'
            elif code==0x230:msg=f'DPU 初始化记录={a>>32} 阶段={a&0xffffffff} 有效字段={b:08X}'
            elif 0x231<=code<=0x237:msg=f'DPU 初始化字段组{code-0x231}={a>>32:08X}/{a&0xffffffff:08X}/{b>>32:08X}/{b&0xffffffff:08X}'
            elif code==0x226:msg=f'DPU 映射/失败={a>>32}/{a&0xffffffff} 拒绝原因={b>>32} 采样状态={b&0xffffffff:08X} 故障位={b&0x7e:02X}'
            elif code==0x227:msg=f'扫描IOVA={a>>32:08X} 行距={a&0xffffffff} 阻塞等待={b}'
            elif code==0x225:msg=f'普通 Metal 用例={a>>40} 阶段={(a>>32)&255} 结果={b:08X}'
            elif code==0x224:msg=f'内核开机时钟={a}us 日志时钟={b}us'
            elif code==0x212:msg=f'帧={a>>32} 标量采样={a&0xffffffff} 缩放差异={b>>32} 原图与暂存差异={b&0xffffffff}'
            elif code==0x213:msg=f'同帧 RGB 通道总和 参考={a>>32} 写入={a&0xffffffff} 纯白点={b>>32}/{b&0xffffffff}'
            elif code==0x214:msg=f'显存别名核验={a>>32} 差异={a&0xffffffff} 非不透明参考像素={b}'
            elif code==0x215:msg=f'同帧序号={a>>32} 生产者={a&0xffffffff} 队尾={b>>32} 完成={b&0xffffffff}'
            elif code==0x189:msg=f'GPU 准备阶段 {a&0xffffffff}'
            elif code==0x182:msg=f'内存覆盖 {a/1048576:.1f} MiB，读写失败 {b}'
            elif code in (0xc0,0xd0,0xdc):msg={0xc0:'PID 1',0xd0:'请求 launchd',0xdc:'启动交接完成'}[code]
            if msg or all_events or (err and changed and code!=0x1a0):
                yield f"{us/1e6:8.3f}s [{code:03X}] "+(msg or f'a={a} b={b}')+(f' rc={err}' if err and code!=0x1a0 else '')
        if f['lost'] or f['ufs_lost']:yield f"丢弃计数 CDC={f['lost']} 保留区={f['ufs_lost']}"
        if f['flags']==END:yield '已收到采集结束标记'
