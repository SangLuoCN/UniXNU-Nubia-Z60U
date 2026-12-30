"""NXLIVE05. Parse only typed diagnostics. No shell or remote control."""
import json, struct, zlib
HEADER=struct.Struct('<8s16sIIIIQIIII')
EVENT=struct.Struct('<QIiQQ')
MAX=1850*3072
HELLO, END=2,1
PROBES=['映射不可用','电源关闭','时钟关闭','核心不符','非设备模式','控制器忙',
        '未知 SMMU','无路由','多条路由','非直通或故障','预检通过']
ASSETS=['主屏快照','锁屏快照','Mercury','Collections','壁纸初始化库','主屏新快照']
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

    def feed(self,data):
        self.buf.extend(data)
        while self.buf:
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
            yield dict(frame=index,us=us,flags=flags,lost=lost,ufs_lost=drops,pending=pending,events=items)
    def finish(self):
        check(self.closed and not self.buf,'incomplete CDC recording')
        check(not self.lost,'source events dropped')

class Display:
    def __init__(self):
        self.old={}
    def render(self,f,all_events=False):
        if not f['frame']:yield '已核对本轮标识和首包 CRC，USB CDC 流已连接'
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
                msg=('SpringBoard' if code==0x194 else 'PosterBoard')+f' PID {a&0xffffffff} 尝试 {a>>32} 退出状态 {b&255}'
            elif code in (0x195,0x197):msg=('SpringBoard' if code==0x195 else 'PosterBoard')+f' 退出 {a}/{b}'
            elif code==0x189:msg=f'GPU 准备阶段 {a&0xffffffff}'
            elif code==0x182:msg=f'内存覆盖 {a/1048576:.1f} MiB，读写失败 {b}'
            elif code in (0xc0,0xd0,0xdc):msg={0xc0:'PID 1',0xd0:'请求 launchd',0xdc:'启动交接完成'}[code]
            if msg or all_events or (err and changed and code!=0x1a0):
                yield f"{us/1e6:8.3f}s [{code:03X}] "+(msg or f'a={a} b={b}')+(f' rc={err}' if err and code!=0x1a0 else '')
        if f['lost'] or f['ufs_lost']:yield f"丢弃计数 CDC={f['lost']} 保留区={f['ufs_lost']}"
        if f['flags']==END:yield '已收到采集结束标记'
