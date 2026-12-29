"""Compare the shared R7 reader to macOS on a read-only copy of the actual 23G90 root."""
from collections import Counter
from itertools import pairwise
from pathlib import Path
import ctypes as ct
import hashlib
import json
import mmap
import os
import stat
import struct
import subprocess
import sys
import tempfile
from hfsmeta26 import catalog
from mac_root import image
from firmware26 import require,sha

HERE=Path(__file__).resolve().parent


def attributes(raw):
    size,_,n,base,cnt=struct.unpack_from('>QIIII',raw,1024+352)
    require(n==cnt and size==cnt*4096 and 0<size<512<<20,'attribute tree extents')
    a=raw[base*4096:base*4096+size]
    count,i,last,bs=struct.unpack_from('>IIIH',a,20)
    require(bs==8192,'attribute tree node size')
    got=prev=0
    seen=set()
    entries={}
    cmpname='com.apple.decmpfs'.encode('utf-16be')
    while i:
        root=i*bs
        require(root+bs<=size and i not in seen,'attribute loop')
        seen.add(i)
        nxt,back,kind,height,num=struct.unpack_from('>IIbBH',a,root)
        require(back==prev and kind==-1 and height==1 and 0<num<bs//4,'attribute leaf')
        offs=struct.unpack_from(f'>{num+1}H',a,root+bs-(num+1)*2)[::-1]
        for left,right in pairwise(offs):
            got+=1
            ln,_,cnid,start,chars=struct.unpack_from('>HHIIH',a,root+left)
            if start or chars*2!=len(cmpname) or a[root+left+14:root+left+14+chars*2]!=cmpname:continue
            pos=root+left+2+ln
            kind,_,_,length=struct.unpack_from('>IIII',a,pos)
            require(kind==16 and length>=16 and cnid not in entries and pos+16+length<=root+right,'attribute range')
            entries[cnid]=a[pos+16:pos+16+length]
        prev=i;i=nxt
    require(count==got and prev==last,'attributes incomplete')
    return entries


def test(root,tree,tmp,report):
    tmp.mkdir(parents=True,exist_ok=True)
    api=tree/'bsd/miscfs/apfs'
    with tempfile.TemporaryDirectory(dir=tmp) as d:
        lib=Path(d)/'nx7.dylib'
        subprocess.run(['xcrun','clang','-std=gnu11','-O2','-I',tree/'bsd','-dynamiclib',
                        HERE/'test_decmpfs26.c',api/'apfs_deflate.c',api/'apfs_zbitmap.c','-o',lib],check=True)
        f=ct.CDLL(str(lib)).read_nx7
        f.argtypes=[ct.c_char_p,ct.c_uint32,ct.c_void_p,ct.c_size_t,ct.c_int64,ct.c_size_t,
                    ct.c_void_p,ct.POINTER(ct.c_uint64)]
        f.restype=ct.c_int
        with root.open('rb') as src,mmap.mmap(src.fileno(),0,access=mmap.ACCESS_COPY) as raw:
            addr=ct.addressof(ct.c_char.from_buffer(raw))
            attrs=attributes(raw)
            dirs={2:''}
            aliases={}
            tests=[]
            types=Counter()
            for parent,n,i,kind,perm,marker,pos in catalog(src):
                if i==2 or parent not in dirs:continue
                path=dirs[parent]+n
                if kind==1:
                    dirs[i]=path+'/'
                    continue
                if marker==b'hlnkhfs+':
                    aliases.setdefault(perm[5],path)
                if i not in attrs:continue
                require(stat.S_ISREG(perm[4]) and perm[3]&32,'unexpected file type')
                attr=attrs.pop(i)
                magic,typ,length=struct.unpack_from('<IIQ',attr)
                require(magic==0x636d7066 and typ in (4,9,14),'unsupported archive')
                size,_,blocks,first,extent=struct.unpack_from('>QIIII',raw,pos+136)
                require(blocks==extent and size<=4096*blocks and first*4096+size<=len(raw),'fork range')
                tests.append((path,typ,attr,length,first*4096,size))
                types[typ]+=1
            require(not attrs,'orphan attributes')
            def visible(name):
                hidden='\0\0\0\0HFS+ Private Data/iNode'
                return aliases[int(name[len(hidden):])] if name.startswith(hidden) else name
            tests=[(visible(p),*args) for p,*args in tests]
            print('HFSX compressed files',dict(types),flush=True)
            priority=lambda p:p in ('sbin/launchd.ios','usr/libexec/usermanagerd') or p.startswith('private/var/staged_system_apps/')
            tests.sort(key=lambda x:(not priority(x[0]),x[1]!=14,x[4]))
            buf=ct.create_string_buffer(1048576)
            stats=Counter();offsets=Counter();sizes=Counter();services={};errors=Counter()
            ref=json.loads((root.parent/'root-manifest.json').read_text())
            with image(root,Path(d)/'volume',raw=True):
                mount=Path(d)/'volume'
                for j,(path,typ,attr,length,off,size) in enumerate(tests):
                    if j==4901 or j%25000==0:print(j,dict(stats),flush=True)
                    require(not path.startswith('/') and '..' not in Path(path).parts,'path')
                    target=mount/path
                    try:reader=target.open('rb')
                    except PermissionError:
                        if priority(path):raise
                        errors['permission_denied']+=1
                        continue
                    def fetch(pos,n):
                        nr=ct.c_uint64(0)
                        status=f(attr,len(attr),addr+off,size,pos,n,buf,ct.byref(nr))
                        require(status==0 and nr.value==max(0,min(length-pos,n)),
                                f'bad read at {j} type {typ} length {length} pos {pos} bytes {n} error {status}')
                        return ct.string_at(buf,nr.value)
                    with reader:
                        require(os.fstat(reader.fileno()).st_size==length,'native size changed')
                        record=hashlib.sha256()
                        for pos in range(0,length,1<<20):
                            data=fetch(pos,1<<20)
                            require(data==reader.read(1<<20),f'content mismatch {j} type {typ}')
                            if path in ('sbin/launchd.ios','usr/libexec/usermanagerd'):record.update(data)
                        if priority(path) or typ==14:
                            for pos in (max(0,length-17),length,65529 if length>65536 else length//2):
                                reader.seek(pos)
                                require(fetch(pos,93)==reader.read(93),'nonsequential read mismatch')
                                offsets[typ]+=1
                        if path in ('sbin/launchd.ios','usr/libexec/usermanagerd'):services[path]=record.hexdigest()
                    stats[typ]+=1;sizes[typ]+=length
                    if path.startswith('private/var/staged_system_apps/'):stats['staging']+=1
            require(services.get('sbin/launchd.ios')==ref['stock_launchd_sha256'] and len(services)==2,
                    'launchd or usermanagerd not checked')
            require(stats['staging']==4899 and stats[14]>0,'incomplete coverage')
            obj=dict(codec=sha(HERE/'NX721JDecmpfs26.inc'),root_record=ref['root_image_sha256'],types=types,
                     checked=stats,bytes=sizes,extra_reads=offsets,services=services,exceptions=errors)
            report.write_text(json.dumps(obj,indent=2)+'\n')
            print('PASS',obj)

if __name__=='__main__':test(*map(Path,sys.argv[1:]))
