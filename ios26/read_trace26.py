"""Read an R6, R7, R8, R9, R10 or isolated RAM1/RAM2/RAM3/RAM4/RAM5/RAM6/RAM7/RAM8/RAM9/RAM10/RAM11/RAM12 log after Recovery, or decode a saved 2 MiB snapshot offline. No device writes."""
import argparse
import collections
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import re
import struct
import subprocess
import time
import zlib

BLOCK, COUNT, REL, ABS = 4096, 512, 14942208, 122167040
REGIONS={'R6':(REL,ABS),'R7':(14942720,122167552),'R8':(14943232,122168064),'R9':(14943744,122168576),
         'R10':(14944768,122169600),'RAM1':(14945280,122170112),'RAM2':(14945792,122170624),'RAM3':(14946304,122171136),'RAM4':(14946816,122171648),'RAM5':(14947328,122172160),'RAM6':(14947840,122172672),'RAM7':(14948352,122173184),'RAM8':(14948864,122173696),'RAM9':(14949376,122174208),'RAM10':(14949888,122174720),'RAM11':(14950400,122175232),'RAM12':(14950912,122175744),'RAM13':(14951424,122176256),'RAM14':(14951936,122176768),'RAM15':(14952448,122177280),'RAM16':(14952960,122177792),'RAM17':(14953472,122178304),'RAM18':(14953984,122178816),'RAM19':(14954496,122179328),'RAM20':(14955008,122179840),'RAM21':(14955520,122180352),'RAM22':(14956032,122180864),'RAM23':(14956544,122181376),'RAM24':(14957056,122181888),'RAM25':(14957568,122182400),'RAM26':(14958080,122182912),'RAM27':(14958592,122183424),'RAM28':(14959104,122183936),'RAM29':(14959616,122184448),'RAM30':(14960128,122184960),'RAM31':(14960640,122185472),'RAM32':(14961152,122185984)}
RAM_PROFILES=('RAM1', 'RAM2', 'RAM3', 'RAM4', 'RAM5', 'RAM6', 'RAM7', 'RAM8', 'RAM9', 'RAM10', 'RAM11', 'RAM12', 'RAM13', 'RAM14', 'RAM15', 'RAM16', 'RAM17', 'RAM18', 'RAM19', 'RAM20', 'RAM21', 'RAM22', 'RAM23', 'RAM24', 'RAM25', 'RAM26', 'RAM27', 'RAM28', 'RAM29', 'RAM30', 'RAM31', 'RAM32')
HEADER=struct.Struct('<8s16s6I2Q')
EVENT=struct.Struct('<QIiQQ')
TAIL=struct.Struct('<8sIIQII')
CODES={
    0x100:'根卷已验证，日志启动',0x101:'请求发布 Data 媒体',0x102:'加载 PID 1',0x105:'PID 1 映像加载返回',
    0x103:'PID 1 调用计数',0x104:'PID 1 系统调用非零返回',0x106:'PID 1 请求 spawn',0x107:'spawn 返回',
    0x108:'PID 1 系统调用',0x109:'PID 1 调用返回',
    0x110:'原始应用来源核验',0x111:'原始应用目录缺失',0x112:'检测到应用准备标记',
    0x113:'选择应用',0x114:'处理子项失败',0x115:'应用目录遍历结果',0x116:'应用暂存错误',
    0x117:'应用提交阶段结束',0x118:'应用准备返回',0x119:'会话目录检查返回',
    0x11a:'会话目录属性',0x120:'服务请求激活',0x121:'服务激活返回',0x122:'文件操作失败',
    0x123:'打开源文件失败',0x125:'系统应用失败合计',
    0x130:'压缩读取器注册',0x131:'压缩文件校验',0x132:'压缩文件读取',
    0x160:'IOKitBSDInit 返回值快照',0x161:'应用迁移分支',0x162:'应用暂存标记查询',
    0x150:'缓存加载器服务观测点',0x151:'AMFI 服务匹配观测',
    0x140:'检查 Data 根目录属主',0x141:'更改前属性',0x142:'XNU 更改属主返回',
    0x143:'同步目录及卷返回',0x144:'重新读取目录属性',0x145:'属主处理结果',
    0xe4:'Data 根目录属主修复未通过',
    0x124:'应用文件复制完成',0xc0:'PID 1 首个 BSD 调用',0xc1:'mount 入口',0xc2:'mount 返回',
    0xc3:'fork 入口',0xc4:'fork 返回',0xc5:'wait4 入口',0xc6:'execve 入口',
    0xd0:'请求执行 launchd.ios',0xd1:'系统应用准备入口',0xd2:'应用暂存目录',0xd3:'清理暂存内容',
    0xd4:'应用复制进度',0xd5:'应用遍历返回',0xd6:'会话目录检查入口',
    0xd7:'音频准备',0xd8:'Wi-Fi 准备',0xd9:'Metal 准备',0xda:'基带准备',
    0xdb:'继续加载 launchd',0xdc:'launchd 激活函数返回成功',0xdd:'激活后 PID 1 发出 BSD 调用',
    0xe1:'系统应用准备失败',0xe2:'会话目录检查失败',0xe3:'launchd 激活失败',
}
RAM_STAGES=('初始化','进入驱动','选择内存模式','提供者已启动','找到内存映射','排除其他种子','种子布局有效','页表已分配','种子已导入','种子身份一致','内存盘已就绪','已解析 BSD 设备')
RAM_CODES={
    0x180:'内存盘阶段',0x181:'内存盘 I/O 失败',0x182:'驻留字节与失败次数',0x183:'累计读写次数',
    0x184:'累计换帧与呈现次数',0x185:'内存盘状态与已写日志页',0x186:'隔离 Data 进入 launchd 准备',
    0x187:'GPU 等待结束',0x188:'GPU 准备请求返回',0x189:'GPU 准备线程结果',0x18a:'存储驱动注册结果'}
COW_CODES={
    0x170:'已安装 Data 迁移交接检查',0x190:'Data 基础卷校验',0x191:'迁移观察器注册',
    0x192:'BackBoard 显示打开与提交',0x193:'首帧返回与阶段',
    0x194:'SpringBoard 生命周期',0x195:'SpringBoard 退出',
    0x196:'PosterBoard 生命周期',0x197:'PosterBoard 退出',
    0x198:'原生迁移进程打开记录',0x199:'所有迁移插件打开记录',
    0x19a:'迁移服务位图',0x19b:'已安装应用与迁移状态符合预期'}
SERVICES={1:'usermanagerd',2:'SpringBoard',3:'backboardd',4:'launchd_cache_loader',5:'watchdogd',6:'installd',7:'lsd',8:'Setup',9:'mobileactivationd',10:'datamigrator',11:'PosterBoard',12:'runningboardd',13:'SBRendererService'}
CALLS={1:'exit',2:'fork',7:'wait4',59:'execve',167:'mount',244:'posix_spawn'}


def require(cond,why):
    if not cond:raise ValueError(why)


def digest(raw):return hashlib.sha256(raw).hexdigest()


def load(path):return json.loads(path.read_bytes())


def now():return dt.datetime.now().astimezone().isoformat(timespec='seconds')


def save(path,obj):
    with path.open('x') as f:json.dump(obj,f,ensure_ascii=False,indent=2);f.write('\n')


def decode(raw,run_id,bundles,revision='R6'):
    _,absolute=REGIONS[revision]
    labels=CODES | RAM_CODES if revision in RAM_PROFILES else CODES
    if revision in ('RAM3', 'RAM4', 'RAM5', 'RAM6', 'RAM7', 'RAM8', 'RAM9', 'RAM10', 'RAM11', 'RAM12', 'RAM13', 'RAM14', 'RAM15', 'RAM16', 'RAM17', 'RAM18', 'RAM19', 'RAM20', 'RAM21', 'RAM22', 'RAM23', 'RAM24', 'RAM25', 'RAM26', 'RAM27', 'RAM28', 'RAM29', 'RAM30', 'RAM31', 'RAM32'):
        labels=labels | COW_CODES
        header=Path(__file__).resolve().parents[2]/'UniXNU-zorn/patches/storage/ios26-unixnu-ramblock/ZornMigrationCatalog26.h'
        plugins=re.findall(r'"([^"]+)"',header.read_text().split('plugins[] = {')[1].split('};')[0])
        require(len(plugins)==57,'Wrong K80 catalog')
    if revision in ('RAM4', 'RAM5', 'RAM6', 'RAM7', 'RAM8', 'RAM9', 'RAM10', 'RAM11', 'RAM12', 'RAM13', 'RAM14', 'RAM15', 'RAM16', 'RAM17', 'RAM18', 'RAM19', 'RAM20', 'RAM21', 'RAM22', 'RAM23', 'RAM24', 'RAM25', 'RAM26', 'RAM27', 'RAM28', 'RAM29', 'RAM30', 'RAM31', 'RAM32'):
        labels=labels | {0x19c:'主屏快照内存覆盖结果',0x19d:'连续读取次数与页数',0x19e:'快照读取与写入次数',
                        0x19f:'帧间隔累计分布',0x1a0:'整页免读与壁纸资源打开位图',0x1a1:'绘制累计微秒与慢帧次数'}
    if revision in ('RAM5', 'RAM6', 'RAM7', 'RAM8', 'RAM9', 'RAM10', 'RAM11', 'RAM12', 'RAM13', 'RAM14', 'RAM15', 'RAM16', 'RAM17', 'RAM18', 'RAM19', 'RAM20', 'RAM21', 'RAM22', 'RAM23', 'RAM24', 'RAM25', 'RAM26', 'RAM27', 'RAM28', 'RAM29', 'RAM30', 'RAM31', 'RAM32'):
        labels=labels | {0x1a2:'USB CDC 硬件预检',0x1a3:'CDC 退出与持续微秒',0x1a4:'USB 配置与 DTR'}
    if revision in ('RAM6', 'RAM7', 'RAM8', 'RAM9', 'RAM10', 'RAM11', 'RAM12', 'RAM13', 'RAM14', 'RAM15', 'RAM16', 'RAM17', 'RAM18', 'RAM19', 'RAM20', 'RAM21', 'RAM22', 'RAM23', 'RAM24', 'RAM25', 'RAM26', 'RAM27', 'RAM28', 'RAM29', 'RAM30', 'RAM31', 'RAM32'):
        labels=labels | {0x1a5:'APPs SMMU 识别与控制',0x1a6:'CDC 专用地址映射',
            0x1a7:'CDC 页表故障',0x1a8:'DWC3 启动',0x1a9:'USB 事件和控制请求',0x1aa:'复位与 PHY 参考时钟'}
    if revision in ('RAM7', 'RAM8', 'RAM9', 'RAM10', 'RAM11', 'RAM12', 'RAM13', 'RAM14', 'RAM15', 'RAM16', 'RAM17', 'RAM18', 'RAM19', 'RAM20', 'RAM21', 'RAM22', 'RAM23', 'RAM24', 'RAM25', 'RAM26', 'RAM27', 'RAM28', 'RAM29', 'RAM30', 'RAM31', 'RAM32'):
        labels=labels | {0x1ab:'本机流匹配项统计',0x1ac:'本机上下文排除统计',0x1ad:'本机空闲项寄存器样本'}
    if revision in ('RAM8', 'RAM9', 'RAM10', 'RAM11', 'RAM12', 'RAM13', 'RAM14', 'RAM15', 'RAM16', 'RAM17', 'RAM18', 'RAM19', 'RAM20', 'RAM21', 'RAM22', 'RAM23', 'RAM24', 'RAM25', 'RAM26', 'RAM27', 'RAM28', 'RAM29', 'RAM30', 'RAM31', 'RAM32'):
        labels=labels | {0x1ae:'USB ACTLR 分布与稳定性',0x1af:'USB 上下文编程与故障'}
    if revision in ('RAM9', 'RAM10', 'RAM11', 'RAM12', 'RAM13', 'RAM14', 'RAM15', 'RAM16', 'RAM17', 'RAM18', 'RAM19', 'RAM20', 'RAM21', 'RAM22', 'RAM23', 'RAM24', 'RAM25', 'RAM26', 'RAM27', 'RAM28', 'RAM29', 'RAM30', 'RAM31', 'RAM32'):
        labels=labels | {0x1b0:'可选上下文 SCTLR 分布',0x1b1:'控制寄存器四阶段回读',0x1b2:'配置差异与流绑定'}
    if revision in ('RAM10', 'RAM11', 'RAM12', 'RAM13', 'RAM14', 'RAM15', 'RAM16', 'RAM17', 'RAM18', 'RAM19', 'RAM20', 'RAM21', 'RAM22', 'RAM23', 'RAM24', 'RAM25', 'RAM26', 'RAM27', 'RAM28', 'RAM29', 'RAM30', 'RAM31', 'RAM32'):
        labels=labels | {0x1c0:'内存卷首启语言和地区',0x1c1:'新一代界面进程',0x1c2:'启动后首次观察到显示写入',0x1c3:'界面进程退出',0x1c4:'桌面组件状态'}
    if revision in ('RAM11', 'RAM12', 'RAM13', 'RAM14', 'RAM15', 'RAM16', 'RAM17', 'RAM18', 'RAM19', 'RAM20', 'RAM21', 'RAM22', 'RAM23', 'RAM24', 'RAM25', 'RAM26', 'RAM27', 'RAM28', 'RAM29', 'RAM30', 'RAM31', 'RAM32'):
        labels=labels | {0x1d0+i:t for i,t in enumerate((
            'GPU 固件与内存准备','CommandDB 调度','CommandDB 捕获','CommandDB 绑定',
            'RSC 控制器','RSC 运行状态','时钟与域','GPU 观察超时','DPU 交接',
            'DPU 时钟','DPU 图层','DPU 格式','TE 和扫描计数',
            'DPU 流与上下文','GPU 域元数据','GPU 映射','VIG 输出与缩放器','QSEED 几何预检'))}
    if revision in ('RAM12', 'RAM13', 'RAM14', 'RAM15', 'RAM16', 'RAM17', 'RAM18', 'RAM19', 'RAM20', 'RAM21', 'RAM22', 'RAM23', 'RAM24', 'RAM25', 'RAM26', 'RAM27', 'RAM28', 'RAM29', 'RAM30', 'RAM31', 'RAM32'):
        labels=labels | {0x1e2:'实际功耗表',0x1e3:'温度监测',0x1e4:'启动保护',
            0x1e5:'GPU 硬件结果',0x1e6:'GPU 硬件阶段',0x1e7:'GMU 固件阶段',
            0x1e8:'客户端提交',0x1e9:'运行时发布',0x1ea:'硬件呈现',0x1eb:'GPU 提交结果',0x1ec:'呈现围栏'}
    if revision in ('RAM13', 'RAM14', 'RAM15', 'RAM16', 'RAM17', 'RAM18', 'RAM19', 'RAM20', 'RAM21', 'RAM22', 'RAM23', 'RAM24', 'RAM25', 'RAM26', 'RAM27', 'RAM28', 'RAM29', 'RAM30', 'RAM31', 'RAM32'):
        labels=labels | {0x1ed:'系统卷就绪后调度',0x1ee:'系统卷核对',0x1ef:'主图形资源准备'}
    if revision in ('RAM14', 'RAM15', 'RAM16', 'RAM17', 'RAM18', 'RAM19', 'RAM20', 'RAM21', 'RAM22', 'RAM23', 'RAM24', 'RAM25', 'RAM26', 'RAM27', 'RAM28', 'RAM29', 'RAM30', 'RAM31', 'RAM32'):
        labels=labels|{0x1f0:'寄存器映射阶段',0x1f1:'CPU 频率上限'}
    if revision in ('RAM15', 'RAM16', 'RAM17', 'RAM18', 'RAM19', 'RAM20', 'RAM21', 'RAM22', 'RAM23', 'RAM24', 'RAM25', 'RAM26', 'RAM27', 'RAM28', 'RAM29', 'RAM30', 'RAM31', 'RAM32'):
        labels=labels|{0x1f2:'主机 MMU 同步',0x1f3:'硬件命令初始化',0x1f4:'QTB 结果',0x1f5:'MMU 预检'}
    if revision in ('RAM16', 'RAM17', 'RAM18', 'RAM19', 'RAM20', 'RAM21', 'RAM22', 'RAM23', 'RAM24', 'RAM25', 'RAM26', 'RAM27', 'RAM28', 'RAM29', 'RAM30', 'RAM31', 'RAM32'):
        labels=labels|{0x1f6:'GX 状态检查',0x1f7:'GX 配置返回'}
    if revision in ('RAM17', 'RAM18', 'RAM19', 'RAM20', 'RAM21', 'RAM22', 'RAM23', 'RAM24', 'RAM25', 'RAM26', 'RAM27', 'RAM28', 'RAM29', 'RAM30', 'RAM31', 'RAM32'):
        labels=labels|{0x1f8:'CP 状态检查',0x1f9:'CP 初始化',0x1fa:'CP 队列',0x1fb:'GMU 中断状态'}
    if revision in ('RAM18', 'RAM19', 'RAM20', 'RAM21', 'RAM22', 'RAM23', 'RAM24', 'RAM25', 'RAM26', 'RAM27', 'RAM28', 'RAM29', 'RAM30', 'RAM31', 'RAM32'):
        labels=labels|{0x1fc:'ZAP 租约',0x1fd:'ZAP 加载',0x1fe:'PAS 能力',0x1ff:'PAS 结果',0x200:'引导状态',0x201:'引导队列',0x202:'运行时',0x203:'图案验证',0x204:'图案回读'}
    if revision in ('RAM19', 'RAM20', 'RAM21', 'RAM22', 'RAM23', 'RAM24', 'RAM25', 'RAM26', 'RAM27', 'RAM28', 'RAM29', 'RAM30', 'RAM31', 'RAM32'):
        labels=labels|{0x207:'GPU 资源及中断状态',0x208:'SQE/AQE 绑定校验'}
    if revision in ('RAM20', 'RAM21', 'RAM22', 'RAM23', 'RAM24', 'RAM25', 'RAM26', 'RAM27', 'RAM28', 'RAM29', 'RAM30', 'RAM31', 'RAM32'):
        labels=labels|{0x209:'RSC 首次故障',0x20a:'后台设备隔离状态'}
    if revision in ('RAM21', 'RAM22', 'RAM23', 'RAM24', 'RAM25', 'RAM26', 'RAM27', 'RAM28', 'RAM29', 'RAM30', 'RAM31', 'RAM32'):
        labels=labels|{0x20b:'呈现缓冲轮换和同步',0x20c:'系统原生壁纸，未预置快照'}
    if revision in ('RAM22', 'RAM23', 'RAM24', 'RAM25', 'RAM26', 'RAM27', 'RAM28', 'RAM29', 'RAM30', 'RAM31', 'RAM32'):
        labels=labels|{0x20d:'固件与内核只读映射核验',0x20e:'显示缓冲地址和容量'}
    if revision in ('RAM24', 'RAM25', 'RAM26', 'RAM27', 'RAM28', 'RAM29', 'RAM30', 'RAM31', 'RAM32'):
        labels=labels|{0x212:'同帧标量缩放与暂存核对',0x213:'同帧源图和送屏亮度',0x214:'现有显存映射读回',0x215:'同帧生产者与完成'}
    if revision in ('RAM28', 'RAM29', 'RAM30', 'RAM31', 'RAM32'):
        labels=labels|{0x220:'原生 QSEED 与 DPU SMMU 状态',0x221:'SwapWait 完成和等待状态',
          0x222:'硬件 DSI 和 MDP 帧计数',0x223:'扫描配置和实际复制进度',0x224:'硬件采样时钟对齐',0x225:'普通 Metal API 分项验证',0x226:'DPU 页表和扫描故障',0x227:'扫描 IOVA 行距和阻塞等待'}
    if revision in ('RAM29', 'RAM30', 'RAM31', 'RAM32'):
        labels=labels|{n:'原生刷新交接事务' for n in range(0x228,0x230)}|{n:'DPU 初始化寄存器读回' for n in range(0x230,0x238)}
    if revision in ('RAM30', 'RAM31', 'RAM32'):
        labels=labels|{n:'直扫准入条件' for n in range(0x238,0x240)}
    if revision in ('RAM31','RAM32'):
        labels=labels|{0x240:'请求直扫进入检查点',0x241:'直扫返回',0x242:'请求 MMIO 读取前检查点',
          0x243:'请求 SMMU 写入前检查点',0x244:'日志检查点未确认',0x245:'DPU 初始化逐项读取'}
    if revision=='RAM32':
        labels=labels|{0x246:'检查点读回已确认'}
    require(len(raw)==BLOCK*COUNT and len(run_id)==16,'snapshot geometry')
    out=[];frames=[];prev=0;status='limit';last_time=0;dropped=0
    for slot in range(COUNT):
        p=raw[BLOCK*slot:BLOCK*(slot+1)]
        if not any(p):
            status='incomplete' if slot else 'empty'
            break
        magic,tag,index,n,first,prior,loss,flags,t,lba=HEADER.unpack_from(p)
        done,si,ni,total,pad,crc=TAIL.unpack_from(p,4064)
        if zlib.crc32(p[:4092])!=crc:
            status='damaged';break
        if tag!=run_id:status='foreign';break
        if not (magic==b'NX6LOG01' and done==b'NX6DONE1' and index==slot and n<=125 and
                first==len(out) and prior==prev and (si^index)==(ni^n)==0xffffffff and
                total==first+n<=(10240 if revision in ('RAM28', 'RAM29', 'RAM30', 'RAM31', 'RAM32') else 8192) and not pad and not (flags&~3) and lba==absolute+slot and
                loss>=dropped and last_time<=t<=300000000 and not any(p[64+n*32:4064])):
            status='invalid';break
        batch=[]
        for i in range(n):
            us,op,err,a,b=EVENT.unpack_from(p,64+32*i)
            if revision not in ('R10', 'RAM1', 'RAM2', 'RAM3', 'RAM4', 'RAM5', 'RAM6', 'RAM7', 'RAM8', 'RAM9', 'RAM10', 'RAM11', 'RAM12', 'RAM13', 'RAM14', 'RAM15', 'RAM16', 'RAM17', 'RAM18', 'RAM19', 'RAM20', 'RAM21', 'RAM22', 'RAM23', 'RAM24', 'RAM25', 'RAM26', 'RAM27', 'RAM28', 'RAM29', 'RAM30', 'RAM31', 'RAM32') and (op in (0x160,0x161,0x162) or (op in (0x120,0x121) and a>4)):
                status='invalid';break
            if revision not in ('R9', 'R10', 'RAM1', 'RAM2', 'RAM3', 'RAM4', 'RAM5', 'RAM6', 'RAM7', 'RAM8', 'RAM9', 'RAM10', 'RAM11', 'RAM12', 'RAM13', 'RAM14', 'RAM15', 'RAM16', 'RAM17', 'RAM18', 'RAM19', 'RAM20', 'RAM21', 'RAM22', 'RAM23', 'RAM24', 'RAM25', 'RAM26', 'RAM27', 'RAM28', 'RAM29', 'RAM30', 'RAM31', 'RAM32') and op in (0x150,0x151):
                status='invalid';break
            if revision!='R8' and (op==0xe4 or 0x140<=op<=0x145):
                status='invalid';break
            if op not in labels or us>300000000 or (revision=='R6' and op in (0x123,0x125,0x130,0x131,0x132)):
                status='invalid';break
            e=dict(sequence=first+i,us=us,code=f'{op:X}',stage=labels[op],result=err,a=a,b=b)
            if op in (0x120,0x121) and not 1<=a<=(13 if revision in RAM_PROFILES else 7):
                status='invalid';break
            if op in (0x180,0x185):
                if a>=len(RAM_STAGES):status='invalid';break
                e['operation']=RAM_STAGES[a]
            if op==0x181:e.update(write=bool(b&2),out_of_memory=bool(b&1),resident_bytes=a)
            if op==0x182:e.update(resident_bytes=a,failures=b)
            if op==0x183:e.update(reads=a,writes=b)
            if op==0x184:e.update(swaps=a,presents=b)
            if op==0x188:e['operation']='已提交' if a else '未提交'
            if op==0x1a2:
                names=('MapFailed','PowerOff','ClockOff','InvalidCore','WrongRole','ControllerBusy','UnknownSmmu',
                       'MissingStream','AmbiguousStream','TranslatedOrFaulting','IdentityRoute')
                e.update(probe_result=a,matches=b,operation=names[a] if a<len(names) and err in (0,1) else 'worker gate')
            if op==0x1a5:e.update(id0=hex(a>>32),id1=hex(a&0xffffffff),id2=hex(b>>32),scr0=hex(b&0xffffffff))
            if op==0x1a6:e.update(phase=a,slot=b>>32,bank=b&0xffffffff,operation=f'phase={a} slot={b>>32} bank={b&0xffffffff}')
            if op in (0x1ab,0x1ac):
                keys=('valid','invalid','clean','reset','residue','unknown','slot_rank','bank_rank') if op==0x1ab else ('occupied','enabled','asid','ctl','tables','fsr','actlr','eligible')
                stats=dict(zip(keys,[(x>>shift)&65535 for x in (a,b) for shift in (48,32,16,0)]))
                e.update(stats,operation=' '.join(f'{k}={v}' for k,v in stats.items()))
            if op==0x1ad:e.update(foreign=err,inactive_s2cr=hex(a>>32),idle_ctl=hex(a&0xffffffff),idle_actlr=hex(b>>32),chosen_s2cr=hex(b&0xffffffff))
            if op==0x1ae:
                e.update(aux_zero=a>>48,aux_three=(a>>32)&65535,aux_other=(a>>16)&65535,
                    eligible=a&65535,selected_aux=b>>32,readback_aux=b&0xffffffff,
                    operation=f'ACTLR 0/3/其他 {a>>48}/{(a>>32)&65535}/{(a>>16)&65535} 可用 {a&65535} 选择/回读 {b>>32:x}/{b&0xffffffff:x}')
            if op==0x1af:e.update(program_phase=a>>32,program_flags=a&0xffffffff,fault_status=b,
                    operation=f'phase={a>>32} flags={a&0xffffffff:x} FSR={b:x}')
            if op==0x1b0:
                e.update(idle_zero=a>>48,idle_nonzero=(a>>32)&65535,stage_one=(a>>16)&65535,
                    reset_type=a&65535,ctl_and=hex(b>>32),ctl_or=hex(b&0xffffffff),
                    operation=f'停用零值/非零 {a>>48}/{(a>>32)&65535} TYPE1/0 {(a>>16)&65535}/{a&65535} AND/OR {b>>32:x}/{b&0xffffffff:x}')
            if op==0x1b1:
                vals=[None if v==0xffffffff else hex(v) for v in (a>>32,a&0xffffffff,b>>32,b&0xffffffff)]
                e.update(dict(zip(('initial','disabled','expected','observed'),vals)),
                         operation='接管前/停用/目标/实读 '+' / '.join(v or '未读' for v in vals))
            if op==0x1b2:
                names=('SCTLR','CBAR','CBA2R','TCR','TCR2','TTBR0','TTBR1','MAIR0','MAIR1')
                delta=['unavailable'] if a>>32==0xffffffff else [v for i,v in enumerate(names) if (a>>32)&(1<<i)]
                e.update(raw_delta=delta,control_step=(a>>16)&65535,stream_phase=a&65535,
                    original_route=hex(b>>32),fenced_route=hex(b&0xffffffff),
                    operation=f'控制步骤 {(a>>16)&65535} 绑定阶段 {a&65535} 差异 {delta} 路由 {b>>32:x}/{b&0xffffffff:x}')
            if op==0x1c0:e.update(locale_stage=a,file_bytes=b)
            if op in (0x1c1,0x1c2):e.update(service_id=a,generation=b>>32,pid=b&0xffffffff)
            if op==0x1c3:e.update(service_id=a>>32,pid=a&0xffffffff,exit_namespace=b>>32,exit_code=b&0xffffffff)
            if op==0x1c4:e.update(role=a>>48,ui_event=(a>>32)&65535,pid=a&0xffffffff,value=b)
            if op==0x1a9:e.update(usb_events=a>>32,setups=a&0xffffffff,frames=b>>32,completed=b&0xffffffff)
            if op==0x1a4:e.update(configured=bool(a&1),dtr=bool(a&2),failed=bool(a&4),usb_events=b>>32,setups=b&0xffffffff)
            if op==0x19c:e.update(installed=not e['result'],start_page=a,resident=b)
            if op==0x19d:e.update(runs=a,pages=b)
            if op==0x19e:e.update(snapshot_read_pages=a,snapshot_write_pages=b)
            if op==0x19f:e.update(le20ms=a>>32,le34ms_after20=a&0xffffffff,le80ms_after34=b>>32,over80ms=b&0xffffffff)
            if op==0x1a0:
                assets=('RuntimeSnapshot-home.atx','RuntimeSnapshot-lock.atx','MercuryPosterExtension',
                        'CollectionsPoster','libzornposter26.dylib','RuntimeSnapshot-home.atx.-new','RuntimeSnapshot-home.png','RuntimeSnapshot-lock.png')
                e.update(full_page_skips=a,opened_mask=b,metal_mount_status=err,
                         observed=[name for bit,name in enumerate(assets) if b&(1<<bit)])
                e['operation']=f"整页免读 {a}，挂载状态 {err}，已观察到 {', '.join(e['observed']) or '无'}"
            if op==0x19f:
                e['operation']=f"间隔 ≤20 ms {a>>32}，20–34 ms {a&0xffffffff}，34–80 ms {b>>32}，>80 ms {b&0xffffffff}"
            if op==0x19c:
                e['operation']={0:'主屏静态快照已装入内存',1:'几何不符',2:'覆盖页不符',3:'读取失败',
                                4:'内存分配失败',5:'快照摘要不匹配'}.get(err,'未知状态')
            if op==0x1a1:e.update(draw_us=a,draw_over_16ms=b)
            if op==0x190:e['operation']=f'覆盖页 {a}，代次 {b}'
            if op==0x192:e.update(opens=a>>32,starts=a&0xffffffff,swap_ends=b,operation=f'打开 {a>>32}，开始 {a&0xffffffff}，结束 {b}')
            if op==0x193:
                e.update(first_swap_returned=bool(b>>63),first_frame_flags=hex(a),unsupported_selector=(b&0xffffffff) if b&(1<<32) else None)
                e['operation']=f"首帧返回 {bool(b>>63)}，阶段 {hex(a)}，不支持的选择器 {e['unsupported_selector']}"
            if op in (0x194,0x196):
                e.update(attempts=a>>32,pid=a&0xffffffff,activation_state=(b>>16)&255,spawn_state=(b>>8)&255,exit_state=b&255,activation_result=b>>32)
                e['operation']=f"PID {e['pid']}，尝试 {e['attempts']}，exec/spawn/exit 状态 {e['activation_state']}/{e['spawn_state']}/{e['exit_state']}"
            if op in (0x195,0x197):e.update(exit_namespace=a,exit_code=b)
            if op in (0x198,0x199):
                e.update(manifests=[n for j,n in enumerate(plugins) if a&(1<<j)],executables=[n for j,n in enumerate(plugins) if b&(1<<j)])
                e['operation']=f"清单 {len(e['manifests'])}，可执行文件 {len(e['executables'])}"
            if op==0x189:
                e.update(input_status=a>>32,phase=a&0xffffffff,clock_status=b>>32,
                         preparation_returned=bool(b&2),xo_initialized=bool(b&1))
                e['operation']=f"phase={e['phase']} input={a>>32} clocks={b>>32} returned={bool(b&2)}"
            if op in (0x150,0x151):
                e['service_flags']=[k for mask,k in ((1,'registration'),(2,'list_request'),(4,'single_found'),(8,'single_missing')) if b&mask]
            if op in (0x141,0x144):e.update(uid=a>>32,gid=a&0xffffffff,mode=oct(b&0o7777))
            if op==0x145:e['owner_step']=a
            if op==0x130:e['codec']=a
            if op in (0x131,0x132):e.update(codec=a>>32,occurrence=a&0xffffffff)
            if op in (0x113,0x123,0x124):mask=a
            elif op in (0x114,0x116):mask=a
            elif op==0x111 and a<len(bundles):mask=1<<a
            else:mask=0
            if mask and not mask&(mask-1) and mask.bit_length()<=len(bundles):
                e['app']=bundles[mask.bit_length()-1]
            if op in (0x110,0x115):e['missing']=[name for j,name in enumerate(bundles) if not a&(1<<j)]
            if op==0x11a:e.update(uid=a>>32,gid=a&0xffffffff,index=b>>32,mode=oct(b&0xffff))
            if op==0x160:e['operation']='not observed' if a==0xffffffff else f'IOKitBSDInit={a}'
            if op==0x161:e['operation']='migration active' if a else 'migration inactive'
            if op==0x162:e['operation']={0:'marker found',2:'marker absent'}.get(a,f'lookup errno={a}')
            if op in (0x120,0x121):e['service']=SERVICES.get(a,'unknown')
            if op in (0x108,0x109,0x104):e['syscall']=CALLS.get(a,str(a))
            if op==0x122:e['operation']={1:'open',2:'read',3:'write',4:'fsync'}.get(a,'unknown')
            batch.append(e)
        if len(batch)!=n:break
        if not slot and (not batch or batch[0]['code']!='100' or batch[0]['a']!=absolute or batch[0]['b']!=COUNT):
            status='missing-start';break
        out+=batch
        prev=crc;last_time=t;dropped=loss
        frames.append(dict(page=slot,events=n,us=t,loss=loss,flags=flags))
        if flags:status='limit' if flags&2 else 'closed';break
    if status in ('closed','empty','incomplete') and any(raw[len(frames)*BLOCK:]):
        status='trailing-records'
    return dict(revision=revision,trial_id=run_id.hex(),sha256=digest(raw),status=status,valid_frames=len(frames),
                last_us=last_time,dropped=dropped,frames=frames,events=out)


def analyze(result,dest):
    events=result['events'];codes={e['code'] for e in events}
    errors=[e for e in events if e['code'] in ('E1','E2','E3','E4')]
    copies=collections.Counter(e.get('app','unknown') for e in events if e['code']=='124')
    summary={k:v for k,v in result.items() if k not in ('events','frames')}
    summary.update(events=len(events),first_terminal_error=errors[0] if errors else None,
                   pid1='C0' in codes,launchd_requested='D0' in codes,
                   activated='DC' in codes,pid1_after_activation='DD' in codes,
                   copied_files=sum(copies.values()),files_by_bundle=copies,
                   first_errors=[e for e in events if e['result'] and e['code'] not in ('104','109')][:12])
    if result['revision'] in ('R7', 'R8', 'R9', 'R10', 'RAM1', 'RAM2', 'RAM3', 'RAM4', 'RAM5', 'RAM6', 'RAM7', 'RAM8', 'RAM9', 'RAM10', 'RAM11', 'RAM12', 'RAM13', 'RAM14', 'RAM15', 'RAM16', 'RAM17', 'RAM18', 'RAM19', 'RAM20', 'RAM21', 'RAM22', 'RAM23', 'RAM24', 'RAM25', 'RAM26', 'RAM27', 'RAM28', 'RAM29', 'RAM30', 'RAM31', 'RAM32'):
        summary.update(registrations={str(e['codec']):e['result'] for e in events if e['code']=='130'},
                       source_open_error_samples=[e for e in events if e['code']=='123'][:10],
                       staging_totals=[e for e in events if e['code']=='125'],
                       codec_failures=[e for e in events if e['code'] in ('131','132') and e['result']][:12])
    if result['revision'] in RAM_PROFILES:
        summary.update(ram_stages=[e for e in events if e['code']=='180'],
            ram_io_errors=[e for e in events if e['code']=='181'],
            peak_observed_bytes=max((e['a'] for e in events if e['code'] in ('181','182')),default=None),
            last_sample={c:next((e for e in reversed(events) if e['code']==c),None) for c in ('182','183','184','185')},
            gpu=[e for e in events if e['code'] in ('187','188','189')],
            data_device_resolved=any(e['code']=='180' and e['a']==11 for e in events),
            launchd_preparation='186' in codes, valid_prefix_only=result['status']!='closed')
    if result['revision'] in ('RAM10', 'RAM11', 'RAM12', 'RAM13', 'RAM14', 'RAM15', 'RAM16', 'RAM17', 'RAM18', 'RAM19', 'RAM20', 'RAM21', 'RAM22', 'RAM23', 'RAM24', 'RAM25', 'RAM26', 'RAM27', 'RAM28', 'RAM29', 'RAM30', 'RAM31', 'RAM32'):
        summary['desktop_events']=[e for e in events if e['code'] in ('1C0','1C1','1C2','1C3','1C4')]
    if result['revision'] in ('RAM5', 'RAM6', 'RAM7', 'RAM8', 'RAM9', 'RAM10', 'RAM11', 'RAM12', 'RAM13', 'RAM14', 'RAM15', 'RAM16', 'RAM17', 'RAM18', 'RAM19', 'RAM20', 'RAM21', 'RAM22', 'RAM23', 'RAM24', 'RAM25', 'RAM26', 'RAM27', 'RAM28', 'RAM29', 'RAM30', 'RAM31', 'RAM32'):
        usb=[e for e in events if e['code'] in ('1A2','1A3','1A4','1A5','1A6','1A7','1A8','1A9','1AA','1AB','1AC','1AD','1AE','1AF','1B0','1B1','1B2')]
        summary['usb_cdc']=dict(probe=next((e for e in usb if e['code']=='1A2'),None),
            configured=any(e.get('configured') for e in usb),dtr=any(e.get('dtr') for e in usb),
            usb_exit=next((e for e in usb if e['code']=='1A3'),None),events=usb,
            host_delivery_confirmed_by_trace=False)
    if result['revision'] in ('RAM4', 'RAM5', 'RAM6', 'RAM7', 'RAM8', 'RAM9', 'RAM10', 'RAM11', 'RAM12', 'RAM13', 'RAM14', 'RAM15', 'RAM16', 'RAM17', 'RAM18', 'RAM19', 'RAM20', 'RAM21', 'RAM22', 'RAM23', 'RAM24', 'RAM25', 'RAM26', 'RAM27', 'RAM28', 'RAM29', 'RAM30', 'RAM31', 'RAM32'):
        summary['desktop_last']={k:next((e for e in reversed(events) if e['code']==k),None)
                                 for k in ('19C','19D','19E','19F','1A0','1A1')}
        desktop=summary['desktop_last']
        io=desktop['19D']
        if io and io['runs']:
            summary['mean_pages_per_run']=round(io['pages']/io['runs'],2)
        summary['desktop_windows']=[]
        previous=None
        for event in events:
            if event['code']!='19F':continue
            buckets=[event[k] for k in ('le20ms','le34ms_after20','le80ms_after34','over80ms')]
            if previous:
                delta=[new-old for new,old in zip(buckets,previous[1])]
                summary['desktop_windows'].append(dict(start_us=previous[0],end_us=event['us'],
                    le20=delta[0],gt20_le34=delta[1],gt34_le80=delta[2],gt80_including_idle=delta[3]))
            previous=(event['us'],buckets)
    if result['revision'] in ('RAM3', 'RAM4', 'RAM5', 'RAM6', 'RAM7', 'RAM8', 'RAM9', 'RAM10', 'RAM11', 'RAM12', 'RAM13', 'RAM14', 'RAM15', 'RAM16', 'RAM17', 'RAM18', 'RAM19', 'RAM20', 'RAM21', 'RAM22', 'RAM23', 'RAM24', 'RAM25', 'RAM26', 'RAM27', 'RAM28', 'RAM29', 'RAM30', 'RAM31', 'RAM32'):
        summary.update(launchd_preparation='D0' in codes and '19B' in codes,
            cow_base_verified=any(e['code']=='190' and not e['result'] for e in events),
            cow_last={k:next((e for e in reversed(events) if e['code']==k),None)
                      for k in ('170','190','191','192','193','194','195','196','197','198','199','19A','19B')})
    if result['revision'] in ('R10', 'RAM1', 'RAM2', 'RAM3', 'RAM4', 'RAM5', 'RAM6', 'RAM7', 'RAM8', 'RAM9', 'RAM10', 'RAM11', 'RAM12', 'RAM13', 'RAM14', 'RAM15', 'RAM16', 'RAM17', 'RAM18', 'RAM19', 'RAM20', 'RAM21', 'RAM22', 'RAM23', 'RAM24', 'RAM25', 'RAM26', 'RAM27', 'RAM28', 'RAM29', 'RAM30', 'RAM31', 'RAM32'):
        summary['startup_checkpoints']=[e for e in events if e['code'] in ('160','161','162')]
        summary['service_activation']=[e for e in events if e['code'] in ('120','121')]
    if result['revision'] in ('R9', 'R10', 'RAM1', 'RAM2', 'RAM3', 'RAM4', 'RAM5', 'RAM6', 'RAM7', 'RAM8', 'RAM9', 'RAM10', 'RAM11', 'RAM12', 'RAM13', 'RAM14', 'RAM15', 'RAM16', 'RAM17', 'RAM18', 'RAM19', 'RAM20', 'RAM21', 'RAM22', 'RAM23', 'RAM24', 'RAM25', 'RAM26', 'RAM27', 'RAM28', 'RAM29', 'RAM30', 'RAM31', 'RAM32'):
        summary['service_observations']=[e for e in events if e['code'] in ('150','151')]
        summary['session_passed']=any(e['code']=='119' and e['a']==13 and not e['result'] for e in events)
    if result['revision']=='R8':
        changes=[e for e in events if e['code'] in ('140','141','142','143','144','145')]
        summary['owner_events']=changes
        summary['owner_rechecked']=any(e['code']=='144' and not e['result'] and
                                       e['uid']==e['gid']==0 and e['mode']=='0o755' for e in changes)
        summary['owner_noop']=any(e['code']=='145' and e['owner_step']==4 and not e['result'] for e in changes)
        summary['session_passed']=any(e['code']=='119' and e['a']==13 and not e['result'] for e in events)
    save(dest/'decoded.json',result);save(dest/'summary.json',summary)
    lines=['# '+result['revision']+' 启动记录','',f"有效日志页 {result['valid_frames']}，状态 {result['status']}，丢弃事件 {result['dropped']}。"]
    if not events:lines+=['没有可归属于本轮的有效记录。']
    elif errors:
        e=errors[0];lines+=[f"首个终止阶段为 {e['code']} {e['stage']}，返回 {e['result']}，附加值 {e['a']}。"]
    lines+=['','| 试运行秒数 | 阶段 | 返回值 | 附加数据 |','|---:|---|---:|---|']
    for e in events:
        if e['code'] in ('124','104','106','107','108','109') and not e['result']:continue
        detail=', '.join(str(e[k]) for k in ('app','operation','service','syscall') if k in e)
        if 'service_flags' in e:detail=' / '.join(e['service_flags'])
        if 'uid' in e:detail=f"UID {e['uid']} GID {e['gid']} mode {e['mode']}"
        if 'codec' in e:detail='type '+str(e['codec'])+' × '+str(e.get('occurrence',1))
        lines.append(f"| {e['us']/1e6:.6f} | {e['code']} {e['stage']} | {e['result']} | {detail} {e['a']} / {e['b']} |")
    (dest/'timeline.md').write_text('\n'.join(lines)+'\n')
    return summary


def collect(base,seconds,revision='R6'):
    relative,absolute=REGIONS[revision]
    adb=Path.home()/'Library/Android/sdk/platform-tools/adb'
    pin=(base/'.local-build/nx721j-adb-id.sha256').read_text().strip()
    deadline=time.monotonic()+seconds
    def devices():
        return [l.split()[:2] for l in subprocess.check_output([adb,'devices'],text=True,timeout=8).splitlines()[1:] if l.strip()]
    while True:
        rows=devices()
        if rows:
            require(len(rows)==1 and digest(rows[0][0].encode())==pin,'unpaired or ambiguous device')
            if rows[0][1]=='recovery':break
        require(time.monotonic()<deadline,'paired Recovery unavailable')
        time.sleep(2)
    serial=rows[0][0]
    def read(cmd):
        p=subprocess.run([adb,'-s',serial,'shell','-T',cmd],stdin=subprocess.DEVNULL,
                         capture_output=True,timeout=35)
        require(p.returncode==0,'Recovery read failed')
        return p.stdout
    def check():
        require(devices()==[[serial,'recovery']],'changed transport')
        require(read('getprop ro.serialno').strip()==serial.encode(),'wrong serial')
        v=read("""getprop ro.bootmode;getprop ro.twrp.version;id -u;readlink -f /dev/block/by-name/unixnu
cat /sys/class/block/sda13/dev /sys/class/block/sda13/start /sys/class/block/sda13/size /sys/class/block/sda/queue/logical_block_size
ls -A /sys/class/block/sda13/holders
awk '$3=="8:13"{print $3}' /proc/self/mountinfo""").decode().splitlines()
        require(v==['recovery','3.7.1_12-Color597-V1.0','0','/dev/block/sda13','8:13','857798656','134217728','4096'],'Recovery geometry/usage')
        pins=load(base/'Z60U-output/NX721J-iOS26.6.2/geometry/device-geometry.json')['snapshot_sha256']
        h=[digest(read(f'dd if=/dev/block/sda bs=4096 skip={a} count={n} status=none')) for a,n in [(0,6),(124002299,5)]]
        require(h==pins,'GPT changed')
        return [int(x) for x in read('cat /sys/class/block/sda13/stat').split()]
    first=check()
    p=read(f'dd if=/dev/block/sda13 bs=4096 skip={relative} count=512 status=none')
    q=read(f'dd if=/dev/block/sda bs=4096 skip={absolute} count=512 status=none')
    last=check()
    require(len(p)==BLOCK*COUNT and p==q and all(first[i]==last[i] for i in (4,6,11,13)),
            'different reads or changed write/discard counters')
    return p,dict(read_at=now(),gpt_checked=True,double_read=True,no_write_delta=True)


def main():
    os.umask(0o077)
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--workspace',type=Path,default=Path(__file__).resolve().parents[3])
    parser.add_argument('--input',type=Path,help='Decode local raw file without ADB')
    parser.add_argument('--wait',type=int,default=0,help='Seconds to wait for the paired TWRP')
    parser.add_argument('--out',type=Path)
    parser.add_argument('--revision',choices=list(REGIONS),default='R6')
    parser.add_argument('--release',type=Path,help='Local boot package directory (required with RAM1/RAM2/RAM3/RAM4/RAM5/RAM6/RAM7/RAM8/RAM9/RAM10/RAM11)')
    a=parser.parse_args()
    relative,absolute=REGIONS[a.revision]
    base=a.workspace.resolve()
    require(a.revision not in RAM_PROFILES or (a.release and a.input),'RAM diagnostics need --release and the local --input snapshot from full Recovery collection')
    release=a.release.resolve() if a.release else base/f'Z60U-output/NX721J-23G90-{a.revision}'
    rec=load(release/'boot/verified.json')
    trace=rec['trace']
    if a.revision in RAM_PROFILES:
        require((rec.get('populated_cow',{}).get('read_only_base') if a.revision in ('RAM3', 'RAM4', 'RAM5', 'RAM6', 'RAM7', 'RAM8', 'RAM9', 'RAM10', 'RAM11', 'RAM12', 'RAM13', 'RAM14', 'RAM15', 'RAM16', 'RAM17', 'RAM18', 'RAM19', 'RAM20', 'RAM21', 'RAM22', 'RAM23', 'RAM24', 'RAM25', 'RAM26', 'RAM27', 'RAM28', 'RAM29', 'RAM30', 'RAM31', 'RAM32') else rec['isolated_data'])
                and rec['ram_trace']['profile']==a.revision and
                rec['ram_trace']['trial_id']==trace['trial_id'] and 'nx721j-ram-log=1' in rec['args'].split(),
                'Wrong isolated diagnostic package')
    require(rec['trial_revision']==('R10' if a.revision in RAM_PROFILES else a.revision) and rec['boot_sha256']==digest((release/'boot/boot.img').read_bytes()),'image identity')
    require((trace['relative_lba'],trace['absolute_lba'],trace['block_size'],trace['block_count'])==(relative,absolute,BLOCK,COUNT),'log region')
    bundles=load(release/'checks/staging.json')['bundles']
    require(len(set(bundles))==len(bundles)==50 and all(re.fullmatch(r'[\w .+-]+\.app',n) for n in bundles),'bundle list')
    raw,note=(a.input.read_bytes(),dict(source='offline')) if a.input else collect(base,a.wait,a.revision)
    result=decode(raw,bytes.fromhex(trace['trial_id']),bundles,a.revision)
    out=a.out or base/'Z60U-output'/(f'NX721J-23G90-{a.revision}-log-'+trace['trial_id'])
    out.mkdir(mode=0o700,parents=True,exist_ok=False)
    (out/'trace.bin').write_bytes(raw)
    save(out/'receipt.json',dict(**note,boot_sha256=rec['boot_sha256'],sha256=digest(raw)))
    summary=analyze(result,out)
    print(out,json.dumps({k:v for k,v in summary.items() if k not in ('files_by_bundle','first_errors')},ensure_ascii=False))
    if not result['events'] or result['status']!='closed' or result['dropped']:raise SystemExit(2)

if __name__=='__main__':main()
